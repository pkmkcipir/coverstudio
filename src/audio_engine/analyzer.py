"""Analisis musikal audio: loader FFmpeg/WAV, deteksi BPM, estimasi kunci nada (Key/Scale), dan waveform."""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

from ..config import resolve_ffmpeg, subprocess_hidden_kwargs

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Profil Krumhansl-Schmuckler untuk estimasi tangga nada Mayor & Minor
MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


@dataclass
class AudioAnalysis:
    """Hasil analisis karakteristik musikal sebuah lagu."""

    file_path: str
    duration_sec: float
    sample_rate: int
    channels: int
    bpm: float
    key_index: int  # 0=C .. 11=B
    key_name: str
    scale: str  # "Major" atau "Minor"
    rms_db: float
    peak_db: float
    waveform_peaks: list[float]

    @property
    def key_label(self) -> str:
        return f"{self.key_name} {self.scale}"


def load_audio_stereo(
    file_path: str | Path,
    target_sr: int = 44100,
    ffmpeg_path: str = "",
    max_duration_sec: float | None = None,
) -> tuple[np.ndarray, int]:
    """Memuat berbagai format audio (MP3, WAV, FLAC, M4A, OGG) menjadi float32 stereo [-1, 1]."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"File audio tidak ditemukan: {path}")

    # Fast path jika sudah WAV dan tidak butuh trim/resample
    if path.suffix.lower() == ".wav" and max_duration_sec is None:
        try:
            sr, data = wavfile.read(str(path))
            if sr == target_sr:
                return _normalize_pcm(data), sr
        except Exception:
            pass

    ffmpeg_bin = resolve_ffmpeg(ffmpeg_path)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_wav = Path(tmp.name)

    try:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(path),
            "-vn",
            "-sn",
            "-dn",
        ]
        if max_duration_sec is not None:
            cmd += ["-t", f"{max_duration_sec:.2f}"]
        cmd += ["-ac", "2", "-ar", str(target_sr), "-f", "wav", "-acodec", "pcm_s16le", str(tmp_wav)]
        try:
            res = subprocess.run(cmd, check=False, **subprocess_hidden_kwargs())
        except FileNotFoundError as exc:
            raise RuntimeError(
                "FFmpeg tidak ditemukan di sistem. Silakan instal FFmpeg (winget install Gyan.FFmpeg) "
                "atau arahkan lokasi ffmpeg.exe di tab Pengaturan AI & Output."
            ) from exc

        if res.returncode != 0 or not tmp_wav.is_file() or tmp_wav.stat().st_size < 44:
            detail = (res.stderr or "").strip() or (res.stdout or "").strip()
            if not detail:
                detail = (
                    f"Kode keluar FFmpeg: {res.returncode} (binary: {ffmpeg_bin}). "
                    "Pastikan file ffmpeg.exe bukan shim rusak dan format audio valid."
                )
            raise RuntimeError(f"FFmpeg gagal membaca audio:\n{detail}")

        sr, data = wavfile.read(str(tmp_wav))
        return _normalize_pcm(data), sr
    finally:
        if tmp_wav.exists():
            tmp_wav.unlink(missing_ok=True)


def _normalize_pcm(data: np.ndarray) -> np.ndarray:
    """Konversi array PCM integer/float menjadi stereo float32 [-1, 1] berbentuk (N, 2)."""
    if data.dtype == np.int16:
        arr = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        arr = data.astype(np.float32) / 2147483648.0
    elif data.dtype == np.uint8:
        arr = (data.astype(np.float32) - 128.0) / 128.0
    else:
        arr = data.astype(np.float32)

    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    elif arr.shape[1] == 1:
        arr = np.repeat(arr, 2, axis=1)
    elif arr.shape[1] > 2:
        arr = arr[:, :2]
    return np.clip(arr, -1.0, 1.0)


def compute_waveform_peaks(audio: np.ndarray, num_bars: int = 180) -> list[float]:
    """Menghitung amplitudo puncak ternormalisasi untuk visualisasi waveform UI."""
    mono = np.mean(audio, axis=1) if audio.ndim == 2 else audio
    n = len(mono)
    if n == 0:
        return [0.0] * num_bars
    chunk = max(1, n // num_bars)
    usable = chunk * num_bars
    if usable > n:
        pad = np.zeros(usable - n, dtype=np.float32)
        mono = np.concatenate([mono, pad])
    else:
        mono = mono[:usable]
    reshaped = np.abs(mono.reshape(num_bars, chunk))
    peaks = np.max(reshaped, axis=1)
    max_p = float(np.max(peaks)) if np.max(peaks) > 1e-6 else 1.0
    return [round(float(p / max_p), 4) for p in peaks]


def estimate_bpm(mono: np.ndarray, sr: int) -> float:
    """Estimasi tempo BPM menggunakan spectral flux onset envelope & autokorelasi."""
    max_samples = min(len(mono), sr * 60)
    seg = mono[:max_samples]
    if len(seg) < sr * 2:
        return 110.0

    decim = max(1, sr // 11025)
    seg_ds = seg[::decim]
    sr_ds = sr / decim

    hop = 256
    nperseg = 1024
    _, _, Zxx = signal.stft(seg_ds, fs=sr_ds, nperseg=nperseg, noverlap=nperseg - hop)
    mag = np.abs(Zxx)
    flux = np.maximum(0.0, np.diff(mag, axis=1)).sum(axis=0)
    if np.max(flux) < 1e-6:
        return 110.0

    flux = flux - np.mean(flux)
    ac = signal.correlate(flux, flux, mode="full")[len(flux) - 1 :]
    fps = sr_ds / hop

    min_lag = max(1, int(fps * 60.0 / 175.0))
    max_lag = min(len(ac) - 1, int(fps * 60.0 / 65.0))
    if max_lag <= min_lag:
        return 110.0

    best_lag = min_lag + int(np.argmax(ac[min_lag : max_lag + 1]))
    bpm = 60.0 * fps / best_lag
    return round(float(np.clip(bpm, 65.0, 175.0)), 1)


def estimate_key(mono: np.ndarray, sr: int) -> tuple[int, str, str]:
    """Estimasi kunci nada (Key & Scale) menggunakan Chroma Energy & Krumhansl-Schmuckler."""
    max_samples = min(len(mono), sr * 45)
    seg = mono[:max_samples]
    if len(seg) < sr:
        return 0, "C", "Major"

    nfft = 4096
    freqs, psd = signal.welch(seg, fs=sr, nperseg=nfft, noverlap=nfft // 2)
    mask = (freqs >= 65.0) & (freqs <= 2000.0)
    f_valid = freqs[mask]
    p_valid = psd[mask]

    chroma = np.zeros(12, dtype=np.float64)
    if len(f_valid) > 0:
        midi = 69.0 + 12.0 * np.log2(f_valid / 440.0)
        pitch_classes = np.round(midi).astype(int) % 12
        for pc in range(12):
            chroma[pc] = np.sum(p_valid[pitch_classes == pc])

    if np.sum(chroma) < 1e-12:
        return 0, "C", "Major"
    chroma = chroma / np.linalg.norm(chroma)

    best_score = -1e9
    best_key = 0
    best_scale = "Major"

    for shift in range(12):
        maj_rot = np.roll(MAJOR_PROFILE, shift)
        min_rot = np.roll(MINOR_PROFILE, shift)
        maj_score = float(np.corrcoef(chroma, maj_rot)[0, 1])
        min_score = float(np.corrcoef(chroma, min_rot)[0, 1])
        if maj_score > best_score:
            best_score = maj_score
            best_key = shift
            best_scale = "Major"
        if min_score > best_score:
            best_score = min_score
            best_key = shift
            best_scale = "Minor"

    return best_key, NOTE_NAMES[best_key], best_scale


def analyze_audio(
    file_path: str | Path,
    ffmpeg_path: str = "",
    target_sr: int = 44100,
) -> tuple[AudioAnalysis, np.ndarray]:
    """Memuat dan menganalisis lagu secara lengkap."""
    audio, sr = load_audio_stereo(file_path, target_sr=target_sr, ffmpeg_path=ffmpeg_path)
    mono = np.mean(audio, axis=1)
    duration = len(audio) / float(sr)
    rms = float(np.sqrt(np.mean(audio**2)) + 1e-9)
    peak = float(np.max(np.abs(audio)) + 1e-9)
    bpm = estimate_bpm(mono, sr)
    key_idx, key_name, scale = estimate_key(mono, sr)
    peaks = compute_waveform_peaks(audio, num_bars=180)

    analysis = AudioAnalysis(
        file_path=str(file_path),
        duration_sec=round(duration, 2),
        sample_rate=sr,
        channels=2,
        bpm=bpm,
        key_index=key_idx,
        key_name=key_name,
        scale=scale,
        rms_db=round(20.0 * np.log10(rms), 2),
        peak_db=round(20.0 * np.log10(peak), 2),
        waveform_peaks=peaks,
    )
    return analysis, audio
