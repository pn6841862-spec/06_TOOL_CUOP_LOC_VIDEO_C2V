"""High-contrast, crystal-clear Light Theme for C2V TOOL suite."""

STYLE_SHEET = """
* {
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Be Vietnam Pro", sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog {
    background-color: #f8fafc;
    color: #0f172a;
}
QWidget {
    color: #0f172a;
}
QLabel {
    color: #0f172a;
    font-size: 13px;
    font-weight: 600;
}
QTabWidget::pane {
    border: 1px solid #cbd5e1;
    background-color: #ffffff;
    border-radius: 8px;
    top: -1px;
}
QTabBar::tab {
    background-color: #e2e8f0;
    color: #1e293b;
    padding: 9px 20px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #cbd5e1;
    border-bottom: none;
    font-weight: 700;
    font-size: 13px;
}
QTabBar::tab:hover {
    background-color: #cbd5e1;
    color: #000000;
}
QTabBar::tab:selected {
    background-color: #ffffff;
    color: #1d4ed8;
    border-top: 3px solid #2563eb;
    border-left: 1px solid #cbd5e1;
    border-right: 1px solid #cbd5e1;
    border-bottom: 1px solid #ffffff;
    font-weight: 800;
}
QGroupBox {
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    margin-top: 14px;
    padding: 16px 12px 12px 12px;
    font-weight: 700;
    font-size: 13px;
    color: #0f172a;
    background-color: #ffffff;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 8px;
    background-color: #ffffff;
    color: #1d4ed8;
    font-weight: 800;
    font-size: 13px;
}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit, QListWidget {
    background-color: #ffffff;
    border: 1.5px solid #94a3b8;
    border-radius: 6px;
    padding: 6px 8px;
    color: #0f172a;
    font-size: 13px;
    font-weight: 600;
    selection-background-color: #bfdbfe;
    selection-color: #1e3a8a;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border-color: #2563eb;
    background-color: #ffffff;
}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {
    background-color: #f1f5f9;
    color: #64748b;
    border-color: #cbd5e1;
}
QPushButton {
    background-color: #ffffff;
    border: 1.5px solid #94a3b8;
    border-radius: 6px;
    padding: 7px 16px;
    color: #0f172a;
    font-weight: 700;
    font-size: 13px;
}
QPushButton:hover {
    background-color: #e2e8f0;
    border-color: #475569;
    color: #000000;
}
QPushButton:pressed {
    background-color: #cbd5e1;
}
QPushButton:disabled {
    background-color: #f1f5f9;
    color: #94a3b8;
    border-color: #cbd5e1;
}
QPushButton[variant="primary"] {
    background-color: #2563eb;
    border: 1.5px solid #1d4ed8;
    color: #ffffff;
    font-weight: 800;
}
QPushButton[variant="primary"]:hover {
    background-color: #1d4ed8;
    color: #ffffff;
}
QPushButton[variant="primary"]:disabled {
    background-color: #93c5fd;
    border-color: #93c5fd;
    color: #ffffff;
}
QPushButton[variant="danger"] {
    background-color: #dc2626;
    border: 1.5px solid #b91c1c;
    color: #ffffff;
    font-weight: 800;
}
QPushButton[variant="danger"]:hover {
    background-color: #b91c1c;
    color: #ffffff;
}
QPushButton[variant="success"] {
    background-color: #16a34a;
    border: 1.5px solid #15803d;
    color: #ffffff;
    font-weight: 800;
}
QPushButton[variant="success"]:hover {
    background-color: #15803d;
    color: #ffffff;
}
QProgressBar {
    background-color: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    text-align: center;
    height: 20px;
    color: #0f172a;
    font-weight: 700;
    font-size: 12px;
}
QProgressBar::chunk {
    background-color: #2563eb;
    border-radius: 5px;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #cbd5e1;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #2563eb;
    border: 2px solid #ffffff;
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background: #1d4ed8;
}
QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    gridline-color: #e2e8f0;
    color: #0f172a;
    font-size: 13px;
    selection-background-color: #dbeafe;
    selection-color: #1e3a8a;
}
QHeaderView::section {
    background-color: #f1f5f9;
    color: #0f172a;
    padding: 8px 10px;
    border: none;
    border-bottom: 1.5px solid #94a3b8;
    border-right: 1px solid #e2e8f0;
    font-weight: 800;
    font-size: 13px;
}
QCheckBox, QRadioButton {
    color: #0f172a;
    font-size: 13px;
    font-weight: 600;
    spacing: 8px;
}
QScrollBar:vertical {
    background: #f1f5f9;
    width: 12px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #94a3b8;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #64748b;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""
