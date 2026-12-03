"""Manajemen konfigurasi, direktori kerja, FFmpeg (dengan validasi otomatis), dan preferensi pengguna."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

_FFMPEG_CACHE: str | None = None
_FFMPEG_CHECKED: bool = False


def subprocess_hidden_kwargs() -> dict:
    """Parameter subprocess agar tidak memunculkan jendela CMD hitam di Windows 11."""
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return kwargs


def is_working_ffmpeg(path: str | Path) -> bool:
    """Memastikan binary ffmpeg benar-benar bisa dijalankan (bukan shim Chocolatey rusak / DLL hilang)."""
    if not path:
        return False
    p_str = str(path)
    try:
        res = subprocess.run([p_str, "-version"], timeout=6, check=False, **subprocess_hidden_kwargs())
        return res.returncode == 0 and ("ffmpeg version" in (res.stdout + res.stderr).lower())
    except Exception:
        return False


def get_app_root() -> Path:
    """Mengembalikan root direktori aplikasi (mendukung mode PyInstaller .exe dan mode source)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def get_exe_dir() -> Path:
    """Mengembalikan direktori tempat CoverStudioPro.exe berada saat dijalankan sebagai biner."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_user_data_dir() -> Path:
    """Direktori data pengguna di Windows (%APPDATA%\\CoverStudioProAI) atau Linux/Mac."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    data_dir = base / "CoverStudioProAI"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_default_output_dir() -> Path:
    """Direktori default hasil ekspor cover lagu."""
    music_dir = Path.home() / "Music" / "CoverStudioPro_Exports"
    try:
        music_dir.mkdir(parents=True, exist_ok=True)
        return music_dir
    except OSError:
        fallback = get_user_data_dir() / "exports"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def find_ffmpeg(force_refresh: bool = False) -> str | None:
    """Mencari dan memvalidasi binary ffmpeg yang benar-benar berfungsi."""
    global _FFMPEG_CACHE, _FFMPEG_CHECKED
    if _FFMPEG_CHECKED and not force_refresh:
        return _FFMPEG_CACHE

    candidates: list[str] = []
    for path in [
        get_exe_dir() / "bin" / "ffmpeg.exe",
        get_exe_dir() / "ffmpeg.exe",
        get_app_root() / "bin" / "ffmpeg.exe",
        get_app_root() / "ffmpeg.exe",
        Path("C:/ffmpeg/bin/ffmpeg.exe"),
        Path("C:/Program Files/ffmpeg/bin/ffmpeg.exe"),
    ]:
        if path.is_file():
            candidates.append(str(path))

    which_ff = shutil.which("ffmpeg")
    if which_ff and which_ff not in candidates:
        candidates.append(which_ff)

    _FFMPEG_CACHE = None
    for cand in candidates:
        if is_working_ffmpeg(cand):
            _FFMPEG_CACHE = cand
            break

    _FFMPEG_CHECKED = True
    return _FFMPEG_CACHE


def resolve_ffmpeg(configured_path: str = "") -> str:
    """Mengembalikan path FFmpeg valid (memprioritaskan setting user jika valid, lalu auto-detect)."""
    if configured_path and is_working_ffmpeg(configured_path):
        return configured_path
    detected = find_ffmpeg()
    if detected:
        return detected
    return configured_path or "ffmpeg"


def find_demucs() -> bool:
    """Memeriksa apakah engine AI pemisah vokal Demucs terinstal."""
    if shutil.which("demucs"):
        return True
    try:
        import importlib.util

        return importlib.util.find_spec("demucs") is not None
    except Exception:
        return False


@dataclass
class AppSettings:
    """Pengaturan aplikasi yang disimpan persisten."""

    output_dir: str = ""
    default_format: str = "wav"  # wav, flac, mp3, m4a
    sample_rate: int = 44100
    target_lufs: float = -14.0
    use_demucs_if_available: bool = True
    demucs_model: str = "htdemucs"
    ai_provider: str = "offline_studio"  # offline_studio, replicate, custom_http
    replicate_api_token: str = ""
    custom_ai_endpoint: str = ""
    custom_ai_api_key: str = ""
    rvc_model_path: str = ""
    export_stems: bool = False
    ffmpeg_path: str = ""

    def __post_init__(self) -> None:
        if not self.output_dir:
            self.output_dir = str(get_default_output_dir())
        if not self.ffmpeg_path or not is_working_ffmpeg(self.ffmpeg_path):
            self.ffmpeg_path = find_ffmpeg() or ""


class ConfigManager:
    """Menyimpan dan memuat pengaturan serta variabel .env."""

    def __init__(self) -> None:
        self.config_file = get_user_data_dir() / "settings.json"
        self.load_dotenv()
        self.settings = self.load()

    def load_dotenv(self) -> None:
        """Memuat file .env jika tersedia di folder aplikasi atau folder kerja."""
        env_paths = [get_exe_dir() / ".env", get_app_root() / ".env", Path.cwd() / ".env", get_user_data_dir() / ".env"]
        for env_path in env_paths:
            if env_path.is_file():
                for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, _, val = line.partition("=")
                    os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))

    def load(self) -> AppSettings:
        data: dict = {}
        if self.config_file.is_file():
            try:
                data = json.loads(self.config_file.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        settings = AppSettings(**{k: v for k, v in data.items() if k in AppSettings.__annotations__})
        if not settings.replicate_api_token and os.environ.get("REPLICATE_API_TOKEN"):
            settings.replicate_api_token = os.environ["REPLICATE_API_TOKEN"]
        if not settings.custom_ai_endpoint and os.environ.get("COVERSTUDIO_AI_ENDPOINT"):
            settings.custom_ai_endpoint = os.environ["COVERSTUDIO_AI_ENDPOINT"]
        if not settings.custom_ai_api_key and os.environ.get("COVERSTUDIO_AI_API_KEY"):
            settings.custom_ai_api_key = os.environ["COVERSTUDIO_AI_API_KEY"]
        return settings

    def save(self, settings: AppSettings | None = None) -> None:
        if settings is not None:
            self.settings = settings
        self.config_file.write_text(
            json.dumps(asdict(self.settings), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
