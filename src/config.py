"""Manajemen konfigurasi, direktori kerja, FFmpeg, dan preferensi pengguna."""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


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


def find_ffmpeg() -> str | None:
    """Mencari binary ffmpeg pada folder .exe (bundled), _MEIPASS, PATH, atau lokasi umum Windows."""
    candidates = [
        get_exe_dir() / "bin" / "ffmpeg.exe",
        get_exe_dir() / "ffmpeg.exe",
        get_app_root() / "bin" / "ffmpeg.exe",
        get_app_root() / "ffmpeg.exe",
        Path("C:/ffmpeg/bin/ffmpeg.exe"),
        Path("C:/Program Files/ffmpeg/bin/ffmpeg.exe"),
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return shutil.which("ffmpeg")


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
        if not self.ffmpeg_path:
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
