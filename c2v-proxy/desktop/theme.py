"""Modern Light Theme for C2V Proxy desktop app."""

APP_NAME = "BETA TOOL"
APP_TAGLINE = "VPN → Local Proxy Pool"

# Re-export version for UI
try:
    from desktop.app_version import APP_VERSION
except Exception:  # pragma: no cover
    APP_VERSION = "0.0.0"

# Light theme: Nền #f8fafc · panel #ffffff · viền #cbd5e1 / #94a3b8 · accent #2563eb · text đậm #0f172a / #1e293b
STYLE = """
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
QWidget#mainPane {
    background-color: #f8fafc;
}
QFrame#sidebar {
    background-color: #ffffff;
    border-right: 1.5px solid #cbd5e1;
}
QLabel#brand {
    font-size: 21px;
    font-weight: 800;
    color: #2563eb;
    letter-spacing: -0.3px;
}
QLabel#brandSub {
    font-size: 13px;
    color: #1e293b;
    font-weight: 700;
}
QPushButton#navBtn {
    background: transparent;
    color: #0f172a;
    border: none;
    border-radius: 8px;
    text-align: left;
    padding: 10px 14px;
    font-size: 13.5px;
    font-weight: 700;
}
QPushButton#navBtn:hover {
    background: #e2e8f0;
    color: #0f172a;
}
QPushButton#navBtnPrimary {
    background: #2563eb;
    color: #ffffff;
    border: 1.5px solid #1d4ed8;
    border-radius: 8px;
    text-align: left;
    padding: 10px 14px;
    font-size: 13.5px;
    font-weight: 800;
    box-shadow: 0 2px 4px 0 rgba(37, 99, 235, 0.25);
}
QPushButton#navBtnPrimary:hover {
    background: #1d4ed8;
}
QFrame#statCard {
    background: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 10px;
}
QLabel#statValue {
    font-size: 24px;
    font-weight: 800;
    color: #0f172a;
}
QLabel#statValueOn { color: #15803d; font-size: 24px; font-weight: 800; }
QLabel#statValueOff { color: #475569; font-size: 24px; font-weight: 800; }
QLabel#statValueErr { color: #b91c1c; font-size: 24px; font-weight: 800; }
QLabel#statLabel {
    font-size: 12px;
    color: #1e293b;
    font-weight: 800;
    letter-spacing: 0.4px;
}
QLabel#pageTitle {
    font-size: 23px;
    font-weight: 800;
    color: #0f172a;
    letter-spacing: -0.3px;
}
QLabel#pageSub {
    font-size: 13.5px;
    color: #1e293b;
    font-weight: 600;
}
QTableWidget {
    background: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1.5px solid #cbd5e1;
    border-radius: 10px;
    gridline-color: #e2e8f0;
    selection-background-color: #dbeafe;
    selection-color: #1d4ed8;
    font-size: 13.5px;
    color: #0f172a;
    outline: none;
}
QHeaderView::section {
    background: #f1f5f9;
    color: #0f172a;
    border: none;
    border-bottom: 2px solid #94a3b8;
    padding: 10px 8px;
    font-weight: 800;
    font-size: 13px;
}
QHeaderView::section:hover {
    background: #e2e8f0;
    color: #0f172a;
}
QPushButton {
    background: #ffffff;
    color: #0f172a;
    border: 1.5px solid #94a3b8;
    border-radius: 7px;
    padding: 7px 14px;
    min-height: 26px;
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
QPushButton#btnGhost {
    background: #ffffff;
    color: #0f172a;
    border: 1.5px solid #94a3b8;
    border-radius: 6px;
    padding: 4px 10px;
    min-height: 24px;
    max-height: 28px;
    font-size: 12.5px;
    font-weight: 700;
}
QPushButton#btnGhost:hover {
    color: #0f172a;
    background: #f1f5f9;
    border-color: #64748b;
}
QPushButton#btnMini {
    min-height: 28px;
    max-height: 28px;
    padding: 0 14px;
    font-size: 12.5px;
    font-weight: 800;
    border-radius: 6px;
    border: 1.5px solid #94a3b8;
    background: #ffffff;
    color: #0f172a;
    text-align: center;
}
QPushButton#btnMini:hover { background: #f1f5f9; border-color: #64748b; }
QPushButton#btnMini:disabled {
    background: #f8fafc;
    color: #94a3b8;
    border-color: #cbd5e1;
}
QPushButton#btnMiniStart {
    background: #16a34a;
    color: #ffffff;
    border: 1.5px solid #15803d;
    font-weight: 800;
}
QPushButton#btnMiniStart:hover { background: #15803d; }
QPushButton#btnMiniStart:disabled {
    background: #86efac;
    color: #ffffff;
    border-color: #86efac;
}
QPushButton#btnMiniStop {
    background: #dc2626;
    color: #ffffff;
    border: 1.5px solid #b91c1c;
    font-weight: 800;
}
QPushButton#btnMiniStop:hover { background: #b91c1c; }
QPushButton#btnMiniStop:disabled {
    background: #fca5a5;
    color: #ffffff;
    border-color: #fca5a5;
}
QPushButton#btnMiniIp {
    background: #2563eb;
    color: #ffffff;
    border: 1.5px solid #1d4ed8;
    font-weight: 800;
}
QPushButton#btnMiniIp:hover { background: #1d4ed8; }
QPushButton#btnMiniIp:disabled {
    background: #93c5fd;
    color: #ffffff;
    border-color: #93c5fd;
}
QPushButton#btnMiniMuted {
    background: #f1f5f9;
    color: #0f172a;
    border: 1.5px solid #cbd5e1;
    font-weight: 700;
}
QPushButton#btnMiniMuted:hover { background: #e2e8f0; color: #0f172a; }
QPushButton#btnMiniLocked {
    background: #f8fafc;
    color: #64748b;
    border: 1.5px solid #cbd5e1;
    border-left: 4px solid #94a3b8;
    border-radius: 6px;
    min-height: 28px;
    max-height: 28px;
    padding: 0 10px;
    font-size: 12.5px;
    font-weight: 800;
}
QPushButton#btnMiniLocked:disabled {
    background: #f8fafc;
    color: #94a3b8;
    border: 1.5px solid #e2e8f0;
    border-left: 4px solid #cbd5e1;
}
QFrame#actionSep {
    background: #cbd5e1;
    max-width: 1px;
    min-width: 1px;
    margin: 6px 4px;
}
QListWidget {
    background: #ffffff;
    border: 1.5px solid #94a3b8;
    border-radius: 8px;
    outline: none;
    padding: 4px;
    font-size: 13.5px;
    color: #0f172a;
    font-weight: 600;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 6px;
    margin: 1px 0;
    color: #0f172a;
    font-weight: 600;
    background: transparent;
}
QListWidget::item:selected {
    background: #eff6ff;
    color: #1d4ed8;
    border: 1.5px solid #93c5fd;
    font-weight: 700;
}
QListWidget::item:hover:!selected {
    background: #f1f5f9;
    color: #0f172a;
}
QListWidget::indicator {
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1.5px solid #94a3b8;
    background: #ffffff;
}
QListWidget::indicator:checked {
    background: #2563eb;
    border-color: #1d4ed8;
}
QStatusBar {
    background: #ffffff;
    color: #1e293b;
    border-top: 1.5px solid #cbd5e1;
    font-size: 12.5px;
    font-weight: 600;
}
QProgressBar {
    background: #e2e8f0;
    border: none;
    border-radius: 6px;
    height: 18px;
    min-height: 18px;
    text-align: center;
    color: #0f172a;
    font-weight: 800;
    font-size: 12px;
}
QProgressBar::chunk {
    background: #2563eb;
    border-radius: 5px;
}
QLineEdit, QSpinBox, QComboBox {
    background: #ffffff;
    border: 1.5px solid #94a3b8;
    border-radius: 8px;
    padding: 8px 12px;
    color: #0f172a;
    font-size: 13.5px;
    font-weight: 600;
    selection-background-color: #dbeafe;
    selection-color: #1e40af;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border: 2px solid #2563eb;
    background: #ffffff;
}
QSpinBox {
    padding-right: 28px;
}
QSpinBox::up-button, QSpinBox::down-button {
    subcontrol-origin: border;
    width: 26px;
    background: #f1f5f9;
    border: none;
}
QSpinBox::up-button {
    subcontrol-position: top right;
    border-top-right-radius: 7px;
    margin: 1px 1px 0 0;
}
QSpinBox::down-button {
    subcontrol-position: bottom right;
    border-bottom-right-radius: 7px;
    margin: 0 1px 1px 0;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background: #e2e8f0;
}
QSpinBox::up-button:pressed, QSpinBox::down-button:pressed {
    background: #cbd5e1;
}
QSpinBox::up-button:disabled, QSpinBox::down-button:disabled {
    background: #f8fafc;
}
QSpinBox::up-arrow {
    width: 0;
    height: 0;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-bottom: 6px solid #1e293b;
}
QSpinBox::down-arrow {
    width: 0;
    height: 0;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #1e293b;
}
QSpinBox::up-arrow:disabled, QSpinBox::down-arrow:disabled {
    border-bottom-color: #cbd5e1;
    border-top-color: #cbd5e1;
}
QCheckBox { spacing: 8px; color: #0f172a; font-weight: 600; }
QCheckBox::indicator {
    width: 16px; height: 16px;
    border-radius: 4px;
    border: 1.5px solid #94a3b8;
    background: #ffffff;
}
QCheckBox::indicator:checked {
    background: #2563eb;
    border-color: #1d4ed8;
}
QDialogButtonBox QPushButton {
    min-width: 88px;
    padding: 8px 14px;
    font-weight: 700;
}
QPushButton#btnIntervalStep {
    background: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    font-size: 20px;
    font-weight: 800;
    min-height: 36px;
    max-height: 36px;
    padding: 0;
}
QPushButton#btnIntervalStep:hover {
    background: #1d4ed8;
}
QPushButton#btnIntervalStep:pressed {
    background: #1e40af;
}
QPushButton#btnIntervalStep:disabled {
    background: #f1f5f9;
    color: #94a3b8;
}
QScrollBar:vertical {
    background: #f8fafc;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QPushButton#btnCreate {
    background: #2563eb;
    color: #ffffff;
    border: 1.5px solid #1d4ed8;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 800;
    font-size: 13.5px;
    min-height: 30px;
    box-shadow: 0 2px 4px 0 rgba(37, 99, 235, 0.25);
}
QPushButton#btnCreate:hover { background: #1d4ed8; }
QPushButton#btnCreate:disabled {
    background: #93c5fd;
    color: #ffffff;
    border: 1.5px solid #93c5fd;
}
QFrame#sideStat {
    background: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 8px;
}
QFrame#providerBox {
    background: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 12px;
}
QLabel#providerTitle {
    font-size: 13px;
    font-weight: 800;
    color: #0f172a;
    letter-spacing: 0.4px;
}
QLabel#providerNote {
    color: #1d4ed8;
    font-size: 12.5px;
    font-weight: 700;
    padding: 2px 0 4px 0;
}
QPushButton#providerChip {
    background: #ffffff;
    color: #0f172a;
    border: 1.5px solid #94a3b8;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 700;
    font-size: 13px;
    min-height: 34px;
    max-height: 36px;
}
QPushButton#providerChip:hover {
    background: #f1f5f9;
    color: #0f172a;
    border-color: #64748b;
}
QPushButton#providerChip:checked {
    background: #eff6ff;
    color: #1d4ed8;
    border: 2px solid #2563eb;
    font-weight: 800;
}
QLabel#credHintOk { color: #15803d; font-size: 13px; font-weight: 700; }
QLabel#credHintWarn { color: #b45309; font-size: 13px; font-weight: 700; }
QRadioButton { color: #0f172a; spacing: 8px; font-weight: 600; }
QRadioButton::indicator {
    width: 18px; height: 18px;
    border-radius: 9px;
    border: 2px solid #94a3b8;
    background: #ffffff;
}
QRadioButton::indicator:hover {
    border-color: #2563eb;
}
QRadioButton::indicator:checked {
    background: #2563eb;
    border: 2px solid #2563eb;
}
QRadioButton:disabled { color: #94a3b8; }
"""
