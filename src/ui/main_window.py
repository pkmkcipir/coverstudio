"""Jendela Utama CoverStudio Pro AI — Edisi Elegan dengan Pilihan Suara Cewek / Cowok."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..audio_engine.analyzer import AudioAnalysis, analyze_audio
from ..audio_engine.pipeline import CoverJobParams, CoverRenderResult, run_cover_pipeline
from ..config import AppSettings, ConfigManager, find_demucs, find_ffmpeg, get_app_root, is_working_ffmpeg, resolve_ffmpeg
from ..genres import STYLE_PRESETS, StylePreset, get_genres, get_presets_by_genre
from .widgets import AudioDropZone, StylePresetCard, WaveformVisualizer

VOCAL_PROFILES = [
    ("natural_studio", "Natural Studio (Jernih & Seimbang)"),
    ("warm_tube", "Warm Vintage Tube (Hangat & Tebal)"),
    ("airy_intimate", "Airy Intimate (Dekat & Lembut)"),
    ("raspy_rock", "Raspy Rock Drive (Tegas & Berenergi)"),
    ("radio_lofi", "Radio Lo-Fi Tape (Nostalgia Hangat)"),
    ("ethereal", "Ethereal Dreamy (Ruang Luas & Halus)"),
    ("choir_rich", "Choir Rich Harmony (Paduan Suara Megah)"),
    ("club_bright", "Club / Pop Bright (Berkilau & Modern)"),
]

LUFS_PRESETS = [
    (-14.0, "-14 LUFS (Spotify / YouTube Standard)"),
    (-16.0, "-16 LUFS (Apple Music / Dinamis)"),
    (-11.0, "-11 LUFS (Rock / Pop Modern Keras)"),
    (-9.5, "-9.5 LUFS (EDM / Festival / Club)"),
    (-23.0, "-23 LUFS (Broadcast TV EBU R128)"),
]


class AnalyzeWorker(QThread):
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, file_path: str, ffmpeg_path: str, sample_rate: int) -> None:
        super().__init__()
        self.file_path = file_path
        self.ffmpeg_path = ffmpeg_path
        self.sample_rate = sample_rate

    def run(self) -> None:
        try:
            analysis, _ = analyze_audio(self.file_path, ffmpeg_path=self.ffmpeg_path, target_sr=self.sample_rate)
            self.finished_ok.emit(analysis)
        except Exception as exc:
            self.failed.emit(str(exc))


class RenderWorker(QThread):
    progress = Signal(int, str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, jobs: list[CoverJobParams], settings: AppSettings) -> None:
        super().__init__()
        self.jobs = jobs
        self.settings = settings
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        results: list[CoverRenderResult] = []
        total = len(self.jobs)
        try:
            for idx, job in enumerate(self.jobs):
                prefix = f"[{idx + 1}/{total} • {job.preset.name}] " if total > 1 else ""

                def cb(pct: int, msg: str) -> None:
                    overall = int(((idx + pct / 100.0) / total) * 100)
                    self.progress.emit(overall, prefix + msg)

                res = run_cover_pipeline(
                    params=job,
                    settings=self.settings,
                    progress_cb=cb,
                    cancel_check=lambda: self._cancelled,
                )
                results.append(res)
            self.finished_ok.emit(results)
        except InterruptedError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Gagal memproses cover: {exc}")


class MainWindow(QMainWindow):
    """Jendela Studio Utama CoverStudio Pro AI (Obsidian & Champagne Gold Edition)."""

    def __init__(self) -> None:
        super().__init__()
        self.config_mgr = ConfigManager()
        self.settings = self.config_mgr.settings
        self.current_source_path: str | None = None
        self.current_analysis: AudioAnalysis | None = None
        self.current_preset: StylePreset = STYLE_PRESETS[0]
        self.selected_voice_gender: str = "original"
        self.last_cover_path: str | None = None
        self.batch_queue: list[StylePreset] = []
        self.style_cards: list[StylePresetCard] = []

        self.analyze_worker: AnalyzeWorker | None = None
        self.render_worker: RenderWorker | None = None

        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(0.85)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.positionChanged.connect(self._on_player_position)
        self.active_play_target = "cover"

        self._init_window()
        self._build_ui()
        self._load_genre_styles(get_genres()[0])
        self._apply_preset_to_controls(self.current_preset)
        self._refresh_engine_badges()

    def _init_window(self) -> None:
        self.setWindowTitle(f"{__app_name__} v{__version__} — Studio Cover Lagu Multi-Genre Windows 11")
        self.resize(1380, 880)
        self.setMinimumSize(1140, 760)
        icon_path = get_app_root() / "assets" / "app_icon.png"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        # === HEADER BAR ===
        header = QHBoxLayout()
        icon_lbl = QLabel()
        icon_path = get_app_root() / "assets" / "app_icon.png"
        if icon_path.is_file():
            icon_lbl.setPixmap(
                QPixmap(str(icon_path)).scaled(
                    44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        t_lbl = QLabel(f"{__app_name__}")
        t_lbl.setObjectName("AppTitle")
        s_lbl = QLabel("Mastering Studio Cover Lagu Multi-Genre & Karakter Vokal Cewek / Cowok — Windows 11")
        s_lbl.setObjectName("AppSubtitle")
        title_col.addWidget(t_lbl)
        title_col.addWidget(s_lbl)

        self.badge_ffmpeg = QLabel("FFmpeg: Memeriksa...")
        self.badge_ffmpeg.setObjectName("MetricBadge")
        self.badge_demucs = QLabel("Stem AI: Memeriksa...")
        self.badge_demucs.setObjectName("MetricBadge")
        self.badge_bpm = QLabel("BPM: —")
        self.badge_bpm.setObjectName("MetricBadge")
        self.badge_key = QLabel("Kunci: —")
        self.badge_key.setObjectName("MetricBadge")

        header.addWidget(icon_lbl)
        header.addLayout(title_col, 1)
        header.addWidget(self.badge_bpm)
        header.addWidget(self.badge_key)
        header.addWidget(self.badge_demucs)
        header.addWidget(self.badge_ffmpeg)
        root.addLayout(header)

        # === AUDIO DROP ZONE ===
        self.drop_zone = AudioDropZone()
        self.drop_zone.browse_btn.clicked.connect(self._browse_source_audio)
        self.drop_zone.file_dropped.connect(self._load_source_audio)
        root.addWidget(self.drop_zone)

        # === MAIN TABS ===
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self.tabs.addTab(self._build_studio_tab(), "Studio Cover && Genre")
        self.tabs.addTab(self._build_batch_tab(), "Antrean Batch Multi-Genre")
        self.tabs.addTab(self._build_settings_tab(), "Pengaturan AI && Output")

        # === FOOTER ACTION & PROGRESS BAR ===
        footer = QFrame()
        footer.setObjectName("Card")
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(14, 10, 14, 10)
        fl.setSpacing(8)

        prog_row = QHBoxLayout()
        self.status_lbl = QLabel("Siap. Pilih file lagu, tentukan suara Cewek/Cowok, lalu pilih genre & gaya cover.")
        self.status_lbl.setStyleSheet("color: #CBD5E1; font-weight: 600; border: none;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedWidth(280)
        prog_row.addWidget(self.status_lbl, 1)
        prog_row.addWidget(self.progress_bar)
        fl.addLayout(prog_row)

        btn_row = QHBoxLayout()
        self.btn_play_orig = QPushButton("Putar Asli")
        self.btn_play_orig.clicked.connect(lambda: self._toggle_play("orig"))
        self.btn_play_orig.setEnabled(False)

        self.btn_play_cover = QPushButton("Putar Hasil Cover")
        self.btn_play_cover.clicked.connect(lambda: self._toggle_play("cover"))
        self.btn_play_cover.setEnabled(False)

        self.btn_stop = QPushButton("Stop")
        self.btn_stop.clicked.connect(self.player.stop)

        self.btn_open_folder = QPushButton("Buka Folder Output")
        self.btn_open_folder.clicked.connect(self._open_output_folder)

        self.btn_add_batch = QPushButton("+ Tambah ke Batch")
        self.btn_add_batch.clicked.connect(self._add_current_to_batch)

        self.btn_preview = QPushButton("Preview Cepat (15 Detik)")
        self.btn_preview.setObjectName("PreviewBtn")
        self.btn_preview.clicked.connect(lambda: self._start_render(preview_only=True))

        self.btn_render = QPushButton("Render Cover Penuh")
        self.btn_render.setObjectName("PrimaryBtn")
        self.btn_render.clicked.connect(lambda: self._start_render(preview_only=False))

        self.btn_cancel = QPushButton("Batal")
        self.btn_cancel.setObjectName("DangerBtn")
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self._cancel_render)

        btn_row.addWidget(self.btn_play_orig)
        btn_row.addWidget(self.btn_play_cover)
        btn_row.addWidget(self.btn_stop)
        btn_row.addWidget(self.btn_open_folder)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_add_batch)
        btn_row.addWidget(self.btn_preview)
        btn_row.addWidget(self.btn_render)
        btn_row.addWidget(self.btn_cancel)
        fl.addLayout(btn_row)

        root.addWidget(footer)

    def _build_studio_tab(self) -> QWidget:
        page = QWidget()
        grid = QHBoxLayout(page)
        grid.setContentsMargins(12, 12, 12, 12)
        grid.setSpacing(14)

        # KOLOM 1: DAFTAR 12 GENRE
        col1 = QVBoxLayout()
        lbl_g = QLabel("1. Pilih Genre Musik (12 Genre)")
        lbl_g.setStyleSheet("font-weight: 700; color: #E2B76E; font-size: 13px;")
        self.genre_list = QListWidget()
        self.genre_list.setFixedWidth(226)
        for g in get_genres():
            self.genre_list.addItem(g)
        self.genre_list.setCurrentRow(0)
        self.genre_list.currentTextChanged.connect(self._load_genre_styles)
        col1.addWidget(lbl_g)
        col1.addWidget(self.genre_list, 1)

        # KOLOM 2: KARTU GAYA + DUAL WAVEFORM
        col2 = QVBoxLayout()
        lbl_s = QLabel("2. Pilih Gaya Aransemen (24 Preset Studio)")
        lbl_s.setStyleSheet("font-weight: 700; color: #E2B76E; font-size: 13px;")
        col2.addWidget(lbl_s)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.styles_container = QWidget()
        self.styles_layout = QVBoxLayout(self.styles_container)
        self.styles_layout.setContentsMargins(0, 0, 4, 0)
        self.styles_layout.setSpacing(8)
        scroll.setWidget(self.styles_container)
        col2.addWidget(scroll, 2)

        wf_box = QGroupBox("Visualisasi Waveform (Audio Asli vs Hasil Cover)")
        wf_l = QVBoxLayout(wf_box)
        wf_l.setSpacing(8)
        self.wf_orig = WaveformVisualizer("#60A5FA", "Audio Asli")
        self.wf_cover = WaveformVisualizer("#E2B76E", "Hasil Cover")
        wf_l.addWidget(self.wf_orig)
        wf_l.addWidget(self.wf_cover)
        col2.addWidget(wf_box, 1)

        # KOLOM 3: PILIHAN SUARA CEWEK/COWOK, KONTROL VOKAL & 4-TRACK STEM MIXER
        col3 = QVBoxLayout()
        col3.setSpacing(10)

        # Grup 3: Pilihan Suara Vokal (Cewek / Cowok / Asli) & Kontrol Musikal
        grp_style = QGroupBox("3. Pilihan Suara (Cewek / Cowok) && Karakter Vokal")
        form = QFormLayout(grp_style)
        form.setSpacing(8)

        # Segmented Pill Selector: Asli | Cewek | Cowok
        gender_row = QHBoxLayout()
        gender_row.setSpacing(6)
        self.gender_group = QButtonGroup(self)
        self.gender_group.setExclusive(True)

        self.btn_voice_orig = QPushButton("Asli")
        self.btn_voice_female = QPushButton("Suara Cewek")
        self.btn_voice_male = QPushButton("Suara Cowok")
        for btn, mode in [
            (self.btn_voice_orig, "original"),
            (self.btn_voice_female, "female"),
            (self.btn_voice_male, "male"),
        ]:
            btn.setObjectName("GenderBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, m=mode: self._on_voice_gender_changed(m))
            self.gender_group.addButton(btn)
            gender_row.addWidget(btn)
        self.btn_voice_orig.setChecked(True)

        self.slider_formant = QSlider(Qt.Orientation.Horizontal)
        self.slider_formant.setRange(15, 100)
        self.slider_formant.setValue(65)
        self.lbl_formant = QLabel("65%")
        self.slider_formant.valueChanged.connect(lambda v: self.lbl_formant.setText(f"{v}%"))
        formant_row = QHBoxLayout()
        formant_row.addWidget(self.slider_formant, 1)
        formant_row.addWidget(self.lbl_formant)

        self.spin_semitones = QSpinBox()
        self.spin_semitones.setRange(-12, 12)
        self.spin_semitones.setSuffix(" semitone")

        self.spin_tempo = QDoubleSpinBox()
        self.spin_tempo.setRange(0.70, 1.40)
        self.spin_tempo.setSingleStep(0.02)
        self.spin_tempo.setSuffix("x")

        self.combo_vocal = QComboBox()
        for vid, vlabel in VOCAL_PROFILES:
            self.combo_vocal.addItem(vlabel, vid)

        self.slider_reverb = QSlider(Qt.Orientation.Horizontal)
        self.slider_reverb.setRange(0, 85)
        self.lbl_reverb = QLabel("30%")
        self.slider_reverb.valueChanged.connect(lambda v: self.lbl_reverb.setText(f"{v}%"))
        rev_row = QHBoxLayout()
        rev_row.addWidget(self.slider_reverb, 1)
        rev_row.addWidget(self.lbl_reverb)

        self.slider_harmony = QSlider(Qt.Orientation.Horizontal)
        self.slider_harmony.setRange(0, 80)
        self.lbl_harmony = QLabel("20%")
        self.slider_harmony.valueChanged.connect(lambda v: self.lbl_harmony.setText(f"{v}%"))
        harm_row = QHBoxLayout()
        harm_row.addWidget(self.slider_harmony, 1)
        harm_row.addWidget(self.lbl_harmony)

        self.slider_ambience = QSlider(Qt.Orientation.Horizontal)
        self.slider_ambience.setRange(0, 40)
        self.lbl_ambience = QLabel("5%")
        self.slider_ambience.valueChanged.connect(lambda v: self.lbl_ambience.setText(f"{v}%"))
        amb_row = QHBoxLayout()
        amb_row.addWidget(self.slider_ambience, 1)
        amb_row.addWidget(self.lbl_ambience)

        form.addRow("Jenis Suara:", gender_row)
        form.addRow("Karakter Formant:", formant_row)
        form.addRow("Transposisi Nada:", self.spin_semitones)
        form.addRow("Kecepatan Tempo:", self.spin_tempo)
        form.addRow("Gaya Vokal:", self.combo_vocal)
        form.addRow("Ruang Reverb:", rev_row)
        form.addRow("Backing Harmoni:", harm_row)
        form.addRow("Ambience / Vinyl:", amb_row)
        col3.addWidget(grp_style)

        # Grup 4: 4-Track Stem Mixer
        grp_mix = QGroupBox("4. Studio 4-Track Stem Mixer")
        mg = QGridLayout(grp_mix)
        mg.setSpacing(6)

        self.sl_voc, self.lbl_voc, self.mute_voc = self._make_mixer_row(mg, 0, "Vokal Utama", -24, 9, 2)
        self.sl_harm, self.lbl_harm, self.mute_harm = self._make_mixer_row(mg, 1, "Harmoni Vokal", -24, 6, -6)
        self.sl_orig, self.lbl_orig, self.mute_orig = self._make_mixer_row(mg, 2, "Instrumen Asli", -30, 3, -8)
        self.sl_arr, self.lbl_arr, self.mute_arr = self._make_mixer_row(mg, 3, "Aransemen Genre", -24, 6, -1)
        col3.addWidget(grp_mix)

        # Grup 5: Format & Mastering
        grp_exp = QGroupBox("5. Format && Mastering")
        ef = QFormLayout(grp_exp)
        self.combo_format = QComboBox()
        self.combo_format.addItems(["WAV (24-bit Studio Master)", "FLAC (Lossless)", "MP3 (320 kbps)", "M4A (AAC 256 kbps)"])
        self.combo_lufs = QComboBox()
        for val, label in LUFS_PRESETS:
            self.combo_lufs.addItem(label, val)
        self.chk_stems = QCheckBox("Ekspor juga stem terpisah (Vokal, Harmoni, Instrumental)")
        ef.addRow("Format Ekspor:", self.combo_format)
        ef.addRow("Target Loudness:", self.combo_lufs)
        ef.addRow(self.chk_stems)
        col3.addWidget(grp_exp)
        col3.addStretch(1)

        right_wrap = QWidget()
        right_wrap.setLayout(col3)
        right_wrap.setFixedWidth(430)

        grid.addLayout(col1)
        grid.addLayout(col2, 1)
        grid.addWidget(right_wrap)
        return page

    def _make_mixer_row(self, grid: QGridLayout, row: int, label: str, min_db: int, max_db: int, default_db: int):
        lbl = QLabel(label)
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(min_db, max_db)
        sl.setValue(default_db)
        val_lbl = QLabel(f"{default_db:+d} dB")
        val_lbl.setFixedWidth(48)
        val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        sl.valueChanged.connect(lambda v, l=val_lbl: l.setText(f"{v:+d} dB"))
        mute = QPushButton("Mute")
        mute.setObjectName("MuteBtn")
        mute.setCheckable(True)

        grid.addWidget(lbl, row, 0)
        grid.addWidget(sl, row, 1)
        grid.addWidget(val_lbl, row, 2)
        grid.addWidget(mute, row, 3)
        return sl, val_lbl, mute

    def _build_batch_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)

        info = QLabel(
            "Antrekan beberapa gaya musik sekaligus untuk satu lagu (menggunakan pilihan suara Cewek/Cowok yang aktif) — "
            "misalnya buat versi Smooth Jazz, Rainy Lo-Fi, Arena Rock, dan Koplo Live secara otomatis."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #9CA3AF;")
        lay.addWidget(info)

        self.batch_list_widget = QListWidget()
        lay.addWidget(self.batch_list_widget, 1)

        row = QHBoxLayout()
        btn_add_all_pop = QPushButton("Isi Paket Populer (Akustik + Jazz + Lo-Fi + Rock + Koplo)")
        btn_add_all_pop.clicked.connect(self._fill_popular_batch)
        btn_clear = QPushButton("Kosongkan Antrean")
        btn_clear.clicked.connect(self._clear_batch)
        btn_run_batch = QPushButton("Render Semua Antrean Batch")
        btn_run_batch.setObjectName("PrimaryBtn")
        btn_run_batch.clicked.connect(self._start_batch_render)

        row.addWidget(btn_add_all_pop)
        row.addWidget(btn_clear)
        row.addStretch(1)
        row.addWidget(btn_run_batch)
        lay.addLayout(row)
        return page

    def _build_settings_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        grp_ai = QGroupBox("Mesin AI Pemisah Vokal && Aransemen Generatif")
        form = QFormLayout(grp_ai)

        self.chk_use_demucs = QCheckBox("Gunakan AI Demucs v4 (jika terinstal) untuk pemisahan vokal kualitas studio")
        self.chk_use_demucs.setChecked(self.settings.use_demucs_if_available)

        self.combo_provider = QComboBox()
        self.combo_provider.addItem("Studio Offline Engine (100% Lokal, Cepat, Tanpa API Key)", "offline_studio")
        self.combo_provider.addItem("Replicate Cloud AI (MusicGen Melody — Butuh Token API)", "replicate")
        self.combo_provider.addItem("Server AI Lokal / Kustom (RVC Cewek/Cowok / MusicGen FastAPI)", "custom_http")
        idx = self.combo_provider.findData(self.settings.ai_provider)
        if idx >= 0:
            self.combo_provider.setCurrentIndex(idx)

        self.inp_replicate = QLineEdit(self.settings.replicate_api_token)
        self.inp_replicate.setEchoMode(QLineEdit.EchoMode.Password)
        self.inp_replicate.setPlaceholderText("r8_xxxxxxxxxxxxxxxxxxxx (opsional)")

        self.inp_custom_url = QLineEdit(self.settings.custom_ai_endpoint)
        self.inp_custom_url.setPlaceholderText("http://127.0.0.1:8000/api/cover (opsional)")

        self.inp_custom_key = QLineEdit(self.settings.custom_ai_api_key)
        self.inp_custom_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.inp_custom_key.setPlaceholderText("API Key server kustom (opsional)")

        form.addRow(self.chk_use_demucs)
        form.addRow("Mode Engine Aransemen:", self.combo_provider)
        form.addRow("Replicate API Token:", self.inp_replicate)
        form.addRow("Endpoint AI Kustom:", self.inp_custom_url)
        form.addRow("API Key Kustom:", self.inp_custom_key)
        lay.addWidget(grp_ai)

        grp_path = QGroupBox("Folder Output && FFmpeg")
        pf = QFormLayout(grp_path)

        out_row = QHBoxLayout()
        self.inp_output_dir = QLineEdit(self.settings.output_dir)
        btn_out = QPushButton("Ubah...")
        btn_out.clicked.connect(self._browse_output_dir)
        out_row.addWidget(self.inp_output_dir, 1)
        out_row.addWidget(btn_out)

        ff_row = QHBoxLayout()
        self.inp_ffmpeg = QLineEdit(self.settings.ffmpeg_path)
        self.inp_ffmpeg.setPlaceholderText("Otomatis deteksi ffmpeg.exe di sistem PATH")
        btn_ff = QPushButton("Cari FFmpeg...")
        btn_ff.clicked.connect(self._browse_ffmpeg)
        ff_row.addWidget(self.inp_ffmpeg, 1)
        ff_row.addWidget(btn_ff)

        pf.addRow("Folder Hasil Cover:", out_row)
        pf.addRow("Lokasi FFmpeg:", ff_row)
        lay.addWidget(grp_path)

        save_row = QHBoxLayout()
        btn_save = QPushButton("Simpan Pengaturan")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save_settings)
        save_row.addStretch(1)
        save_row.addWidget(btn_save)
        lay.addLayout(save_row)
        lay.addStretch(1)
        return page

    # === INTERACTION HANDLERS ===

    def _on_voice_gender_changed(self, mode: str) -> None:
        self.selected_voice_gender = mode
        label = {"female": "Suara Cewek", "male": "Suara Cowok"}.get(mode, "Suara Asli")
        self.status_lbl.setText(f"Karakter vokal diatur ke: {label}")

    def _refresh_engine_badges(self) -> None:
        ff = resolve_ffmpeg(self.settings.ffmpeg_path)
        ok_ff = is_working_ffmpeg(ff)
        self.badge_ffmpeg.setText("FFmpeg: Siap" if ok_ff else "FFmpeg: Belum Terdeteksi")
        has_demucs = find_demucs()
        self.badge_demucs.setText("Stem AI: Demucs v4" if has_demucs else "Stem AI: Spectral DSP")

    def _load_genre_styles(self, genre: str) -> None:
        while self.styles_layout.count():
            item = self.styles_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.style_cards.clear()

        presets = get_presets_by_genre(genre)
        for p in presets:
            card = StylePresetCard(p, is_active=(p.id == self.current_preset.id))
            card.selected.connect(self._on_style_selected)
            self.styles_layout.addWidget(card)
            self.style_cards.append(card)
        self.styles_layout.addStretch(1)

    def _on_style_selected(self, preset: StylePreset) -> None:
        self.current_preset = preset
        for card in self.style_cards:
            card.set_active(card.preset.id == preset.id)
        self._apply_preset_to_controls(preset)
        self.status_lbl.setText(f"Gaya dipilih: {preset.genre} — {preset.name}")

    def _apply_preset_to_controls(self, preset: StylePreset) -> None:
        self.spin_semitones.setValue(preset.default_semitones)
        self.spin_tempo.setValue(preset.tempo_ratio)
        idx = self.combo_vocal.findData(preset.vocal_profile)
        if idx >= 0:
            self.combo_vocal.setCurrentIndex(idx)
        self.slider_reverb.setValue(int(preset.reverb_room * 100))
        self.slider_harmony.setValue(int(preset.harmony_mix * 100))
        self.slider_ambience.setValue(int(preset.ambience_level * 100))
        self.sl_voc.setValue(int(round(preset.vocal_gain_db)))
        self.sl_orig.setValue(int(round(preset.orig_inst_gain_db)))
        self.sl_arr.setValue(int(round(preset.new_arr_gain_db)))
        best_i = min(range(len(LUFS_PRESETS)), key=lambda i: abs(LUFS_PRESETS[i][0] - preset.target_lufs))
        self.combo_lufs.setCurrentIndex(best_i)

    def _browse_source_audio(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Pilih File Lagu untuk Di-Cover",
            str(Path.home() / "Music"),
            "File Audio (*.mp3 *.wav *.flac *.m4a *.ogg *.aac);;Semua File (*.*)",
        )
        if path:
            self._load_source_audio(path)

    def _load_source_audio(self, path: str) -> None:
        self.current_source_path = path
        self.drop_zone.set_loaded_file(path)
        self.status_lbl.setText("Menganalisis tempo (BPM) dan kunci nada lagu...")
        self.progress_bar.setRange(0, 0)

        self.analyze_worker = AnalyzeWorker(path, resolve_ffmpeg(self.settings.ffmpeg_path), self.settings.sample_rate)
        self.analyze_worker.finished_ok.connect(self._on_analysis_done)
        self.analyze_worker.failed.connect(self._on_analysis_failed)
        self.analyze_worker.start()

    def _on_analysis_done(self, analysis: AudioAnalysis) -> None:
        self.current_analysis = analysis
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.badge_bpm.setText(f"BPM: {analysis.bpm:.1f}")
        self.badge_key.setText(f"Kunci: {analysis.key_label}")
        self.wf_orig.set_peaks(analysis.waveform_peaks, "#60A5FA")
        self.btn_play_orig.setEnabled(True)
        self.status_lbl.setText(
            f"Lagu siap ({analysis.duration_sec:.1f} dtk • {analysis.bpm:.1f} BPM • {analysis.key_label}). "
            "Pilih Suara Cewek/Cowok & Gaya lalu klik Preview atau Render."
        )

    def _on_analysis_failed(self, err: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        QMessageBox.critical(self, "Gagal Membaca Audio", err)
        self.status_lbl.setText("Gagal menganalisis file audio.")

    def _build_job_params(self, preset: StylePreset, preview_only: bool) -> CoverJobParams:
        fmt_map = {0: "wav", 1: "flac", 2: "mp3", 3: "m4a"}
        fmt = fmt_map.get(self.combo_format.currentIndex(), "wav")
        return CoverJobParams(
            source_path=self.current_source_path or "",
            preset=preset,
            output_dir=self.settings.output_dir,
            output_format=fmt,
            semitones=float(self.spin_semitones.value()),
            tempo_ratio=float(self.spin_tempo.value()),
            voice_gender=self.selected_voice_gender,
            gender_intensity=self.slider_formant.value() / 100.0,
            vocal_profile=str(self.combo_vocal.currentData()),
            vocal_gain_db=float(self.sl_voc.value()),
            harmony_gain_db=float(self.sl_harm.value()),
            orig_inst_gain_db=float(self.sl_orig.value()),
            new_arr_gain_db=float(self.sl_arr.value()),
            ambience_level=self.slider_ambience.value() / 100.0,
            reverb_room=self.slider_reverb.value() / 100.0,
            harmony_mix=self.slider_harmony.value() / 100.0,
            target_lufs=float(self.combo_lufs.currentData()),
            preview_only=preview_only,
            export_stems=self.chk_stems.isChecked(),
            mute_vocal=self.mute_voc.isChecked(),
            mute_harmony=self.mute_harm.isChecked(),
            mute_orig_inst=self.mute_orig.isChecked(),
            mute_new_arr=self.mute_arr.isChecked(),
        )

    def _start_render(self, preview_only: bool) -> None:
        if not self.current_source_path:
            QMessageBox.warning(self, "Belum Ada Lagu", "Pilih atau seret file lagu terlebih dahulu.")
            return
        job = self._build_job_params(self.current_preset, preview_only=preview_only)
        self._launch_jobs([job])

    def _add_current_to_batch(self) -> None:
        if any(p.id == self.current_preset.id for p in self.batch_queue):
            return
        self.batch_queue.append(self.current_preset)
        self.batch_list_widget.addItem(f"{self.current_preset.genre} — {self.current_preset.name}")
        self.status_lbl.setText(f"Ditambahkan ke Antrean Batch ({len(self.batch_queue)} gaya).")

    def _fill_popular_batch(self) -> None:
        wanted = ["acoustic_coffeehouse", "jazz_smooth_lounge", "lofi_rainy_vinyl", "rock_arena_classic", "dangdut_koplo_modern"]
        self._clear_batch()
        for pid in wanted:
            p = next((x for x in STYLE_PRESETS if x.id == pid), None)
            if p:
                self.batch_queue.append(p)
                self.batch_list_widget.addItem(f"{p.genre} — {p.name}")

    def _clear_batch(self) -> None:
        self.batch_queue.clear()
        self.batch_list_widget.clear()

    def _start_batch_render(self) -> None:
        if not self.current_source_path:
            QMessageBox.warning(self, "Belum Ada Lagu", "Pilih file lagu terlebih dahulu sebelum menjalankan Batch.")
            return
        if not self.batch_queue:
            QMessageBox.warning(self, "Antrean Kosong", "Tambahkan minimal satu gaya ke Antrean Batch.")
            return
        jobs = [self._build_job_params(p, preview_only=False) for p in self.batch_queue]
        self._launch_jobs(jobs)

    def _launch_jobs(self, jobs: list[CoverJobParams]) -> None:
        self.player.stop()
        self.btn_render.setEnabled(False)
        self.btn_preview.setEnabled(False)
        self.btn_cancel.setVisible(True)
        self.progress_bar.setValue(0)

        self.render_worker = RenderWorker(jobs, self.settings)
        self.render_worker.progress.connect(self._on_render_progress)
        self.render_worker.finished_ok.connect(self._on_render_finished)
        self.render_worker.failed.connect(self._on_render_failed)
        self.render_worker.start()

    def _cancel_render(self) -> None:
        if self.render_worker:
            self.render_worker.cancel()
            self.status_lbl.setText("Membatalkan proses...")

    def _on_render_progress(self, pct: int, msg: str) -> None:
        self.progress_bar.setValue(pct)
        self.status_lbl.setText(msg)

    def _on_render_finished(self, results: list[CoverRenderResult]) -> None:
        self.btn_render.setEnabled(True)
        self.btn_preview.setEnabled(True)
        self.btn_cancel.setVisible(False)
        self.progress_bar.setValue(100)

        last = results[-1]
        self.last_cover_path = last.output_path
        self.wf_cover.set_peaks(last.output_waveform_peaks, "#E2B76E")
        self.btn_play_cover.setEnabled(True)
        self.status_lbl.setText(f"Selesai! ({last.engine_summary}) — tersimpan di {Path(last.output_path).name}")

        if len(results) > 1:
            QMessageBox.information(
                self,
                "Batch Render Selesai",
                f"Berhasil membuat {len(results)} versi cover lagu di folder:\n{self.settings.output_dir}",
            )

    def _on_render_failed(self, err: str) -> None:
        self.btn_render.setEnabled(True)
        self.btn_preview.setEnabled(True)
        self.btn_cancel.setVisible(False)
        self.progress_bar.setValue(0)
        self.status_lbl.setText(err)
        QMessageBox.warning(self, "Informasi Proses", err)

    def _toggle_play(self, target: str) -> None:
        path = self.current_source_path if target == "orig" else self.last_cover_path
        if not path or not Path(path).is_file():
            return
        self.active_play_target = target
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()
        self.status_lbl.setText(f"Memutar {'Lagu Asli' if target == 'orig' else 'Hasil Cover'}: {Path(path).name}")

    def _on_player_position(self, pos_ms: int) -> None:
        dur = self.player.duration()
        if dur > 0:
            ratio = pos_ms / float(dur)
            if self.active_play_target == "orig":
                self.wf_orig.set_progress(ratio)
                self.wf_cover.set_progress(0.0)
            else:
                self.wf_cover.set_progress(ratio)
                self.wf_orig.set_progress(0.0)

    def _open_output_folder(self) -> None:
        out = Path(self.settings.output_dir)
        out.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(out))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(out)])

    def _browse_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Pilih Folder Output Cover", self.inp_output_dir.text())
        if folder:
            self.inp_output_dir.setText(folder)

    def _browse_ffmpeg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Pilih ffmpeg.exe", "C:/", "FFmpeg (ffmpeg.exe);;Semua (*.*)")
        if path:
            self.inp_ffmpeg.setText(path)

    def _save_settings(self) -> None:
        self.settings.use_demucs_if_available = self.chk_use_demucs.isChecked()
        self.settings.ai_provider = str(self.combo_provider.currentData())
        self.settings.replicate_api_token = self.inp_replicate.text().strip()
        self.settings.custom_ai_endpoint = self.inp_custom_url.text().strip()
        self.settings.custom_ai_api_key = self.inp_custom_key.text().strip()
        self.settings.output_dir = self.inp_output_dir.text().strip() or self.settings.output_dir
        self.settings.ffmpeg_path = self.inp_ffmpeg.text().strip()
        self.config_mgr.save(self.settings)
        self._refresh_engine_badges()
        QMessageBox.information(self, "Pengaturan Disimpan", "Pengaturan AI, FFmpeg, dan folder output berhasil disimpan.")
