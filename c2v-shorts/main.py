"""C2V SHORTS — AI Long-to-Shorts Studio (PySide6 + Whisper + FFmpeg)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.shorts_engine import (
    VIDEO_EXTENSIONS,
    ShortsConfig,
    probe_video_info,
    process_shorts_batch,
    scan_youtube_channel,
)

STYLE = """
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
QGroupBox {
    border: 1.5px solid #cbd5e1;
    border-radius: 8px;
    margin-top: 14px;
    padding: 16px 12px 12px 12px;
    font-weight: 800;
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
    selection-background-color: #dbeafe;
    selection-color: #1e40af;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border-color: #2563eb;
    background-color: #ffffff;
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
QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1.5px solid #cbd5e1;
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
    font-weight: 800;
    font-size: 13px;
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
"""


class ShortsPreviewCanvas(QWidget):
    """Left 9:16 interactive preview matching C2V Shorts screenshot."""

    def __init__(self, cfg: ShortsConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._dragging = False
        self._last_y = 0.0
        self.setMinimumSize(250, 480)
        self.setMaximumWidth(280)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())

        # Outer preview card background
        outer_rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        p.fillRect(outer_rect, QColor("#f8fafc"))
        p.setPen(QPen(QColor("#e2e8f0"), 1))
        p.drawRoundedRect(outer_rect, 8, 8)

        cw = w - 24
        ch = cw * 16.0 / 9.0
        if ch > h - 24:
            ch = h - 24
            cw = ch * 9.0 / 16.0
        canvas = QRectF((w - cw) / 2.0, (h - ch) / 2.0, cw, ch)

        # Realistic smartphone bezel
        bezel = canvas.adjusted(-5, -5, 5, 5)
        p.fillRect(bezel, QColor("#0f172a"))
        p.setPen(QPen(QColor("#334155"), 1))
        p.drawRoundedRect(bezel, 10, 10)

        # Canvas screen fill
        p.fillRect(canvas, QColor(self.cfg.bg_color))
        p.setPen(QPen(QColor("#0f172a"), 1))
        p.drawRect(canvas)

        # Video center box
        vbox = QRectF(canvas.left() + 6, canvas.top() + ch * 0.25, cw - 12, ch * 0.45)
        p.fillRect(vbox, QColor("#1e293b"))
        p.setPen(QPen(QColor("#3b82f6"), 2, Qt.PenStyle.DashLine))
        p.drawRoundedRect(vbox, 6, 6)
        p.setPen(QColor("#f8fafc"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        label_mid = "Crop 9:16" if self.cfg.layout_mode == "Bình thường" else "Video gốc"
        p.drawText(vbox, Qt.AlignmentFlag.AlignCenter, label_mid)

        # Title
        if self.cfg.show_title:
            tr = QRectF(canvas.left() + 14, canvas.top() + ch * 0.16, cw - 28, 36)
            if self.cfg.title_bg_on:
                p.fillRect(tr, QColor(self.cfg.title_bg_color))
            p.setPen(QColor(self.cfg.title_text_color))
            p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            p.drawText(tr, Qt.AlignmentFlag.AlignCenter, self.cfg.title_text or "Tiêu đề sẽ nằm ở đây")

        # Hook
        if self.cfg.show_hook and self.cfg.hook_text.strip():
            hr = QRectF(canvas.left() + 18, canvas.top() + ch * 0.27, cw - 36, 26)
            if self.cfg.hook_bg_on:
                p.fillRect(hr, QColor(self.cfg.hook_bg_color))
            p.setPen(QColor(self.cfg.hook_text_color))
            p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            p.drawText(hr, Qt.AlignmentFlag.AlignCenter, self.cfg.hook_text)

        # Subtitle preview
        if self.cfg.show_subs:
            sy = canvas.top() + ch * self.cfg.sub_pos_y
            sr = QRectF(canvas.left() + 14, sy - 16, cw - 28, 32)
            if self.cfg.sub_bg_on:
                p.fillRect(sr, QColor(self.cfg.sub_bg_color))
            p.setPen(QColor(self.cfg.sub_text_color))
            fs = max(9, int(12 * self.cfg.sub_size_pct / 50.0))
            p.setFont(QFont("Segoe UI", fs, QFont.Weight.Bold))
            txt = "XEM TRƯỚC TỪNG CHỮ" if "Highlight" in self.cfg.sub_style or "Tự Động" in self.cfg.sub_style else "CHỮ"
            p.drawText(sr, Qt.AlignmentFlag.AlignCenter, txt)

        p.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self._dragging = True
        self._last_y = event.position().y()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._dragging:
            dy = (event.position().y() - self._last_y) / max(1.0, float(self.height()))
            self._last_y = event.position().y()
            self.cfg.sub_pos_y = max(0.15, min(0.92, self.cfg.sub_pos_y + dy))
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._dragging = False


class KeysDialog(QDialog):
    def __init__(self, title: str, keys: list[str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(440, 260)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Mỗi dòng 1 API key:"))
        self.ed = QPlainTextEdit("\n".join(keys))
        lay.addWidget(self.ed, 1)
        b = QPushButton("Lưu")
        b.clicked.connect(self.accept)
        lay.addWidget(b)

    def keys(self) -> list[str]:
        return [k.strip() for k in self.ed.toPlainText().splitlines() if k.strip()]


class ShortsWorker(QThread):
    log_sig = Signal(str)
    prog_sig = Signal(int)
    done_sig = Signal(int)
    err_sig = Signal(str)

    def __init__(self, cfg: ShortsConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        try:
            n = process_shorts_batch(
                self.cfg,
                self.log_sig.emit,
                lambda p: self.prog_sig.emit(int(p * 100)),
                self._stop.is_set,
            )
            self.done_sig.emit(n)
        except Exception as exc:
            self.err_sig.emit(str(exc))


class FilterChannelWorker(QThread):
    done_sig = Signal(list)
    err_sig = Signal(str)

    def __init__(self, url: str, keys: list[str], min_views: int) -> None:
        super().__init__()
        self.url, self.keys, self.min_views = url, keys, min_views

    def run(self) -> None:
        try:
            self.done_sig.emit(scan_youtube_channel(self.url, self.keys, self.min_views))
        except Exception as exc:
            self.err_sig.emit(str(exc))


class C2VShortsWindow(QMainWindow):
    """Main window matching C2V Shorts 3-tab layout."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BETA TOOL — Tạo Video Ngắn AI (v1.9)")
        self.resize(1340, 820)
        self.cfg = ShortsConfig()
        self.worker: Optional[ShortsWorker] = None
        self.fc_worker: Optional[FilterChannelWorker] = None

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(splitter)

        # Left Preview 9:16
        left = QWidget()
        l_lay = QVBoxLayout(left)
        l_lay.addWidget(QLabel("Preview 9:16"))
        note = QLabel("Khung minh họa bố cục. Kéo phụ đề trên preview để chỉnh vị trí; dùng <Cỡ chữ> để phóng to/thu nhỏ.")
        note.setWordWrap(True)
        l_lay.addWidget(note)
        self.preview = ShortsPreviewCanvas(self.cfg)
        l_lay.addWidget(self.preview, 1)
        splitter.addWidget(left)

        # Right 3 Tabs
        self.tabs = QTabWidget()
        self._build_short_tab()
        self._build_output_tab()
        self._build_channel_tab()
        splitter.addWidget(self.tabs)
        splitter.setStretchFactor(1, 3)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Sẵn sàng. | Phiên bản 1.9")

    def _build_short_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        g1 = QGroupBox("Nguồn video -> Short")
        f1 = QFormLayout(g1)

        r_vid = QHBoxLayout()
        self.ed_src = QLineEdit()
        self.ed_src.setPlaceholderText("Chọn file hoặc thư mục video (gồm cả thư mục con)")
        r_vid.addWidget(self.ed_src, 1)
        b_file = QPushButton("Chọn file")
        b_file.clicked.connect(self._pick_file)
        r_vid.addWidget(b_file)
        b_dir = QPushButton("Chọn folder")
        b_dir.clicked.connect(self._pick_dir)
        r_vid.addWidget(b_dir)
        f1.addRow("Video:", r_vid)

        r_opt = QHBoxLayout()
        self.cb_dur = QComboBox()
        self.cb_dur.addItems(["15s~30s", "30s~50s", "45s~60s", "60s~90s"])
        self.cb_dur.setCurrentText("30s~50s")
        self.cb_lang = QComboBox()
        self.cb_lang.addItems(["Tự động", "Tiếng Việt", "English", "Tiếng Nhật", "Tiếng Hàn", "Tiếng Thái", "Tiếng Trung"])
        self.cb_parts = QComboBox()
        self.cb_parts.addItems(["Tự động", "1", "2", "3", "4", "5", "8", "10"])
        r_opt.addWidget(QLabel("Thời lượng:"))
        r_opt.addWidget(self.cb_dur)
        r_opt.addWidget(QLabel("Ngôn ngữ gốc:"))
        r_opt.addWidget(self.cb_lang)
        r_opt.addWidget(QLabel("Số phần:"))
        r_opt.addWidget(self.cb_parts)
        f1.addRow(r_opt)

        r_ai = QHBoxLayout()
        self.cb_ai = QComboBox()
        self.cb_ai.addItems(["Tự động (Không cần AI Key)", "Gemini", "OpenAI"])
        self.cb_ai.setCurrentText(self.cfg.ai_provider)
        self.cb_model = QComboBox()
        self.cb_model.setEditable(True)
        self.cb_model.addItems(
            ["gemini-3.1-flash-lite-preview", "gemini-flash-lite-latest", "gemini-3-flash-preview", "gemini-flash-latest", "gpt-4o-mini", "gpt-4o"]
        )
        self.cb_model.setCurrentText(self.cfg.ai_model)
        b_keys = QPushButton("API Keys...")
        b_keys.clicked.connect(self._edit_ai_keys)
        r_ai.addWidget(QLabel("AI:"))
        r_ai.addWidget(self.cb_ai)
        r_ai.addWidget(QLabel("Model:"))
        r_ai.addWidget(self.cb_model, 1)
        r_ai.addWidget(b_keys)
        f1.addRow(r_ai)

        r_out = QHBoxLayout()
        self.ed_out = QLineEdit(self.cfg.output_dir)
        b_out = QPushButton("Chọn...")
        b_out.clicked.connect(self._pick_out)
        r_out.addWidget(self.ed_out, 1)
        r_out.addWidget(b_out)
        f1.addRow("Thư mục lưu:", r_out)

        self.chk_per_vid = QCheckBox("Mỗi video 1 folder")
        self.chk_per_vid.setChecked(True)
        f1.addRow(self.chk_per_vid)

        r_run = QHBoxLayout()
        self.btn_start = QPushButton("▶ Bắt đầu")
        self.btn_start.setStyleSheet("background-color: #2563eb; border: 1px solid #1d4ed8; color: #ffffff; font-weight: 700; padding: 7px 22px; border-radius: 6px;")
        self.btn_start.clicked.connect(self._start)
        r_run.addWidget(self.btn_start)
        self.btn_stop = QPushButton("■ Dừng")
        self.btn_stop.setStyleSheet("background-color: #dc2626; border: 1px solid #b91c1c; color: #ffffff; font-weight: 700; padding: 7px 22px; border-radius: 6px;")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda: self.worker and self.worker.stop())
        r_run.addWidget(self.btn_stop)
        r_run.addStretch(1)
        f1.addRow(r_run)
        lay.addWidget(g1)

        g2 = QGroupBox("Bố cục 9:16")
        f2 = QFormLayout(g2)
        r_lay = QHBoxLayout()
        self.cb_layout = QComboBox()
        self.cb_layout.addItems(["Bình thường", "Giữ tỉ lệ gốc"])
        self.cb_layout.currentTextChanged.connect(self._sync_preview)
        self.cb_qual = QComboBox()
        self.cb_qual.addItems(["720p", "1080p"])
        self.cb_bg = QComboBox()
        self.cb_bg.addItems(["Màu nền", "Blur nền"])
        b_bgc = QPushButton("Màu")
        b_bgc.clicked.connect(lambda: self._pick_color("bg_color"))
        r_lay.addWidget(QLabel("Mẫu:"))
        r_lay.addWidget(self.cb_layout)
        r_lay.addWidget(QLabel("Chất lượng:"))
        r_lay.addWidget(self.cb_qual)
        r_lay.addWidget(QLabel("Nền:"))
        r_lay.addWidget(self.cb_bg)
        r_lay.addWidget(b_bgc)
        f2.addRow(r_lay)

        r_title = QHBoxLayout()
        self.chk_title = QCheckBox("Hiện tiêu đề")
        self.chk_title.setChecked(True)
        self.chk_title.stateChanged.connect(self._sync_preview)
        self.ed_title = QLineEdit(self.cfg.title_text)
        self.ed_title.textChanged.connect(self._sync_preview)
        self.chk_ai_title = QCheckBox("AI tiêu đề")
        self.chk_ai_title.setChecked(True)
        r_title.addWidget(self.chk_title)
        r_title.addWidget(self.ed_title, 1)
        r_title.addWidget(self.chk_ai_title)
        f2.addRow(r_title)

        r_hook = QHBoxLayout()
        self.chk_hook = QCheckBox("Hiện hook")
        self.chk_hook.stateChanged.connect(self._sync_preview)
        self.ed_hook = QLineEdit()
        self.ed_hook.setPlaceholderText("Nhập dòng hook (tùy chọn)")
        self.ed_hook.textChanged.connect(self._sync_preview)
        r_hook.addWidget(self.chk_hook)
        r_hook.addWidget(self.ed_hook, 1)
        f2.addRow(r_hook)

        r_sub = QHBoxLayout()
        self.chk_subs = QCheckBox("Phụ đề trên video")
        self.chk_subs.setChecked(True)
        self.chk_subs.stateChanged.connect(self._sync_preview)
        self.cb_sub_style = QComboBox()
        self.cb_sub_style.addItems(["Tự Động", "Highlight từng chữ", "Đơn giản"])
        self.cb_sub_style.currentTextChanged.connect(self._sync_preview)
        self.sp_sub_size = QSpinBox()
        self.sp_sub_size.setRange(30, 150)
        self.sp_sub_size.setSuffix("%")
        self.sp_sub_size.setValue(50)
        self.sp_sub_size.valueChanged.connect(self._sync_preview)
        b_def = QPushButton("Vị trí mặc định")
        b_def.clicked.connect(lambda: (setattr(self.cfg, "sub_pos_y", 0.72), self.preview.update()))
        r_sub.addWidget(self.chk_subs)
        r_sub.addWidget(self.cb_sub_style)
        r_sub.addWidget(QLabel("Cỡ chữ:"))
        r_sub.addWidget(self.sp_sub_size)
        r_sub.addWidget(b_def)
        f2.addRow(r_sub)
        lay.addWidget(g2)

        self.prog = QProgressBar()
        lay.addWidget(self.prog)
        lay.addWidget(QLabel("Tiến độ:"))
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        lay.addWidget(self.log_box, 1)
        self.tabs.addTab(tab, "Short")

    def _build_output_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        r = QHBoxLayout()
        self.lbl_out_summary = QLabel("0 video short")
        r.addWidget(self.lbl_out_summary, 1)
        b_ref = QPushButton("Làm mới danh sách")
        b_ref.clicked.connect(self._refresh_outputs)
        r.addWidget(b_ref)
        b_open = QPushButton("Mở thư mục xuất")
        b_open.clicked.connect(lambda: os.name == "nt" and Path(self.ed_out.text()).is_dir() and os.startfile(self.ed_out.text()))
        r.addWidget(b_open)
        lay.addLayout(r)

        self.list_outputs = QListWidget()
        self.list_outputs.itemDoubleClicked.connect(lambda it: os.name == "nt" and os.startfile(it.data(256)))
        lay.addWidget(self.list_outputs, 1)
        self.tabs.addTab(tab, "Video đầu ra")

    def _build_channel_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("URL kênh:"))
        self.ed_ch_url = QLineEdit()
        r1.addWidget(self.ed_ch_url, 1)
        self.btn_ch_scan = QPushButton("Lọc")
        self.btn_ch_scan.clicked.connect(self._scan_channel)
        r1.addWidget(self.btn_ch_scan)
        b_yt = QPushButton("YouTube API...")
        b_yt.clicked.connect(self._edit_yt_keys)
        r1.addWidget(b_yt)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("View tối thiểu:"))
        self.sp_min_view = QSpinBox()
        self.sp_min_view.setRange(0, 100_000_000)
        self.sp_min_view.setValue(10000)
        r2.addWidget(self.sp_min_view)
        b_sel = QPushButton("Chọn view ≥")
        b_sel.clicked.connect(self._select_min_view)
        r2.addWidget(b_sel)
        b_cp = QPushButton("Copy link đã chọn")
        b_cp.clicked.connect(self._copy_ch_links)
        r2.addWidget(b_cp)
        r2.addStretch(1)
        lay.addLayout(r2)

        self.tbl_ch = QTableWidget(0, 7)
        self.tbl_ch.setHorizontalHeaderLabels(["Chọn", "Tiêu đề", "Lượt xem", "Lượt thích", "Ngày đăng", "Thời lượng", "URL"])
        self.tbl_ch.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.tbl_ch, 1)
        self.tabs.addTab(tab, "LỌC KÊNH")

    def _pick_file(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Chọn video", "", "Videos (*.mp4 *.mov *.mkv *.avi *.webm)")
        if f:
            self.ed_src.setText(f)

    def _pick_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục video")
        if d:
            self.ed_src.setText(d)

    def _pick_out(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu")
        if d:
            self.ed_out.setText(d)

    def _pick_color(self, attr: str) -> None:
        col = QColorDialog.getColor(parent=self)
        if col.isValid():
            setattr(self.cfg, attr, col.name())
            self.preview.update()

    def _edit_ai_keys(self) -> None:
        dlg = KeysDialog("AI API Keys (Gemini / OpenAI)", self.cfg.ai_keys, self)
        if dlg.exec():
            self.cfg.ai_keys = dlg.keys()

    def _edit_yt_keys(self) -> None:
        dlg = KeysDialog("YouTube Data API v3 Keys", self.cfg.youtube_api_keys, self)
        if dlg.exec():
            self.cfg.youtube_api_keys = dlg.keys()

    def _sync_preview(self) -> None:
        self.cfg.layout_mode = self.cb_layout.currentText()
        self.cfg.show_title = self.chk_title.isChecked()
        self.cfg.title_text = self.ed_title.text()
        self.cfg.show_hook = self.chk_hook.isChecked()
        self.cfg.hook_text = self.ed_hook.text()
        self.cfg.show_subs = self.chk_subs.isChecked()
        self.cfg.sub_style = self.cb_sub_style.currentText()
        self.cfg.sub_size_pct = self.sp_sub_size.value()
        self.preview.update()

    def _start(self) -> None:
        self._sync_preview()
        self.cfg.source_path = self.ed_src.text().strip()
        self.cfg.output_dir = self.ed_out.text().strip()
        self.cfg.duration_range = self.cb_dur.currentText()
        self.cfg.language = self.cb_lang.currentText()
        self.cfg.max_parts = self.cb_parts.currentText()
        self.cfg.ai_provider = self.cb_ai.currentText()
        self.cfg.ai_model = self.cb_model.currentText().strip()
        self.cfg.one_folder_per_video = self.chk_per_vid.isChecked()
        self.cfg.quality = self.cb_qual.currentText()
        self.cfg.bg_mode = self.cb_bg.currentText()
        self.cfg.ai_title = self.chk_ai_title.isChecked()

        if not self.cfg.source_path:
            QMessageBox.warning(self, "Thiếu nguồn", "Chọn video hoặc thư mục nguồn trước.")
            return
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.prog.setValue(0)
        self.worker = ShortsWorker(self.cfg)
        self.worker.log_sig.connect(self.log_box.appendPlainText)
        self.worker.prog_sig.connect(self.prog.setValue)
        self.worker.done_sig.connect(self._on_done)
        self.worker.err_sig.connect(lambda e: (self._reset(), QMessageBox.critical(self, "Lỗi", e)))
        self.worker.start()

    def _on_done(self, n: int) -> None:
        self._reset()
        self.log_box.appendPlainText(f"✅ Hoàn tất! Đã xuất {n} short.")
        self._refresh_outputs()

    def _reset(self) -> None:
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    def _refresh_outputs(self) -> None:
        self.list_outputs.clear()
        root = Path(self.ed_out.text().strip())
        if not root.is_dir():
            return
        files = sorted(p for p in root.rglob("*.mp4") if p.is_file())
        self.lbl_out_summary.setText(f"{len(files)} video short (double-click để mở xem)")
        for f in files:
            it = QListWidgetItem(f"{f.parent.name}/{f.name}")
            it.setData(256, str(f))
            self.list_outputs.addItem(it)

    def _scan_channel(self) -> None:
        url = self.ed_ch_url.text().strip()
        if not url:
            return
        self.btn_ch_scan.setEnabled(False)
        self.fc_worker = FilterChannelWorker(url, self.cfg.youtube_api_keys, 0)
        self.fc_worker.done_sig.connect(self._show_ch_rows)
        self.fc_worker.err_sig.connect(lambda e: (self.btn_ch_scan.setEnabled(True), QMessageBox.critical(self, "Lỗi", e)))
        self.fc_worker.start()

    def _show_ch_rows(self, rows: list[dict]) -> None:
        self.btn_ch_scan.setEnabled(True)
        self.tbl_ch.setRowCount(0)
        for row in rows:
            r = self.tbl_ch.rowCount()
            self.tbl_ch.insertRow(r)
            chk = QTableWidgetItem()
            chk.setCheckState(Qt.CheckState.Unchecked)
            self.tbl_ch.setItem(r, 0, chk)
            self.tbl_ch.setItem(r, 1, QTableWidgetItem(row["title"]))
            self.tbl_ch.setItem(r, 2, QTableWidgetItem(str(row["views"])))
            self.tbl_ch.setItem(r, 3, QTableWidgetItem(str(row["likes"])))
            self.tbl_ch.setItem(r, 4, QTableWidgetItem(row["published"]))
            self.tbl_ch.setItem(r, 5, QTableWidgetItem(row["duration"]))
            self.tbl_ch.setItem(r, 6, QTableWidgetItem(row["url"]))

    def _select_min_view(self) -> None:
        mv = self.sp_min_view.value()
        for r in range(self.tbl_ch.rowCount()):
            v = int(self.tbl_ch.item(r, 2).text() or 0)
            self.tbl_ch.item(r, 0).setCheckState(Qt.CheckState.Checked if v >= mv else Qt.CheckState.Unchecked)

    def _copy_ch_links(self) -> None:
        links = [
            self.tbl_ch.item(r, 6).text()
            for r in range(self.tbl_ch.rowCount())
            if self.tbl_ch.item(r, 0).checkState() == Qt.CheckState.Checked
        ]
        if links:
            QApplication.clipboard().setText("\n".join(links))
            QMessageBox.information(self, "Đã copy", f"Đã copy {len(links)} link video.")


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = C2VShortsWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

