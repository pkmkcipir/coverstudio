"""Entry point CoverStudio Pro AI untuk Windows 11."""

from __future__ import annotations

import os
import sys

# Pastikan HiDPI tajam di Windows 11
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from src.ui.main_window import MainWindow
from src.ui.styles import DARK_STUDIO_QSS


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("CoverStudio Pro AI")
    app.setOrganizationName("CoverStudio")
    app.setStyleSheet(DARK_STUDIO_QSS)

    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
