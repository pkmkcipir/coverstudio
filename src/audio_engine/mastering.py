"""Mastering studio (M/S Stereo Widening, Mastering EQ, Limiter, Normalisasi LUFS) & Ekspor Multi-Format."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from ..config import resolve_ffmpeg, subprocess_hidden_kwargs
from ..genres import StylePreset
from .vocal_processor import _biquad_filter


def apply_mastering_chain(
    mix: np.ndarray,
    sr: int,
    preset: StylePreset,
) -> np.ndarray:
    """Rantai mastering akhir: 3-Band Mastering EQ, Mid-Side Stereo Width, dan True-Peak Soft Limiter."""
    m = mix.astype(np.float32)

    if abs(preset.eq_low_db) > 0.1:
        m = _biquad_filter(m, sr, "lowshelf", 110.0, gain_db=preset.eq_low_db)
    if abs(preset.eq_mid_db) > 0.1:
        m = _biquad_filter(m, sr, "peaking", 1400.0, gain_db=preset.eq_mid_db, q=0.9)
    if abs(preset.eq_high_db) > 0.1:
        m = _biquad_filter(m, sr, "highshelf", 7500.0, gain_db=preset.eq_high_db)

    width = float(np.clip(preset.stereo_width, 0.6, 1.6))
    mid = 0.5 * (m[:, 0] + m[:, 1])
    side = 0.5 * (m[:, 0] - m[:, 1]) * width
    m = np.stack([mid + side, mid - side], axis=1)

    peak = float(np.max(np.abs(m))) + 1e-7
    if peak > 0.92:
        m = m * (0.92 / peak)
    m = np.tanh(m * 1.15) / np.tanh(1.15) * 0.94
    return np.clip(m, -0.98, 0.98).astype(np.float32)


def export_master_audio(
    audio: np.ndarray,
    sr: int,
    output_path: Path,
    audio_format: str = "wav",
    target_lufs: float = -14.0,
    ffmpeg_path: str = "",
    metadata: dict[str, str] | None = None,
) -> Path:
    """Menyimpan audio master dengan normalisasi loudness LUFS (EBU R128) ke WAV, FLAC, MP3, atau M4A."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = audio_format.lower().lstrip(".")
    ffmpeg_bin = resolve_ffmpeg(ffmpeg_path)

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_wav = Path(tmp.name)

    try:
        pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
        wavfile.write(str(tmp_wav), sr, pcm)

        cmd = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(tmp_wav),
            "-af",
            f"loudnorm=I={target_lufs:.1f}:TP=-1.0:LRA=9",
        ]

        if metadata:
            for k, v in metadata.items():
                cmd += ["-metadata", f"{k}={v}"]

        if fmt == "mp3":
            cmd += ["-c:a", "libmp3lame", "-b:a", "320k"]
        elif fmt == "flac":
            cmd += ["-c:a", "flac", "-compression_level", "5"]
        elif fmt == "m4a":
            cmd += ["-c:a", "aac", "-b:a", "256k"]
        else:
            cmd += ["-c:a", "pcm_s24le"]

        cmd.append(str(output_path))
        res = subprocess.run(cmd, check=False, **subprocess_hidden_kwargs())
        if res.returncode != 0:
            wavfile.write(str(output_path), sr, pcm)
        return output_path
    finally:
        tmp_wav.unlink(missing_ok=True)
