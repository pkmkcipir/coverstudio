"""Integrasi opsional AI Generatif Cloud / Local Server (Replicate MusicGen/Cover & Custom HTTP AI)."""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from ..config import AppSettings
from ..genres import StylePreset


class AICoverProvider:
    """Menjembatani engine lokal dengan API AI generatif (opsional) untuk aransemen/konversi vokal neural."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings

    def is_cloud_enabled(self) -> bool:
        if self.settings.ai_provider == "replicate" and self.settings.replicate_api_token.strip():
            return True
        if self.settings.ai_provider == "custom_http" and self.settings.custom_ai_endpoint.strip():
            return True
        return False

    def generate_ai_backing(
        self,
        source_audio_path: Path,
        preset: StylePreset,
        duration_sec: int,
        output_wav_path: Path,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> Path | None:
        """
        Memanggil penyedia AI Cloud jika aktif.
        Mengembalikan path file audio hasil AI jika berhasil, atau None agar fallback mulus ke Studio Offline Engine.
        """
        if self.settings.ai_provider == "replicate" and self.settings.replicate_api_token.strip():
            return self._call_replicate_musicgen(source_audio_path, preset, duration_sec, output_wav_path, progress_cb)
        if self.settings.ai_provider == "custom_http" and self.settings.custom_ai_endpoint.strip():
            return self._call_custom_http(source_audio_path, preset, duration_sec, output_wav_path, progress_cb)
        return None

    def _call_replicate_musicgen(
        self,
        source_audio_path: Path,
        preset: StylePreset,
        duration_sec: int,
        output_wav_path: Path,
        progress_cb: Callable[[int, str], None] | None,
    ) -> Path | None:
        """Memanggil Replicate MusicGen Melody (melody-conditioned genre rearrangement)."""
        try:
            if progress_cb:
                progress_cb(45, f"Mengirim melodi ke AI Cloud (Replicate) — gaya {preset.name}...")

            raw = source_audio_path.read_bytes()
            # Batasi upload base64 agar tetap responsif
            if len(raw) > 12 * 1024 * 1024:
                return None
            data_uri = "data:audio/wav;base64," + base64.b64encode(raw).decode("ascii")

            payload = {
                "version": "671ac645ce5e552cc63a54a2bbff63fcf798043055d2dac5fc9e36a837eedcfb",
                "input": {
                    "prompt": preset.ai_prompt,
                    "input_audio": data_uri,
                    "model_version": "stereo-melody-large",
                    "duration": min(max(8, duration_sec), 30),
                    "continuation": False,
                    "normalization_strategy": "loudness",
                    "output_format": "wav",
                },
            }
            req = urllib.request.Request(
                "https://api.replicate.com/v1/predictions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.settings.replicate_api_token.strip()}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                pred = json.loads(resp.read().decode("utf-8"))

            poll_url = pred.get("urls", {}).get("get")
            if not poll_url:
                return None

            for _ in range(90):
                time.sleep(2.5)
                p_req = urllib.request.Request(
                    poll_url,
                    headers={"Authorization": f"Bearer {self.settings.replicate_api_token.strip()}"},
                )
                with urllib.request.urlopen(p_req, timeout=20) as p_resp:
                    state = json.loads(p_resp.read().decode("utf-8"))
                status = state.get("status")
                if status == "succeeded" and state.get("output"):
                    audio_url = state["output"] if isinstance(state["output"], str) else state["output"][0]
                    if progress_cb:
                        progress_cb(68, "Mengunduh aransemen AI Cloud...")
                    urllib.request.urlretrieve(audio_url, str(output_wav_path))
                    return output_wav_path
                if status in ("failed", "canceled"):
                    return None
        except (urllib.error.URLError, TimeoutError, Exception):
            return None
        return None

    def _call_custom_http(
        self,
        source_audio_path: Path,
        preset: StylePreset,
        duration_sec: int,
        output_wav_path: Path,
        progress_cb: Callable[[int, str], None] | None,
    ) -> Path | None:
        """Memanggil server AI lokal/kustom (misal RVC WebUI / MusicGen FastAPI lokal)."""
        try:
            if progress_cb:
                progress_cb(45, f"Menghubungi Server AI Kustom ({self.settings.custom_ai_endpoint})...")
            payload = {
                "genre": preset.genre,
                "style_id": preset.id,
                "prompt": preset.ai_prompt,
                "duration_sec": duration_sec,
                "audio_b64": base64.b64encode(source_audio_path.read_bytes()).decode("ascii"),
            }
            headers = {"Content-Type": "application/json"}
            if self.settings.custom_ai_api_key.strip():
                headers["Authorization"] = f"Bearer {self.settings.custom_ai_api_key.strip()}"
            req = urllib.request.Request(
                self.settings.custom_ai_endpoint.strip(),
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                content_type = resp.headers.get("Content-Type", "")
                raw = resp.read()
                if "application/json" in content_type:
                    data = json.loads(raw.decode("utf-8"))
                    if "audio_b64" in data:
                        output_wav_path.write_bytes(base64.b64decode(data["audio_b64"]))
                        return output_wav_path
                else:
                    output_wav_path.write_bytes(raw)
                    return output_wav_path
        except Exception:
            return None
        return None
