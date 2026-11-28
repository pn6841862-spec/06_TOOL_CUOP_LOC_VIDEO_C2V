"""High-contrast, crystal-clear amber/gold theme for C2V KEY desktop app."""

C2V_KEY_STYLE = """
* {
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Be Vietnam Pro", sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog {
    background-color: #fafaf9;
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
    border: 1px solid #d6d3d1;
    background-color: #ffffff;
    border-radius: 8px;
    top: -1px;
}
QTabBar::tab {
    background-color: #e7e5e4;
    color: #1c1917;
    padding: 9px 20px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #d6d3d1;
    border-bottom: none;
    font-weight: 700;
    font-size: 13px;
}
QTabBar::tab:hover {
    background-color: #d6d3d1;
    color: #000000;
}
QTabBar::tab:selected {
    background-color: #ffffff;
    color: #b45309;
    border-top: 3px solid #d97706;
    border-left: 1px solid #d6d3d1;
    border-right: 1px solid #d6d3d1;
    border-bottom: 1px solid #ffffff;
    font-weight: 800;
}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
    background-color: #ffffff;
    border: 1.5px solid #a8a29e;
    border-radius: 6px;
    padding: 6px 10px;
    color: #0f172a;
    font-size: 13px;
    font-weight: 600;
    selection-background-color: #fed7aa;
    selection-color: #7c2d12;
}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #d97706;
    background-color: #ffffff;
}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {
    background-color: #f5f5f4;
    color: #78716c;
    border-color: #d6d3d1;
}
QPushButton {
    background-color: #ffffff;
    border: 1.5px solid #a8a29e;
    border-radius: 6px;
    padding: 7px 16px;
    color: #1c1917;
    font-weight: 700;
    font-size: 13px;
}
QPushButton:hover {
    background-color: #fef3c7;
    border-color: #d97706;
    color: #78350f;
}
QPushButton:pressed {
    background-color: #fde68a;
}
QPushButton:disabled {
    background-color: #f5f5f4;
    color: #a8a29e;
    border-color: #d6d3d1;
}
QPushButton[variant="primary"] {
    background-color: #d97706;
    border: 1.5px solid #b45309;
    color: #ffffff;
    font-weight: 800;
}
QPushButton[variant="primary"]:hover {
    background-color: #b45309;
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
QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #fffbeb;
    border: 1px solid #d6d3d1;
    border-radius: 6px;
    gridline-color: #f5f5f4;
    color: #0f172a;
    font-size: 13px;
    selection-background-color: #fef3c7;
    selection-color: #78350f;
}
QHeaderView::section {
    background-color: #fef3c7;
    color: #78350f;
    border: none;
    border-bottom: 2px solid #d97706;
    border-right: 1px solid #fde68a;
    padding: 8px 10px;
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
    background: #f5f5f4;
    width: 12px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #a8a29e;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #78716c;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""
