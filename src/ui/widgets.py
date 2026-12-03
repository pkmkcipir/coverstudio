"""Widget kustom studio: Dual Waveform Visualizer, Drag-and-Drop Audio Zone, dan Kartu Gaya."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..genres import StylePreset

AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".wma"}


class WaveformVisualizer(QWidget):
    """Visualisasi waveform stereo modern untuk membandingkan audio asli & hasil cover."""

    def __init__(self, accent_hex: str = "#38BDF8", title: str = "Waveform Audio", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.peaks: list[float] = []
        self.accent_color = QColor(accent_hex)
        self.title = title
        self.play_progress: float = 0.0  # 0.0 .. 1.0
        self.setMinimumHeight(74)

    def set_peaks(self, peaks: list[float], accent_hex: str | None = None) -> None:
        self.peaks = peaks or []
        if accent_hex:
            self.accent_color = QColor(accent_hex)
        self.update()

    def set_progress(self, progress: float) -> None:
        self.play_progress = max(0.0, min(1.0, progress))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        # Background
        painter.fillRect(0, 0, w, h, QColor("#0B1221"))
        painter.setPen(QPen(QColor("#1E293B"), 1))
        painter.drawRoundedRect(0, 0, w - 1, h - 1, 8, 8)

        # Center line
        cy = h / 2.0
        painter.setPen(QPen(QColor("#1E293B"), 1, Qt.PenStyle.DashLine))
        painter.drawLine(8, int(cy), w - 8, int(cy))

        if not self.peaks:
            painter.setPen(QColor("#475569"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{self.title} — belum ada audio")
            return

        n = len(self.peaks)
        pad_x = 10
        usable_w = max(1, w - 2 * pad_x)
        bar_step = usable_w / float(n)
        bar_w = max(1.5, bar_step * 0.68)
        max_bar_h = (h - 22) * 0.92

        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.0, self.accent_color)
        grad.setColorAt(1.0, QColor("#A855F7"))

        play_x = pad_x + usable_w * self.play_progress
        for i, p in enumerate(self.peaks):
            x = pad_x + i * bar_step
            bh = max(3.0, p * max_bar_h)
            y = cy - bh / 2.0
            if self.play_progress > 0 and x <= play_x:
                painter.fillRect(int(x), int(y), max(1, int(bar_w)), int(bh), QColor("#F8FAFC"))
            else:
                painter.fillRect(int(x), int(y), max(1, int(bar_w)), int(bh), grad)

        # Label pojok kiri atas
        painter.setPen(QColor("#94A3B8"))
        painter.drawText(12, 16, self.title)

        # Playhead indicator
        if self.play_progress > 0.0:
            painter.setPen(QPen(QColor("#FACC15"), 2))
            painter.drawLine(int(play_x), 4, int(play_x), h - 4)


class AudioDropZone(QFrame):
    """Area Drag & Drop file lagu untuk Windows 11."""

    file_dropped = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setObjectName("Card")
        self.setStyleSheet(
            "AudioDropZone { background-color: #111A2E; border: 2px dashed #334155; border-radius: 10px; }"
            "AudioDropZone:hover { border-color: #38BDF8; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)

        text_box = QVBoxLayout()
        self.title_lbl = QLabel("Tarik & Lepas File Lagu di Sini (MP3, WAV, FLAC, M4A, OGG)")
        self.title_lbl.setStyleSheet("font-weight: 700; color: #F1F5F9; font-size: 13px; border: none;")
        self.sub_lbl = QLabel("Atau klik tombol Pilih Lagu — sistem akan mendeteksi BPM & Kunci Nada secara otomatis.")
        self.sub_lbl.setStyleSheet("color: #94A3B8; font-size: 12px; border: none;")
        text_box.addWidget(self.title_lbl)
        text_box.addWidget(self.sub_lbl)

        self.browse_btn = QPushButton("Pilih File Lagu...")
        self.browse_btn.setObjectName("PrimaryBtn")
        self.browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        layout.addLayout(text_box, 1)
        layout.addWidget(self.browse_btn)

    def set_loaded_file(self, path: str) -> None:
        p = Path(path)
        self.title_lbl.setText(f"Lagu Aktif: {p.name}")
        self.sub_lbl.setText(str(p.parent))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if Path(url.toLocalFile()).suffix.lower() in AUDIO_EXTS:
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if Path(local).suffix.lower() in AUDIO_EXTS:
                self.file_dropped.emit(local)
                return


class StylePresetCard(QFrame):
    """Kartu visual untuk memilih gaya cover di dalam genre terpilih."""

    selected = Signal(object)  # StylePreset

    def __init__(self, preset: StylePreset, is_active: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.preset = preset
        self._active = is_active
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_style()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        top = QHBoxLayout()
        name_lbl = QLabel(preset.name)
        name_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #F8FAFC; border: none;")
        tempo_lbl = QLabel(f"{int(preset.tempo_ratio * 100)}% BPM")
        tempo_lbl.setStyleSheet(
            f"background-color: #1E293B; color: {preset.accent_color}; padding: 2px 8px; "
            "border-radius: 5px; font-size: 11px; font-weight: 700; border: none;"
        )
        top.addWidget(name_lbl, 1)
        top.addWidget(tempo_lbl)

        desc_lbl = QLabel(preset.tagline)
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet("color: #94A3B8; font-size: 12px; border: none;")

        tags_lbl = QLabel("  •  ".join(preset.tags))
        tags_lbl.setStyleSheet(f"color: {preset.accent_color}; font-size: 11px; font-weight: 600; border: none;")

        layout.addLayout(top)
        layout.addWidget(desc_lbl)
        layout.addWidget(tags_lbl)

    def _apply_style(self) -> None:
        border = self.preset.accent_color if self._active else "#1E293B"
        bg = "#1A2742" if self._active else "#111A2E"
        self.setStyleSheet(
            f"StylePresetCard {{ background-color: {bg}; border: 2px solid {border}; border-radius: 10px; }}"
        )

    def set_active(self, active: bool) -> None:
        self._active = active
        self._apply_style()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.selected.emit(self.preset)
        super().mousePressEvent(event)
