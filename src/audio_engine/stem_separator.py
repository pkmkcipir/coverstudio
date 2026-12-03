"""Pemisah vokal & instrumen (Hybrid: AI Demucs v4 jika tersedia, atau Spectral Mid-Side HPSS offline)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
from scipy import ndimage, signal

from .analyzer import load_audio_stereo


@dataclass
class SeparatedStems:
    """Hasil pemisahan stem audio."""

    vocals: np.ndarray
    instrumental: np.ndarray
    sample_rate: int
    engine_used: str  # "demucs_ai" atau "spectral_dsp"


def separate_stems(
    audio: np.ndarray,
    sr: int,
    source_path: str | Path | None = None,
    use_demucs: bool = True,
    demucs_model: str = "htdemucs",
    ffmpeg_path: str = "ffmpeg",
    progress_cb: Callable[[int, str], None] | None = None,
) -> SeparatedStems:
    """Memisahkan vokal dan instrumen menggunakan Demucs v4 (jika terinstal) atau DSP Spectral offline."""
    if use_demucs and source_path and _is_demucs_available():
        try:
            if progress_cb:
                progress_cb(18, f"Memisahkan vokal dengan AI Demucs ({demucs_model})...")
            return _separate_with_demucs(
                source_path=Path(source_path),
                target_sr=sr,
                model_name=demucs_model,
                ffmpeg_path=ffmpeg_path,
            )
        except Exception:
            # Fallback mulus ke Spectral DSP jika Demucs gagal/OOM
            pass

    if progress_cb:
        progress_cb(18, "Memisahkan vokal & instrumen dengan Studio Spectral DSP...")
    return _separate_spectral_dsp(audio, sr)


def _is_demucs_available() -> bool:
    if shutil.which("demucs"):
        return True
    try:
        import importlib.util

        return importlib.util.find_spec("demucs") is not None
    except Exception:
        return False


def _separate_with_demucs(
    source_path: Path,
    target_sr: int,
    model_name: str,
    ffmpeg_path: str,
) -> SeparatedStems:
    """Menjalankan Demucs CLI untuk pemisahan 2-stem (vocals + no_vocals) kualitas studio."""
    with tempfile.TemporaryDirectory(prefix="coverstudio_demucs_") as tmpdir:
        cmd = [
            sys.executable,
            "-m",
            "demucs",
            "--two-stems=vocals",
            "-n",
            model_name,
            "-o",
            tmpdir,
            str(source_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or "Demucs gagal dijalankan")

        out_root = Path(tmpdir) / model_name / source_path.stem
        vocals_wav = out_root / "vocals.wav"
        inst_wav = out_root / "no_vocals.wav"
        if not vocals_wav.is_file() or not inst_wav.is_file():
            raise FileNotFoundError("Output stem Demucs tidak ditemukan.")

        vocals, _ = load_audio_stereo(vocals_wav, target_sr=target_sr, ffmpeg_path=ffmpeg_path)
        inst, _ = load_audio_stereo(inst_wav, target_sr=target_sr, ffmpeg_path=ffmpeg_path)
        min_len = min(len(vocals), len(inst))
        return SeparatedStems(
            vocals=vocals[:min_len],
            instrumental=inst[:min_len],
            sample_rate=target_sr,
            engine_used=f"demucs_ai ({model_name})",
        )


def _separate_spectral_dsp(audio: np.ndarray, sr: int) -> SeparatedStems:
    """
    Pemisah vokal offline canggih:
    1. Ekstraksi komponen Center (Mid) vs Side (Stereo).
    2. Pemisahan Harmonik vs Perkusif (HPSS median filter STFT) pada komponen Mid.
    3. Vocal-band soft Wiener mask (160 Hz - 6800 Hz) agar vokal tetap jernih tanpa artefak kasar.
    """
    left = audio[:, 0]
    right = audio[:, 1]
    mid = 0.5 * (left + right)
    side = 0.5 * (left - right)

    nperseg = 2048
    noverlap = 1536
    freqs, _, Z_mid = signal.stft(mid, fs=sr, nperseg=nperseg, noverlap=noverlap)
    _, _, Z_side = signal.stft(side, fs=sr, nperseg=nperseg, noverlap=noverlap)

    mag_mid = np.abs(Z_mid)
    mag_side = np.abs(Z_side)

    # Harmonic-Percussive Separation (median filter horizontal vs vertikal)
    harmonic = ndimage.median_filter(mag_mid, size=(1, 15))
    percussive = ndimage.median_filter(mag_mid, size=(15, 1))
    hp_mask = (harmonic**2) / (harmonic**2 + percussive**2 + 1e-10)

    # Center dominance mask (vokal umumnya di tengah/mono)
    center_mask = (mag_mid**2) / (mag_mid**2 + (1.35 * mag_side) ** 2 + 1e-10)

    # Vocal frequency weighting (roll-off halus di bawah 150 Hz dan di atas 7500 Hz)
    f_weight = np.ones_like(freqs)
    f_weight[freqs < 150.0] = np.clip((freqs[freqs < 150.0] / 150.0) ** 2, 0.02, 1.0)
    f_weight[freqs > 7500.0] = np.clip(np.exp(-(freqs[freqs > 7500.0] - 7500.0) / 3500.0), 0.15, 1.0)
    f_weight = f_weight[:, np.newaxis]

    vocal_mask = np.clip(hp_mask * center_mask * f_weight * 1.15, 0.0, 0.96)
    Z_vocal = Z_mid * vocal_mask
    Z_mid_inst = Z_mid * (1.0 - vocal_mask)

    _, vocal_mono = signal.istft(Z_vocal, fs=sr, nperseg=nperseg, noverlap=noverlap)
    _, mid_inst = signal.istft(Z_mid_inst, fs=sr, nperseg=nperseg, noverlap=noverlap)

    n = len(audio)
    vocal_mono = _fit_length(vocal_mono, n)
    mid_inst = _fit_length(mid_inst, n)

    vocals = np.stack([vocal_mono, vocal_mono], axis=1).astype(np.float32)
    inst_l = mid_inst + side
    inst_r = mid_inst - side
    instrumental = np.stack([inst_l, inst_r], axis=1).astype(np.float32)

    return SeparatedStems(
        vocals=np.clip(vocals, -1.0, 1.0),
        instrumental=np.clip(instrumental, -1.0, 1.0),
        sample_rate=sr,
        engine_used="spectral_dsp",
    )


def _fit_length(arr: np.ndarray, target_len: int) -> np.ndarray:
    if len(arr) >= target_len:
        return arr[:target_len]
    out = np.zeros(target_len, dtype=arr.dtype)
    out[: len(arr)] = arr
    return out
