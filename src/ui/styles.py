"""Stylesheet Obsidian & Champagne Gold Luxury Studio untuk Windows 11 (PySide6)."""

DARK_STUDIO_QSS = """
QMainWindow, QWidget {
    background-color: #090B10;
    color: #EAECEF;
    font-family: "Segoe UI Variable", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QFrame#Card, QGroupBox {
    background-color: #111520;
    border: 1px solid #22293B;
    border-radius: 12px;
}

QGroupBox {
    margin-top: 14px;
    padding-top: 16px;
    font-weight: 600;
    color: #9CA3AF;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 8px;
    color: #E2B76E;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.8px;
    text-transform: uppercase;
}

QLabel#AppTitle {
    font-size: 20px;
    font-weight: 700;
    color: #F8FAFC;
    letter-spacing: 0.4px;
}

QLabel#AppSubtitle {
    font-size: 12px;
    color: #8E98AB;
}

QLabel#MetricBadge {
    background-color: #151A27;
    border: 1px solid #2A3247;
    border-radius: 8px;
    padding: 5px 12px;
    color: #E2B76E;
    font-weight: 600;
    font-size: 12px;
}

QPushButton {
    background-color: #161C2B;
    color: #E5E7EB;
    border: 1px solid #2A3247;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #1E263A;
    border-color: #E2B76E;
    color: #FFFFFF;
}

QPushButton:pressed {
    background-color: #0E121C;
}

QPushButton:disabled {
    background-color: #121620;
    color: #4B5563;
    border-color: #1C2230;
}

QPushButton#PrimaryBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #C89646, stop:0.5 #E2B76E, stop:1 #B78336);
    border: 1px solid #F0CFA0;
    color: #0B0E14;
    font-size: 13px;
    font-weight: 700;
    padding: 10px 20px;
}

QPushButton#PrimaryBtn:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #D8A756, stop:1 #F1CC88);
}

QPushButton#PreviewBtn {
    background-color: #172033;
    border: 1px solid #60A5FA;
    color: #E0F2FE;
    font-weight: 700;
    padding: 10px 16px;
}

QPushButton#PreviewBtn:hover {
    background-color: #1E2C47;
    border-color: #93C5FD;
}

QPushButton#DangerBtn {
    background-color: #3F151A;
    border: 1px solid #EF4444;
    color: #FECACA;
}

QPushButton#GenderBtn {
    background-color: #141926;
    color: #9CA3AF;
    border: 1px solid #262E42;
    border-radius: 8px;
    padding: 7px 10px;
    font-weight: 600;
}

QPushButton#GenderBtn:checked {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2B2316, stop:1 #3A2E1B);
    color: #F6D89B;
    border: 1px solid #E2B76E;
    font-weight: 700;
}

QPushButton#MuteBtn {
    background-color: #161C2B;
    color: #8E98AB;
    padding: 4px 8px;
    font-size: 11px;
    min-width: 44px;
    border-radius: 6px;
}

QPushButton#MuteBtn:checked {
    background-color: #991B1B;
    color: #FFFFFF;
    border-color: #F87171;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #181F30;
    color: #F8FAFC;
    border: 1px solid #2B344A;
    border-radius: 7px;
    padding: 6px 10px;
    selection-background-color: #C89646;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #E2B76E;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QListWidget {
    background-color: #0D1018;
    border: 1px solid #202637;
    border-radius: 10px;
    padding: 6px;
    outline: none;
}

QListWidget::item {
    padding: 9px 12px;
    border-radius: 7px;
    margin: 2px 0;
    color: #B4BDD0;
}

QListWidget::item:selected {
    background-color: #1C1B22;
    color: #F3D192;
    font-weight: 700;
    border-left: 3px solid #E2B76E;
}

QListWidget::item:hover:!selected {
    background-color: #141926;
    color: #FFFFFF;
}

QSlider::groove:horizontal {
    height: 5px;
    background: #1E2536;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #C89646, stop:1 #F3D192);
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #FFFBEB;
    border: 2px solid #E2B76E;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}

QProgressBar {
    background-color: #141926;
    border: 1px solid #262E42;
    border-radius: 8px;
    text-align: center;
    color: #F8FAFC;
    font-weight: 600;
    height: 22px;
}

QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #B78336, stop:1 #F3D192);
    border-radius: 7px;
}

QTabWidget::pane {
    border: 1px solid #202637;
    border-radius: 10px;
    background-color: #0D1018;
}

QTabBar::tab {
    background-color: #111520;
    color: #8E98AB;
    padding: 9px 18px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    margin-right: 4px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #181D2B;
    color: #F3D192;
    border-bottom: 2px solid #E2B76E;
}

QCheckBox {
    spacing: 8px;
    color: #CBD5E1;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #4B5563;
    background-color: #181F30;
}

QCheckBox::indicator:checked {
    background-color: #C89646;
    border-color: #F3D192;
}

QScrollArea {
    border: none;
    background: transparent;
}
"""
