"""Rantai pemrosesan vokal kualitas studio: transformasi suara Cewek/Cowok, pitch/tempo shift, karakter vokal, harmoni, & reverb ruang."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

from ..config import resolve_ffmpeg, subprocess_hidden_kwargs
from ..genres import StylePreset


def pitch_and_tempo_shift(
    audio: np.ndarray,
    sr: int,
    semitones: float = 0.0,
    tempo_ratio: float = 1.0,
    ffmpeg_path: str = "ffmpeg",
) -> np.ndarray:
    """Mengubah nada dasar (semitone) dan tempo secara bersih melalui filter FFmpeg."""
    if abs(semitones) < 0.01 and abs(tempo_ratio - 1.0) < 0.005:
        return audio.copy()

    ffmpeg_bin = resolve_ffmpeg(ffmpeg_path)
    pitch_factor = 2.0 ** (semitones / 12.0)
    effective_tempo = tempo_ratio / pitch_factor

    filters: list[str] = []
    if abs(semitones) >= 0.01:
        filters.append(f"asetrate={sr * pitch_factor:.2f}")
        filters.append(f"aresample={sr}")

    t_rem = float(np.clip(effective_tempo, 0.35, 2.8))
    while t_rem > 2.0:
        filters.append("atempo=2.0")
        t_rem /= 2.0
    while t_rem < 0.5:
        filters.append("atempo=0.5")
        t_rem /= 0.5
    if abs(t_rem - 1.0) >= 0.002:
        filters.append(f"atempo={t_rem:.5f}")

    if not filters:
        return audio.copy()

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f_in, tempfile.NamedTemporaryFile(
        suffix=".wav", delete=False
    ) as f_out:
        in_path = Path(f_in.name)
        out_path = Path(f_out.name)

    try:
        pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
        wavfile.write(str(in_path), sr, pcm)
        cmd = [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-i",
            str(in_path),
            "-af",
            ",".join(filters),
            "-ac",
            "2",
            "-ar",
            str(sr),
            "-acodec",
            "pcm_s16le",
            str(out_path),
        ]
        res = subprocess.run(cmd, check=False, **subprocess_hidden_kwargs())
        if res.returncode != 0:
            return audio.copy()
        _, out_pcm = wavfile.read(str(out_path))
        out = out_pcm.astype(np.float32) / 32768.0
        if out.ndim == 1:
            out = np.stack([out, out], axis=1)
        return np.clip(out, -1.0, 1.0)
    finally:
        in_path.unlink(missing_ok=True)
        out_path.unlink(missing_ok=True)


def _biquad_filter(audio: np.ndarray, sr: int, ftype: str, freq: float, gain_db: float = 0.0, q: float = 0.707) -> np.ndarray:
    """Filter biquad EQ cepat (highpass, lowpass, peaking, lowshelf, highshelf)."""
    nyq = sr * 0.5
    freq = float(np.clip(freq, 25.0, nyq * 0.92))
    w0 = 2.0 * np.pi * freq / sr
    cos_w0 = np.cos(w0)
    sin_w0 = np.sin(w0)
    alpha = sin_w0 / (2.0 * max(q, 0.1))
    A = 10.0 ** (gain_db / 40.0)

    if ftype == "highpass":
        b = [(1 + cos_w0) / 2, -(1 + cos_w0), (1 + cos_w0) / 2]
        a = [1 + alpha, -2 * cos_w0, 1 - alpha]
    elif ftype == "lowpass":
        b = [(1 - cos_w0) / 2, 1 - cos_w0, (1 - cos_w0) / 2]
        a = [1 + alpha, -2 * cos_w0, 1 - alpha]
    elif ftype == "peaking":
        b = [1 + alpha * A, -2 * cos_w0, 1 - alpha * A]
        a = [1 + alpha / A, -2 * cos_w0, 1 - alpha / A]
    elif ftype == "lowshelf":
        sq = 2 * np.sqrt(A) * alpha
        b = [
            A * ((A + 1) - (A - 1) * cos_w0 + sq),
            2 * A * ((A - 1) - (A + 1) * cos_w0),
            A * ((A + 1) - (A - 1) * cos_w0 - sq),
        ]
        a = [
            (A + 1) + (A - 1) * cos_w0 + sq,
            -2 * ((A - 1) + (A + 1) * cos_w0),
            (A + 1) + (A - 1) * cos_w0 - sq,
        ]
    elif ftype == "highshelf":
        sq = 2 * np.sqrt(A) * alpha
        b = [
            A * ((A + 1) + (A - 1) * cos_w0 + sq),
            -2 * A * ((A - 1) + (A + 1) * cos_w0),
            A * ((A + 1) + (A - 1) * cos_w0 - sq),
        ]
        a = [
            (A + 1) - (A - 1) * cos_w0 + sq,
            2 * ((A - 1) - (A + 1) * cos_w0),
            (A + 1) - (A - 1) * cos_w0 - sq,
        ]
    else:
        return audio

    b_arr = np.array(b, dtype=np.float64) / a[0]
    a_arr = np.array(a, dtype=np.float64) / a[0]
    out = np.empty_like(audio)
    for ch in range(audio.shape[1]):
        out[:, ch] = signal.lfilter(b_arr, a_arr, audio[:, ch]).astype(np.float32)
    return out


def _spectral_formant_warp(audio: np.ndarray, sr: int, formant_ratio: float) -> np.ndarray:
    """
    Menggeser formant vokal (vocal tract resonance) pada domain STFT tanpa mengubah tempo.
    formant_ratio > 1.0 -> karakter vokal lebih feminin (Cewek).
    formant_ratio < 1.0 -> karakter vokal lebih maskulin/dalam (Cowok).
    """
    if abs(formant_ratio - 1.0) < 0.01:
        return audio

    nperseg = 1024
    noverlap = 768
    out_channels = []
    for ch in range(audio.shape[1]):
        freqs, _, Zxx = signal.stft(audio[:, ch], fs=sr, nperseg=nperseg, noverlap=noverlap)
        mag = np.abs(Zxx) + 1e-8
        phase = np.angle(Zxx)

        # Ekstrak envelope spektral halus (formant) via cepstral smoothing sederhana
        log_mag = np.log(mag)
        ceps = np.fft.irfft(log_mag, axis=0)
        lifter = np.zeros(ceps.shape[0], dtype=np.float32)
        cutoff = 28  # menangkap formant vokal, memisahkan fine pitch harmonics
        lifter[:cutoff] = 1.0
        lifter[-cutoff:] = 1.0
        env_log = np.fft.rfft(ceps * lifter[:, np.newaxis], axis=0).real[: mag.shape[0]]
        env = np.exp(env_log)

        # Warp envelope formant sesuai formant_ratio
        src_bins = np.arange(mag.shape[0], dtype=np.float32)
        warped_bins = np.clip(src_bins / formant_ratio, 0, mag.shape[0] - 1)
        warped_env = np.empty_like(env)
        for t_idx in range(env.shape[1]):
            warped_env[:, t_idx] = np.interp(warped_bins, src_bins, env[:, t_idx])

        # Terapkan rasio perubahan formant ke spektrum asli (pitch tetap selaras dengan musik!)
        gain = np.clip(warped_env / (env + 1e-8), 0.25, 3.8)
        Z_warped = (mag * gain) * np.exp(1j * phase)
        _, rec = signal.istft(Z_warped, fs=sr, nperseg=nperseg, noverlap=noverlap)
        if len(rec) >= len(audio):
            rec = rec[: len(audio)]
        else:
            rec = np.pad(rec, (0, len(audio) - len(rec)))
        out_channels.append(rec.astype(np.float32))

    return np.clip(np.stack(out_channels, axis=1), -1.0, 1.0)


def apply_voice_gender_transform(
    vocals: np.ndarray,
    sr: int,
    voice_gender: str = "original",
    intensity: float = 0.65,
) -> np.ndarray:
    """
    Transformasi karakter suara Cewek / Cowok berbasis Formant Warping & Resonansi Vokal:
    - 'original': tanpa ubahan gender.
    - 'female': menggeser formant naik (1.10x - 1.24x), mengurangi chestiness 160 Hz, menonjolkan silkiness 4.5-9 kHz.
    - 'male': menggeser formant turun (0.80x - 0.90x), menambah resonansi dada 150-240 Hz, menghaluskan sibilance tajam.
    """
    mode = (voice_gender or "original").lower()
    if mode == "original":
        return vocals

    amt = float(np.clip(intensity, 0.15, 1.0))
    v = vocals.copy()

    if mode == "female":
        formant_ratio = 1.0 + 0.22 * amt  # 1.03x .. 1.22x
        v = _spectral_formant_warp(v, sr, formant_ratio=formant_ratio)
        v = _biquad_filter(v, sr, "highpass", 135.0)
        v = _biquad_filter(v, sr, "peaking", 180.0, gain_db=-3.5 * amt, q=1.0)
        v = _biquad_filter(v, sr, "peaking", 2900.0, gain_db=2.2 * amt, q=1.1)
        v = _biquad_filter(v, sr, "highshelf", 6800.0, gain_db=3.2 * amt)
    elif mode == "male":
        formant_ratio = 1.0 - 0.19 * amt  # 0.81x .. 0.97x
        v = _spectral_formant_warp(v, sr, formant_ratio=formant_ratio)
        v = _biquad_filter(v, sr, "peaking", 165.0, gain_db=4.0 * amt, q=0.9)
        v = _biquad_filter(v, sr, "peaking", 420.0, gain_db=1.8 * amt, q=1.0)
        v = _biquad_filter(v, sr, "peaking", 3600.0, gain_db=-1.5 * amt, q=1.2)
        v = _biquad_filter(v, sr, "highshelf", 8500.0, gain_db=-1.5 * amt)

    return np.clip(v, -1.0, 1.0).astype(np.float32)


def _soft_compressor(audio: np.ndarray, sr: int, threshold_db: float = -18.0, ratio: float = 3.2) -> np.ndarray:
    """Kompresor vokal studio dengan envelope follower halus agar dinamika konsisten."""
    mono = np.max(np.abs(audio), axis=1)
    win = max(1, int(sr * 0.015))
    kernel = np.ones(win, dtype=np.float32) / win
    env = np.convolve(mono, kernel, mode="same") + 1e-7
    env_db = 20.0 * np.log10(env)
    over_db = np.maximum(0.0, env_db - threshold_db)
    gain_reduction_db = over_db * (1.0 - 1.0 / ratio)
    gain = 10.0 ** (-gain_reduction_db / 20.0)
    makeup = 10.0 ** (min(5.0, abs(threshold_db) * 0.18) / 20.0)
    return np.clip(audio * gain[:, np.newaxis] * makeup, -1.0, 1.0)


def _studio_reverb(audio: np.ndarray, sr: int, wet: float = 0.30, decay_sec: float = 1.6) -> np.ndarray:
    """Reverb ruang stereo konvolusi sintetis (early reflections + tail eksponensial teredam)."""
    if wet <= 0.01:
        return audio
    ir_len = int(sr * np.clip(decay_sec, 0.3, 3.5))
    rng = np.random.default_rng(42)
    t = np.linspace(0.0, decay_sec, ir_len, dtype=np.float32)
    env = np.exp(-5.5 * t / max(decay_sec, 0.2))

    ir_l = rng.standard_normal(ir_len).astype(np.float32) * env
    ir_r = rng.standard_normal(ir_len).astype(np.float32) * env

    for delay_ms, amp in [(12, 0.7), (23, 0.55), (37, 0.4), (54, 0.3)]:
        idx = int(sr * delay_ms / 1000.0)
        if idx < ir_len:
            ir_l[idx] += amp
            ir_r[min(ir_len - 1, idx + int(sr * 0.003))] += amp * 0.9

    b, a = signal.butter(2, 4800.0 / (sr * 0.5), btype="low")
    ir_l = signal.lfilter(b, a, ir_l).astype(np.float32)
    ir_r = signal.lfilter(b, a, ir_r).astype(np.float32)

    norm = max(float(np.sqrt(np.sum(ir_l**2))), 1e-6)
    ir_l /= norm
    ir_r /= norm

    wet_l = signal.fftconvolve(audio[:, 0], ir_l, mode="full")[: len(audio)]
    wet_r = signal.fftconvolve(audio[:, 1], ir_r, mode="full")[: len(audio)]
    wet_sig = np.stack([wet_l, wet_r], axis=1).astype(np.float32)
    return np.clip((1.0 - wet * 0.45) * audio + wet * wet_sig, -1.0, 1.0)


def process_vocals(
    vocals: np.ndarray,
    sr: int,
    preset: StylePreset,
    vocal_profile_override: str | None = None,
    reverb_override: float | None = None,
    harmony_override: float | None = None,
    voice_gender: str = "original",
    gender_intensity: float = 0.65,
    ffmpeg_path: str = "ffmpeg",
) -> tuple[np.ndarray, np.ndarray]:
    """
    Memproses vokal utama (termasuk transformasi suara Cewek/Cowok) dan menghasilkan track harmoni vokal terpisah.
    Mengembalikan: (lead_vocal_processed, harmony_vocal_processed).
    """
    profile = vocal_profile_override or preset.vocal_profile
    reverb_wet = preset.reverb_room if reverb_override is None else reverb_override
    harmony_mix = preset.harmony_mix if harmony_override is None else harmony_override

    v = vocals.copy()
    # 1. Clean high-pass untuk membuang rumble < 85 Hz
    v = _biquad_filter(v, sr, "highpass", 85.0)

    # 2. Transformasi karakter suara Cewek / Cowok (Formant Warping)
    v = apply_voice_gender_transform(v, sr=sr, voice_gender=voice_gender, intensity=gender_intensity)

    # 3. Karakter EQ & Saturasi per gaya vokal
    if profile == "warm_tube":
        v = _biquad_filter(v, sr, "lowshelf", 220.0, gain_db=2.8)
        v = _biquad_filter(v, sr, "peaking", 3200.0, gain_db=1.8, q=1.1)
        v = np.tanh(v * 1.35) / np.tanh(1.35)
    elif profile == "airy_intimate":
        v = _biquad_filter(v, sr, "highshelf", 7500.0, gain_db=3.8)
        v = _biquad_filter(v, sr, "peaking", 280.0, gain_db=1.5, q=1.0)
        v = _biquad_filter(v, sr, "peaking", 2400.0, gain_db=1.5, q=1.2)
    elif profile == "raspy_rock":
        v = _biquad_filter(v, sr, "peaking", 1800.0, gain_db=3.5, q=1.2)
        v = _biquad_filter(v, sr, "highshelf", 5000.0, gain_db=2.5)
        v = np.tanh(v * 2.1) / np.tanh(2.1)
    elif profile == "radio_lofi":
        v = _biquad_filter(v, sr, "highpass", 260.0)
        v = _biquad_filter(v, sr, "lowpass", 4200.0)
        v = np.tanh(v * 1.6) / np.tanh(1.6)
    elif profile == "ethereal":
        v = _biquad_filter(v, sr, "highshelf", 6000.0, gain_db=3.0)
        reverb_wet = max(reverb_wet, 0.48)
    elif profile == "choir_rich":
        v = _biquad_filter(v, sr, "lowshelf", 200.0, gain_db=2.0)
        v = _biquad_filter(v, sr, "highshelf", 5500.0, gain_db=2.5)
        harmony_mix = max(harmony_mix, 0.30)
    elif profile == "club_bright":
        v = _biquad_filter(v, sr, "highpass", 110.0)
        v = _biquad_filter(v, sr, "peaking", 3800.0, gain_db=3.0, q=1.0)
        v = _biquad_filter(v, sr, "highshelf", 8500.0, gain_db=3.5)
    else:  # natural_studio
        v = _biquad_filter(v, sr, "peaking", 3000.0, gain_db=1.5, q=1.0)
        v = _biquad_filter(v, sr, "highshelf", 8000.0, gain_db=1.5)

    # 4. Studio Vocal Compression
    v = _soft_compressor(v, sr, threshold_db=-18.0, ratio=3.4)

    # 5. Reverb ruang natural
    lead = _studio_reverb(v, sr, wet=reverb_wet, decay_sec=preset.reverb_decay)

    # 6. Backing Vocal Harmony (stereo widened + interval shift + subtle Haas delay)
    if harmony_mix > 0.02:
        harm = pitch_and_tempo_shift(
            v, sr=sr, semitones=float(preset.harmony_interval), tempo_ratio=1.0, ffmpeg_path=ffmpeg_path
        )
        n = len(lead)
        if len(harm) > n:
            harm = harm[:n]
        elif len(harm) < n:
            pad = np.zeros((n - len(harm), 2), dtype=np.float32)
            harm = np.vstack([harm, pad])

        delay_s = int(sr * 0.014)
        harm_l = np.roll(harm[:, 0], delay_s)
        harm_r = np.roll(harm[:, 1], -delay_s)
        harm = np.stack([harm_l, harm_r], axis=1)
        harm = _biquad_filter(harm, sr, "lowpass", 5500.0)
        harm = _studio_reverb(harm, sr, wet=min(0.65, reverb_wet + 0.18), decay_sec=preset.reverb_decay * 1.2)
    else:
        harm = np.zeros_like(lead)

    return lead.astype(np.float32), harm.astype(np.float32)
