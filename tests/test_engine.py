"""Unit & Integration Test untuk Engine Audio CoverStudio Pro AI (termasuk Suara Cewek & Cowok)."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.audio_engine.analyzer import analyze_audio
from src.audio_engine.pipeline import CoverJobParams, run_cover_pipeline
from src.config import AppSettings
from src.genres import STYLE_PRESETS, get_genres, get_preset_by_id


def _create_synthetic_song(path: Path, sr: int = 44100, dur_sec: float = 5.0) -> None:
    """Membuat sampel lagu stereo untuk uji pipeline lengkap."""
    n = int(sr * dur_sec)
    t = np.linspace(0.0, dur_sec, n, dtype=np.float32)

    vocal = np.zeros(n, dtype=np.float32)
    for i, freq in enumerate([440.0, 523.25, 587.33, 493.88, 440.0]):
        s0 = int(i * sr)
        s1 = min(n, int((i + 1) * sr))
        seg_t = t[s0:s1] - t[s0]
        vib = 1.0 + 0.006 * np.sin(2 * np.pi * 5.5 * seg_t)
        vocal[s0:s1] = 0.28 * np.sin(2 * np.pi * freq * vib * seg_t) * np.exp(-seg_t * 0.4)

    pad_l = 0.14 * np.sin(2 * np.pi * 261.63 * t) + 0.10 * np.sin(2 * np.pi * 329.63 * t)
    pad_r = 0.14 * np.sin(2 * np.pi * 392.00 * t) + 0.10 * np.sin(2 * np.pi * 261.63 * t)

    beat = np.zeros(n, dtype=np.float32)
    step = int(sr * 0.5)
    for pos in range(0, n, step):
        k_len = min(int(sr * 0.12), n - pos)
        kt = np.linspace(0.0, k_len / sr, k_len, dtype=np.float32)
        beat[pos : pos + k_len] += 0.35 * np.sin(2 * np.pi * 65.0 * kt) * np.exp(-kt * 18.0)

    stereo = np.stack([vocal + pad_l + beat, vocal + pad_r + beat], axis=1)
    wavfile.write(str(path), sr, (np.clip(stereo, -0.95, 0.95) * 32767.0).astype(np.int16))


def run_all_tests() -> None:
    assert len(get_genres()) == 12
    assert len(STYLE_PRESETS) == 24

    with tempfile.TemporaryDirectory(prefix="coverstudio_test_") as tmp:
        tmp_dir = Path(tmp)
        src_wav = tmp_dir / "lagu_uji.wav"
        _create_synthetic_song(src_wav)

        analysis, _ = analyze_audio(src_wav)
        print(f"[OK] Analyzer: BPM={analysis.bpm}, Key={analysis.key_label}")

        settings = AppSettings(output_dir=str(tmp_dir / "out"), use_demucs_if_available=False)

        for pid, fmt, gender in [
            ("jazz_smooth_lounge", "wav", "female"),
            ("lofi_rainy_vinyl", "mp3", "male"),
            ("dangdut_koplo_modern", "wav", "original"),
        ]:
            preset = get_preset_by_id(pid)
            params = CoverJobParams(
                source_path=str(src_wav),
                preset=preset,
                output_dir=settings.output_dir,
                output_format=fmt,
                voice_gender=gender,
                gender_intensity=0.75,
                tempo_ratio=preset.tempo_ratio,
            )
            res = run_cover_pipeline(params, settings)
            out_file = Path(res.output_path)
            assert out_file.is_file() and out_file.stat().st_size > 10_000
            print(f"[OK] Render {preset.name} | Gender={gender} | {out_file.stat().st_size:,} bytes")

    print("\nSEMUA PENGUJIAN ENGINE AUDIO (ASLI, CEWEK, COWOK) LULUS 100%!")


if __name__ == "__main__":
    run_all_tests()
