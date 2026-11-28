"""Light Theme and styles for BETA TOOL - Auto YouTube to TikTok Reup."""

APP_NAME = "BETA TOOL"
APP_TAGLINE = "Tự Động Reup YouTube → TikTok"
APP_VERSION = "v1.0.0"

LIGHT_STYLE = """
* {
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Be Vietnam Pro", sans-serif;
}
QMainWindow, QDialog {
    background-color: #f8fafc;
    color: #0f172a;
}
QWidget {
    background-color: transparent;
    color: #0f172a;
    font-size: 13.5px;
}
QLabel {
    color: #0f172a;
    font-size: 13.5px;
    font-weight: 600;
}
QLabel#headerBrand {
    font-size: 20px;
    font-weight: 900;
    color: #2563eb;
    letter-spacing: -0.3px;
}
QLabel#headerSub {
    font-size: 13px;
    font-weight: 700;
    color: #1e293b;
}
QLabel#sectionTitle {
    font-size: 15px;
    font-weight: 800;
    color: #0f172a;
    padding-bottom: 4px;
}
QFrame#card {
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 10px;
    padding: 12px;
}
QFrame#statCard {
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 10px;
    padding: 10px 14px;
}
QLabel#statNumber {
    font-size: 26px;
    font-weight: 900;
    color: #0f172a;
}
QLabel#statLabel {
    font-size: 12px;
    font-weight: 800;
    color: #475569;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}
QTabWidget::pane {
    border: 1.5px solid #cbd5e1;
    border-radius: 8px;
    background: #ffffff;
    top: -1px;
}
QTabBar::tab {
    background: #f1f5f9;
    color: #1e293b;
    font-weight: 700;
    font-size: 13px;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    border: 1.5px solid #cbd5e1;
    border-bottom: none;
}
QTabBar::tab:selected {
    background: #ffffff;
    color: #2563eb;
    font-weight: 800;
    border-bottom: 2px solid #ffffff;
}
QTabBar::tab:hover:!selected {
    background: #e2e8f0;
}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {
    background: #ffffff;
    border: 1.5px solid #94a3b8;
    border-radius: 7px;
    padding: 8px 12px;
    color: #0f172a;
    font-size: 13.5px;
    font-weight: 600;
    selection-background-color: #dbeafe;
    selection-color: #1d4ed8;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {
    border: 2px solid #2563eb;
    background: #ffffff;
}
QPushButton {
    background: #ffffff;
    color: #0f172a;
    border: 1.5px solid #94a3b8;
    border-radius: 7px;
    padding: 8px 16px;
    min-height: 28px;
    font-size: 13.5px;
    font-weight: 700;
}
QPushButton:hover {
    background: #f1f5f9;
    border-color: #64748b;
}
QPushButton:pressed {
    background: #e2e8f0;
}
QPushButton#btnPrimary {
    background: #2563eb;
    color: #ffffff;
    border: 1.5px solid #1d4ed8;
    font-weight: 800;
}
QPushButton#btnPrimary:hover {
    background: #1d4ed8;
}
QPushButton#btnStart {
    background: #16a34a;
    color: #ffffff;
    border: 1.5px solid #15803d;
    font-weight: 800;
    font-size: 14px;
    padding: 9px 20px;
}
QPushButton#btnStart:hover {
    background: #15803d;
}
QPushButton#btnStop {
    background: #dc2626;
    color: #ffffff;
    border: 1.5px solid #b91c1c;
    font-weight: 800;
    font-size: 14px;
    padding: 9px 20px;
}
QPushButton#btnStop:hover {
    background: #b91c1c;
}
QPushButton#btnTikTok {
    background: #0f172a;
    color: #ffffff;
    border: 1.5px solid #000000;
    font-weight: 800;
    font-size: 13.5px;
}
QPushButton#btnTikTok:hover {
    background: #1e293b;
}
QTableWidget {
    background: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1.5px solid #cbd5e1;
    border-radius: 8px;
    gridline-color: #e2e8f0;
    selection-background-color: #dbeafe;
    selection-color: #1d4ed8;
    font-size: 13px;
    color: #0f172a;
}
QHeaderView::section {
    background: #f1f5f9;
    color: #0f172a;
    border: none;
    border-bottom: 2px solid #94a3b8;
    padding: 8px;
    font-weight: 800;
    font-size: 12.5px;
}
QRadioButton, QCheckBox {
    color: #0f172a;
    font-weight: 600;
    spacing: 8px;
}
QRadioButton::indicator, QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1.5px solid #94a3b8;
    background: #ffffff;
}
QRadioButton::indicator:checked, QCheckBox::indicator:checked {
    background: #2563eb;
    border-color: #1d4ed8;
}
QRadioButton::indicator {
    border-radius: 9px;
}
QStatusBar {
    background: #ffffff;
    color: #1e293b;
    border-top: 1.5px solid #cbd5e1;
    font-weight: 600;
}
"""

