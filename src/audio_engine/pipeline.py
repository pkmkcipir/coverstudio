"""Pipeline orkestrasi lengkap CoverStudio Pro AI (Preview 15s, Full Render, Suara Cewek/Cowok, Stem Export, Batch Queue)."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
from scipy.io import wavfile

from ..config import AppSettings
from ..genres import StylePreset
from .ai_providers import AICoverProvider
from .analyzer import AudioAnalysis, analyze_audio, compute_waveform_peaks, load_audio_stereo
from .genre_arranger import generate_genre_arrangement
from .mastering import apply_mastering_chain, export_master_audio
from .stem_separator import separate_stems
from .vocal_processor import pitch_and_tempo_shift, process_vocals


def db_to_linear(db: float) -> float:
    if db <= -59.0:
        return 0.0
    return float(10.0 ** (db / 20.0))


@dataclass
class CoverJobParams:
    """Parameter kontrol pengguna untuk satu proyek cover lagu."""

    source_path: str
    preset: StylePreset
    output_dir: str
    output_format: str = "wav"
    semitones: float = 0.0
    tempo_ratio: float = 1.0
    voice_gender: str = "original"  # "original", "female", "male"
    gender_intensity: float = 0.65  # 0.15 .. 1.0
    vocal_profile: str = ""
    vocal_gain_db: float = 1.5
    harmony_gain_db: float = -6.0
    orig_inst_gain_db: float = -8.0
    new_arr_gain_db: float = -1.0
    ambience_level: float = 0.05
    reverb_room: float = 0.30
    harmony_mix: float = 0.20
    target_lufs: float = -14.0
    preview_only: bool = False
    preview_duration_sec: float = 15.0
    export_stems: bool = False
    mute_vocal: bool = False
    mute_harmony: bool = False
    mute_orig_inst: bool = False
    mute_new_arr: bool = False


@dataclass
class CoverRenderResult:
    """Hasil akhir proses rendering cover lagu."""

    output_path: str
    stems_dir: str | None
    analysis: AudioAnalysis
    output_waveform_peaks: list[float]
    engine_summary: str
    duration_sec: float


def run_cover_pipeline(
    params: CoverJobParams,
    settings: AppSettings,
    progress_cb: Callable[[int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> CoverRenderResult:
    """Menjalankan seluruh tahapan produksi cover lagu secara end-to-end."""

    def report(pct: int, msg: str) -> None:
        if cancel_check and cancel_check():
            raise InterruptedError("Proses dibatalkan oleh pengguna.")
        if progress_cb:
            progress_cb(pct, msg)

    src = Path(params.source_path)
    ffmpeg_bin = settings.ffmpeg_path or "ffmpeg"
    sr = settings.sample_rate

    report(5, "Menganalisis BPM, kunci nada, dan dinamika lagu...")
    analysis, full_audio = analyze_audio(src, ffmpeg_path=ffmpeg_bin, target_sr=sr)

    if params.preview_only:
        max_n = int(sr * params.preview_duration_sec)
        start_n = int(len(full_audio) * 0.15) if len(full_audio) > max_n * 2 else 0
        audio = full_audio[start_n : start_n + max_n]
    else:
        audio = full_audio

    report(15, "Memisahkan stem vokal & instrumen...")
    stems = separate_stems(
        audio=audio,
        sr=sr,
        source_path=src if not params.preview_only else None,
        use_demucs=settings.use_demucs_if_available and not params.preview_only,
        demucs_model=settings.demucs_model,
        ffmpeg_path=ffmpeg_bin,
        progress_cb=progress_cb,
    )

    report(34, f"Menyelaraskan nada ({params.semitones:+.0f} st) & tempo ({params.tempo_ratio:.2f}x)...")
    vocals_shifted = pitch_and_tempo_shift(
        stems.vocals, sr=sr, semitones=params.semitones, tempo_ratio=params.tempo_ratio, ffmpeg_path=ffmpeg_bin
    )
    inst_shifted = pitch_and_tempo_shift(
        stems.instrumental, sr=sr, semitones=params.semitones, tempo_ratio=params.tempo_ratio, ffmpeg_path=ffmpeg_bin
    )

    target_len = min(len(vocals_shifted), len(inst_shifted))
    vocals_shifted = vocals_shifted[:target_len]
    inst_shifted = inst_shifted[:target_len]

    gender_label = {"female": "Suara Cewek", "male": "Suara Cowok"}.get(params.voice_gender, "Suara Asli")
    report(48, f"Memproses vokal ({gender_label}) & harmoni ({params.preset.name})...")
    lead_vocal, harmony_vocal = process_vocals(
        vocals=vocals_shifted,
        sr=sr,
        preset=params.preset,
        vocal_profile_override=params.vocal_profile or params.preset.vocal_profile,
        reverb_override=params.reverb_room,
        harmony_override=params.harmony_mix,
        voice_gender=params.voice_gender,
        gender_intensity=params.gender_intensity,
        ffmpeg_path=ffmpeg_bin,
    )

    ai_provider = AICoverProvider(settings)
    ai_used = False
    ai_arr: np.ndarray | None = None
    if ai_provider.is_cloud_enabled():
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f_ref, tempfile.NamedTemporaryFile(
            suffix=".wav", delete=False
        ) as f_ai:
            ref_path = Path(f_ref.name)
            ai_out_path = Path(f_ai.name)
        try:
            pcm_ref = np.clip(inst_shifted * 32767.0, -32768, 32767).astype(np.int16)
            wavfile.write(str(ref_path), sr, pcm_ref)
            got = ai_provider.generate_ai_backing(
                source_audio_path=ref_path,
                preset=params.preset,
                duration_sec=int(target_len / sr),
                output_wav_path=ai_out_path,
                progress_cb=progress_cb,
            )
            if got and got.is_file():
                ai_arr, _ = load_audio_stereo(got, target_sr=sr, ffmpeg_path=ffmpeg_bin)
                ai_used = True
        finally:
            ref_path.unlink(missing_ok=True)
            ai_out_path.unlink(missing_ok=True)

    report(65, f"Menyusun aransemen musik genre {params.preset.genre} — {params.preset.name}...")
    shifted_key = (analysis.key_index + int(round(params.semitones))) % 12
    proc_arr, ambience = generate_genre_arrangement(
        length_samples=target_len,
        sr=sr,
        bpm=analysis.bpm,
        key_index=shifted_key,
        scale=analysis.scale,
        preset=params.preset,
        reference_audio=inst_shifted + vocals_shifted * 0.5,
        ambience_override=params.ambience_level,
    )

    if ai_used and ai_arr is not None:
        if len(ai_arr) >= target_len:
            ai_arr = ai_arr[:target_len]
        else:
            reps = (target_len // max(1, len(ai_arr))) + 1
            ai_arr = np.tile(ai_arr, (reps, 1))[:target_len]
        new_arrangement = 0.72 * ai_arr + 0.28 * proc_arr
    else:
        new_arrangement = proc_arr

    report(80, "Melakukan mixing 4-track stem & keseimbangan stereo...")
    g_voc = 0.0 if params.mute_vocal else db_to_linear(params.vocal_gain_db)
    g_harm = 0.0 if params.mute_harmony else db_to_linear(params.harmony_gain_db) * params.harmony_mix * 2.2
    g_orig = 0.0 if params.mute_orig_inst else db_to_linear(params.orig_inst_gain_db)
    g_arr = 0.0 if params.mute_new_arr else db_to_linear(params.new_arr_gain_db)

    mix = (
        lead_vocal * g_voc
        + harmony_vocal * g_harm
        + inst_shifted * g_orig
        + new_arrangement * g_arr
        + ambience
    )

    report(88, f"Mastering akhir & normalisasi loudness ({params.target_lufs:.1f} LUFS)...")
    mastered = apply_mastering_chain(mix, sr=sr, preset=params.preset)

    out_dir = Path(params.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gender_tag = "" if params.voice_gender == "original" else f"_{params.voice_gender}"
    suffix = "preview" if params.preview_only else f"{params.preset.id}{gender_tag}"
    ext = "wav" if params.preview_only else params.output_format.lower().lstrip(".")
    out_file = out_dir / f"{src.stem}_Cover_{suffix}.{ext}"

    report(94, f"Mengekspor file audio ({ext.upper()})...")
    export_master_audio(
        audio=mastered,
        sr=sr,
        output_path=out_file,
        audio_format=ext,
        target_lufs=params.target_lufs,
        ffmpeg_path=ffmpeg_bin,
        metadata={
            "title": f"{src.stem} ({params.preset.name} • {gender_label})",
            "genre": params.preset.genre,
            "comment": "Diproduksi dengan CoverStudio Pro AI",
        },
    )

    stems_dir_str: str | None = None
    if params.export_stems and not params.preview_only:
        s_dir = out_dir / f"{src.stem}_Stems_{params.preset.id}{gender_tag}"
        s_dir.mkdir(parents=True, exist_ok=True)
        export_master_audio(lead_vocal, sr, s_dir / "01_Vokal_Utama.wav", "wav", params.target_lufs, ffmpeg_bin)
        export_master_audio(harmony_vocal, sr, s_dir / "02_Harmoni_Vokal.wav", "wav", params.target_lufs, ffmpeg_bin)
        export_master_audio(
            new_arrangement * g_arr + inst_shifted * g_orig + ambience,
            sr,
            s_dir / "03_Instrumental_Cover.wav",
            "wav",
            params.target_lufs,
            ffmpeg_bin,
        )
        stems_dir_str = str(s_dir)

    out_peaks = compute_waveform_peaks(mastered, num_bars=180)
    engine_label = f"Vokal: {gender_label} | Stem: {stems.engine_used} | Arranger: {'AI Cloud + Studio DSP' if ai_used else 'Studio Adaptive DSP'}"
    report(100, "Selesai! Cover lagu siap diputar.")

    return CoverRenderResult(
        output_path=str(out_file),
        stems_dir=stems_dir_str,
        analysis=analysis,
        output_waveform_peaks=out_peaks,
        engine_summary=engine_label,
        duration_sec=round(len(mastered) / float(sr), 2),
    )
