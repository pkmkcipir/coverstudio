"""Engine Aransemen Multi-Genre Adaptif (BPM-locked, Key-locked, Dynamic Envelope Following)."""

from __future__ import annotations

import numpy as np
from scipy import signal

from ..genres import StylePreset


def midi_to_hz(midi_note: float) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


def _compute_energy_envelope(reference_audio: np.ndarray, sr: int) -> np.ndarray:
    """Mengikuti dinamika lagu asli (verse pelan, chorus kuat, intro/outro fade) agar aransemen terasa hidup."""
    mono = np.mean(np.abs(reference_audio), axis=1)
    win = max(1, int(sr * 0.35))
    # Downsample untuk smoothing cepat
    step = max(1, win // 16)
    coarse = mono[::step]
    k = max(3, int((sr * 0.5) / step))
    smooth = np.convolve(coarse, np.ones(k, dtype=np.float32) / k, mode="same")
    env = np.interp(np.arange(len(mono)), np.arange(len(smooth)) * step, smooth).astype(np.float32)
    p95 = float(np.percentile(env, 95)) + 1e-6
    env = np.clip(env / p95, 0.18, 1.15)
    # Silence gate halus di awal/akhir
    env[mono < 0.002] *= 0.35
    return env


def _synth_kick(sr: int, style: str) -> np.ndarray:
    dur = 0.28 if style in ("edm", "rnb", "koplo") else 0.20
    n = int(sr * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    f0 = 150.0 if style in ("rock", "metal", "edm") else 115.0
    f1 = 42.0 if style in ("edm", "rnb", "lofi") else 52.0
    freq = f1 + (f0 - f1) * np.exp(-t * 28.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    env = np.exp(-t * (10.0 if style in ("edm", "rnb") else 15.0))
    click = np.exp(-t * 140.0) * 0.35 * np.sin(2.0 * np.pi * 1200.0 * t)
    sig = np.sin(phase) * env + click
    if style in ("rock", "metal", "edm"):
        sig = np.tanh(sig * 1.8)
    return sig.astype(np.float32)


def _synth_snare(sr: int, style: str, rng: np.random.Generator) -> np.ndarray:
    dur = 0.22 if style == "synth80s" else 0.16
    n = int(sr * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    if style == "jazz_brush":
        b, a = signal.butter(2, [1200 / (sr * 0.5), 7000 / (sr * 0.5)], btype="band")
        noise = signal.lfilter(b, a, noise).astype(np.float32)
        return (noise * np.exp(-t * 12.0) * 0.45).astype(np.float32)
    if style == "bossa" or style == "acoustic":
        # Rimshot / cajon slap hangat
        body = np.sin(2.0 * np.pi * 420.0 * t) * np.exp(-t * 45.0)
        return (0.55 * body + 0.35 * noise * np.exp(-t * 35.0)).astype(np.float32)
    if style == "koplo":
        # Kendang tak/dut khas koplo
        f = 240.0 + 180.0 * np.exp(-t * 32.0)
        body = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 16.0)
        slap = noise * np.exp(-t * 50.0) * 0.35
        return np.tanh((body * 0.85 + slap) * 1.5).astype(np.float32)

    body = np.sin(2.0 * np.pi * 195.0 * t) * np.exp(-t * 24.0)
    env_n = np.exp(-t * (9.0 if style == "synth80s" else 18.0))
    return np.clip(0.55 * body + 0.65 * noise * env_n, -1.0, 1.0).astype(np.float32)


def _synth_hihat(sr: int, open_hat: bool, rng: np.random.Generator) -> np.ndarray:
    dur = 0.20 if open_hat else 0.055
    n = int(sr * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    b, a = signal.butter(2, 6500.0 / (sr * 0.5), btype="high")
    hp = signal.lfilter(b, a, noise).astype(np.float32)
    decay = 14.0 if open_hat else 58.0
    return (hp * np.exp(-t * decay) * 0.42).astype(np.float32)


def _synth_chord_voice(
    freqs: list[float],
    dur_sec: float,
    sr: int,
    instrument: str,
) -> np.ndarray:
    """Mensintesis akor stereo berkarakter instrumen spesifik."""
    n = max(1, int(sr * dur_sec))
    t = np.linspace(0.0, dur_sec, n, dtype=np.float32)
    out_l = np.zeros(n, dtype=np.float32)
    out_r = np.zeros(n, dtype=np.float32)

    for idx, f in enumerate(freqs):
        pan = -0.35 + 0.7 * (idx / max(1, len(freqs) - 1))
        g_l = np.sqrt(0.5 * (1.0 - pan))
        g_r = np.sqrt(0.5 * (1.0 + pan))

        if instrument == "acoustic_guitar" or instrument == "cuk_cak":
            # Petikan kaya harmonik dengan serangan cepat (simulasi strum/pluck)
            delay = int(idx * sr * (0.012 if instrument == "acoustic_guitar" else 0.008))
            decay = 3.2 if instrument == "acoustic_guitar" else 7.5
            env = np.exp(-t * decay) * (1.0 - np.exp(-t * 180.0))
            wave = (
                0.55 * np.sin(2.0 * np.pi * f * t)
                + 0.28 * np.sin(2.0 * np.pi * 2.0 * f * t) * np.exp(-t * 4.5)
                + 0.14 * np.sin(2.0 * np.pi * 3.0 * f * t) * np.exp(-t * 7.0)
                + 0.08 * np.sin(2.0 * np.pi * 4.0 * f * t) * np.exp(-t * 10.0)
            ) * env
            if delay > 0 and delay < n:
                wave = np.pad(wave[:-delay], (delay, 0))
        elif instrument == "rhodes":
            # FM Bell-like Rhodes electric piano dengan tremolo lembut
            trem = 0.88 + 0.12 * np.sin(2.0 * np.pi * 4.2 * t)
            mod = 0.8 * np.exp(-t * 8.0) * np.sin(2.0 * np.pi * (f * 3.0) * t)
            env = np.exp(-t * 2.0) * (1.0 - np.exp(-t * 120.0))
            wave = np.sin(2.0 * np.pi * f * t + mod) * env * trem
        elif instrument == "overdrive_guitar":
            # Power chord elektrik terdistorsi hangat
            env = np.exp(-t * 1.8) * (1.0 - np.exp(-t * 200.0))
            raw = (
                0.7 * np.sin(2.0 * np.pi * f * t)
                + 0.45 * np.sin(2.0 * np.pi * f * 1.498 * t)
                + 0.35 * np.sin(2.0 * np.pi * f * 2.0 * t)
            )
            wave = np.tanh(raw * 3.4) * env * 0.55
        elif instrument == "synth_pad":
            # Detuned supersaw / analog pad stereo lebar
            env = (1.0 - np.exp(-t * 6.0)) * np.exp(-t * 0.65)
            w1 = signal.sawtooth(2.0 * np.pi * f * 0.996 * t)
            w2 = signal.sawtooth(2.0 * np.pi * f * 1.004 * t)
            wave = 0.28 * (w1 + w2) * env
        elif instrument == "strings":
            # Ansambel string sinematik dengan vibrato halus
            vib = 1.0 + 0.004 * np.sin(2.0 * np.pi * 5.2 * t)
            env = (1.0 - np.exp(-t * 3.8)) * np.exp(-t * 0.45)
            phase = 2.0 * np.pi * np.cumsum(f * vib) / sr
            wave = (0.5 * np.sin(phase) + 0.25 * np.sin(2 * phase) + 0.12 * np.sin(3 * phase)) * env
        elif instrument == "organ_skank":
            # Reggae organ staccato off-beat
            env = np.exp(-t * 11.0) * (1.0 - np.exp(-t * 220.0))
            wave = (
                0.55 * np.sin(2.0 * np.pi * f * t)
                + 0.30 * np.sin(2.0 * np.pi * 2 * f * t)
                + 0.20 * np.sin(2.0 * np.pi * 4 * f * t)
            ) * env
        else:  # grand_piano
            env = np.exp(-t * 2.4) * (1.0 - np.exp(-t * 160.0))
            wave = (
                0.60 * np.sin(2.0 * np.pi * f * t)
                + 0.26 * np.sin(2.0 * np.pi * 2 * f * t) * np.exp(-t * 3.5)
                + 0.12 * np.sin(2.0 * np.pi * 3 * f * t) * np.exp(-t * 5.5)
            ) * env

        out_l += wave.astype(np.float32) * g_l
        out_r += wave.astype(np.float32) * g_r

    stereo = np.stack([out_l, out_r], axis=1) / max(1.0, np.sqrt(len(freqs)))
    if instrument in ("synth_pad", "overdrive_guitar"):
        b, a = signal.butter(2, 3200.0 / (sr * 0.5), btype="low")
        stereo[:, 0] = signal.lfilter(b, a, stereo[:, 0]).astype(np.float32)
        stereo[:, 1] = signal.lfilter(b, a, stereo[:, 1]).astype(np.float32)
    return stereo


def _synth_bass_note(freq: float, dur_sec: float, sr: int, bass_style: str) -> np.ndarray:
    n = max(1, int(sr * dur_sec))
    t = np.linspace(0.0, dur_sec, n, dtype=np.float32)
    if bass_style in ("sub808", "reggae_dub", "koplo_sub"):
        env = np.exp(-t * 2.4) * (1.0 - np.exp(-t * 120.0))
        sig = np.sin(2.0 * np.pi * freq * t) + 0.18 * np.sin(4.0 * np.pi * freq * t)
        sig = np.tanh(sig * 1.4) * env
    elif bass_style == "synth_arp":
        env = np.exp(-t * 6.5) * (1.0 - np.exp(-t * 180.0))
        sig = 0.65 * signal.sawtooth(2.0 * np.pi * freq * t) * env
        b, a = signal.butter(2, 650.0 / (sr * 0.5), btype="low")
        sig = signal.lfilter(b, a, sig).astype(np.float32)
    elif bass_style == "rock_pick":
        env = np.exp(-t * 3.8) * (1.0 - np.exp(-t * 220.0))
        sig = np.tanh((np.sin(2 * np.pi * freq * t) + 0.45 * np.sin(4 * np.pi * freq * t)) * 1.9) * env
    else:  # upright, acoustic, finger, cello
        env = np.exp(-t * 3.0) * (1.0 - np.exp(-t * 90.0))
        sig = (0.75 * np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(4 * np.pi * freq * t)) * env
    return sig.astype(np.float32)


def _generate_ambience(length: int, sr: int, ambience_type: str, level: float, rng: np.random.Generator) -> np.ndarray:
    if ambience_type == "none" or level <= 0.001:
        return np.zeros((length, 2), dtype=np.float32)
    noise = rng.standard_normal((length, 2)).astype(np.float32)
    if ambience_type == "rain_cafe":
        b, a = signal.butter(2, [500 / (sr * 0.5), 4200 / (sr * 0.5)], btype="band")
        bed = np.stack([signal.lfilter(b, a, noise[:, 0]), signal.lfilter(b, a, noise[:, 1])], axis=1)
        # Tambahkan crackle vinyl halus
        pops = (rng.random(length) > 0.9994).astype(np.float32) * rng.uniform(-0.8, 0.8, length)
        bed[:, 0] += pops
        bed[:, 1] += pops * 0.7
        return (bed * level * 0.45).astype(np.float32)
    if ambience_type == "vinyl":
        b, a = signal.butter(2, 2400 / (sr * 0.5), btype="low")
        bed = np.stack([signal.lfilter(b, a, noise[:, 0]), signal.lfilter(b, a, noise[:, 1])], axis=1) * 0.15
        pops = (rng.random(length) > 0.9992).astype(np.float32) * rng.uniform(-0.9, 0.9, length)
        bed[:, 0] += pops
        bed[:, 1] += np.roll(pops, 7)
        return (bed * level * 0.5).astype(np.float32)
    # tape_hiss atau live_room
    b, a = signal.butter(2, 3500 / (sr * 0.5), btype="low")
    bed = np.stack([signal.lfilter(b, a, noise[:, 0]), signal.lfilter(b, a, noise[:, 1])], axis=1)
    return (bed * level * 0.18).astype(np.float32)


def _place(buf: np.ndarray, sample: np.ndarray, pos: int, gain: float = 1.0) -> None:
    if pos >= len(buf) or pos < 0:
        return
    end = min(len(buf), pos + len(sample))
    seg_len = end - pos
    if sample.ndim == 1:
        buf[pos:end, 0] += sample[:seg_len] * gain
        buf[pos:end, 1] += sample[:seg_len] * gain
    else:
        buf[pos:end] += sample[:seg_len] * gain


def generate_genre_arrangement(
    length_samples: int,
    sr: int,
    bpm: float,
    key_index: int,
    scale: str,
    preset: StylePreset,
    reference_audio: np.ndarray,
    ambience_override: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Menghasilkan aransemen instrumen multi-genre (stereo) yang terkunci pada BPM, Kunci Nada,
    dan dinamika energi lagu asli, beserta track ambience terpisah.
    """
    rng = np.random.default_rng(100 + key_index * 7)
    arr = np.zeros((length_samples, 2), dtype=np.float32)
    env = _compute_energy_envelope(reference_audio, sr)

    eff_bpm = float(np.clip(bpm * preset.tempo_ratio, 62.0, 185.0))
    beat_sec = 60.0 / eff_bpm
    sixteenth_sec = beat_sec / 4.0
    step_samples = max(1, int(sr * sixteenth_sec))

    # Progresi akor musikal berdasarkan tangga nada (I - V - vi - IV untuk Mayor, i - VI - III - VII untuk Minor)
    root_midi = 48 + (key_index % 12)  # Oktaf C3..B3
    if scale == "Major":
        prog = [
            (0, [0, 4, 7, 11]),   # Imaj7
            (7, [0, 4, 7]),       # V
            (9, [0, 3, 7, 10]),   # vi7
            (5, [0, 4, 7, 11]),   # IVmaj7
        ]
    else:
        prog = [
            (0, [0, 3, 7, 10]),   # i7
            (8, [0, 4, 7]),       # VI
            (3, [0, 4, 7, 11]),   # IIImaj7
            (10, [0, 4, 7]),      # VII
        ]

    # Pre-synthesize drum hits
    kick = _synth_kick(sr, preset.drum_style)
    snare = _synth_snare(sr, preset.drum_style, rng)
    hh_c = _synth_hihat(sr, False, rng)
    hh_o = _synth_hihat(sr, True, rng)

    total_steps = length_samples // step_samples + 1
    for step in range(total_steps):
        bar = step // 16
        s_in_bar = step % 16
        swing_offset = int(step_samples * preset.swing) if (s_in_bar % 2 == 1) else 0
        pos = step * step_samples + swing_offset
        if pos >= length_samples:
            break

        dyn = float(env[min(pos, length_samples - 1)])
        deg, intervals = prog[bar % len(prog)]
        chord_root = root_midi + deg

        # --- 1. DRUM & PERKUSI PER GENRE ---
        ds = preset.drum_style
        if ds == "edm":
            if s_in_bar % 4 == 0:
                _place(arr, kick, pos, 0.78 * dyn)
            if s_in_bar in (4, 12):
                _place(arr, snare, pos, 0.62 * dyn)
            if s_in_bar % 2 == 0:
                _place(arr, hh_o if s_in_bar % 4 == 2 else hh_c, pos, 0.38 * dyn)
        elif ds == "metal":
            if s_in_bar % 2 == 0:
                _place(arr, kick, pos, 0.75 * dyn)
            if s_in_bar in (4, 12):
                _place(arr, snare, pos, 0.72 * dyn)
            if s_in_bar % 4 == 0:
                _place(arr, hh_o, pos, 0.35 * dyn)
        elif ds == "koplo":
            # Pola kendang koplo sinkopasi: dut - tak - dut - dut - tak
            if s_in_bar in (0, 6, 8, 14):
                _place(arr, kick, pos, 0.78 * dyn)
            if s_in_bar in (3, 4, 10, 12, 15):
                _place(arr, snare, pos, 0.68 * dyn)
            if s_in_bar % 2 == 0:
                _place(arr, hh_c, pos, 0.25 * dyn)
        elif ds == "reggae":
            # One-drop reggae: kick & snare jatuh di beat 3 (step 8)
            if s_in_bar == 8:
                _place(arr, kick, pos, 0.72 * dyn)
                _place(arr, snare, pos, 0.58 * dyn)
            if s_in_bar % 2 == 0:
                _place(arr, hh_c, pos, 0.32 * dyn)
        elif ds == "jazz_brush":
            if s_in_bar in (0, 10):
                _place(arr, kick, pos, 0.38 * dyn)
            if s_in_bar in (4, 12):
                _place(arr, snare, pos, 0.42 * dyn)
            if s_in_bar in (0, 4, 7, 8, 12, 15):
                _place(arr, hh_o if s_in_bar in (0, 8) else hh_c, pos, 0.30 * dyn)
        elif ds == "bossa":
            if s_in_bar in (0, 3, 4, 8, 11, 12):
                _place(arr, kick, pos, 0.52 * dyn)
            if s_in_bar in (0, 3, 6, 10, 12):
                _place(arr, snare, pos, 0.44 * dyn)
            _place(arr, hh_c, pos, 0.18 * dyn)
        elif ds == "orchestral":
            if s_in_bar == 0 and bar % 2 == 0:
                _place(arr, kick, pos, 0.55 * dyn)
        elif ds == "keroncong":
            if s_in_bar in (0, 8):
                _place(arr, kick, pos, 0.40 * dyn)
            if s_in_bar in (4, 12):
                _place(arr, snare, pos, 0.26 * dyn)
        else:  # pop, rock, synth80s, lofi, rnb, acoustic
            if s_in_bar in (0, 6, 10):
                _place(arr, kick, pos, 0.68 * dyn)
            if s_in_bar in (4, 12):
                _place(arr, snare, pos, 0.58 * dyn)
            if s_in_bar % 2 == 0:
                _place(arr, hh_c, pos, 0.30 * dyn)

        # --- 2. BASSLINE HARMONIK ---
        bass_freq = midi_to_hz(chord_root - 12)
        if preset.bass_style == "synth_arp":
            if s_in_bar % 2 == 0:
                oct_mult = 2.0 if (s_in_bar % 4 == 2) else 1.0
                b_note = _synth_bass_note(bass_freq * oct_mult, sixteenth_sec * 1.6, sr, preset.bass_style)
                _place(arr, b_note, pos, 0.42 * dyn)
        elif s_in_bar in (0, 6, 8, 14):
            fifth_mult = 1.498 if s_in_bar == 14 else 1.0
            b_note = _synth_bass_note(bass_freq * fifth_mult, beat_sec * 0.95, sr, preset.bass_style)
            _place(arr, b_note, pos, 0.46 * dyn)

        # --- 3. INSTRUMEN AKOR / HARMONI ---
        chord_freqs = [midi_to_hz(chord_root + iv) for iv in intervals]
        if preset.chord_instrument == "organ_skank":
            # Off-beat skank pada beat 2 dan 4 (step 4 dan 12)
            if s_in_bar in (4, 12):
                ch_wav = _synth_chord_voice(chord_freqs, beat_sec * 0.45, sr, "organ_skank")
                _place(arr, ch_wav, pos, 0.45 * dyn)
        elif preset.chord_instrument == "cuk_cak":
            # Interlocking cuk-cak keroncong
            if s_in_bar % 2 == 0:
                ch_wav = _synth_chord_voice(chord_freqs, sixteenth_sec * 2.2, sr, "cuk_cak")
                _place(arr, ch_wav, pos, 0.34 * dyn)
        elif preset.chord_instrument in ("strings", "synth_pad"):
            if s_in_bar == 0:
                ch_wav = _synth_chord_voice(chord_freqs, beat_sec * 3.9, sr, preset.chord_instrument)
                _place(arr, ch_wav, pos, 0.42 * dyn)
        elif preset.chord_instrument == "overdrive_guitar":
            if s_in_bar in (0, 4, 8, 12):
                ch_wav = _synth_chord_voice(chord_freqs[:2], beat_sec * 0.95, sr, "overdrive_guitar")
                _place(arr, ch_wav, pos, 0.40 * dyn)
        else:  # acoustic_guitar, rhodes, grand_piano
            if s_in_bar in (0, 8):
                ch_wav = _synth_chord_voice(chord_freqs, beat_sec * 1.9, sr, preset.chord_instrument)
                _place(arr, ch_wav, pos, 0.44 * dyn)

    # Soft normalize agar aransemen punya headroom aman
    peak = float(np.max(np.abs(arr))) + 1e-6
    if peak > 0.85:
        arr = arr * (0.85 / peak)

    amb_level = preset.ambience_level if ambience_override is None else ambience_override
    ambience = _generate_ambience(length_samples, sr, preset.ambience_type, amb_level, rng)
    return arr.astype(np.float32), ambience.astype(np.float32)
