"""C2V AUTO — YouTube Channel Monitor & Telegram Notifier (PySide6)."""

from __future__ import annotations

import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

import httpx
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.monitor import AutoConfig, DetectedVideo, MonitoredChannel, resolve_channel_id, scan_once

DATA_PATH = ROOT / "c2v_auto_data.json"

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
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit, QListWidget {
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
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {
    border-color: #2563eb;
    background-color: #ffffff;
}
QListWidget {
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 8px;
    padding: 4px;
    color: #0f172a;
    font-size: 13px;
    font-weight: 600;
}
QListWidget::item {
    padding: 7px 10px;
    border-radius: 6px;
    margin: 1px 0;
    color: #0f172a;
}
QListWidget::item:hover {
    background-color: #f1f5f9;
}
QListWidget::item:selected {
    background-color: #dbeafe;
    color: #1e3a8a;
    font-weight: 700;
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
QSplitter::handle {
    background-color: #cbd5e1;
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


class ApiConfigDialog(QDialog):
    """Configure YouTube API Keys (optional) and Telegram Bot settings."""

    def __init__(self, cfg: AutoConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cấu hình API (YouTube & Telegram)")
        self.resize(480, 340)
        form = QFormLayout(self)

        self.ed_keys = QPlainTextEdit("\n".join(cfg.youtube_api_keys))
        self.ed_keys.setPlaceholderText("Không bắt buộc — bỏ trống sẽ dùng YouTube RSS miễn phí")
        self.ed_token = QLineEdit(cfg.telegram_bot_token)
        self.ed_chat = QLineEdit(cfg.telegram_chat_id)
        form.addRow("YouTube API Keys (mỗi dòng 1 key):", self.ed_keys)
        form.addRow("Telegram Bot Token:", self.ed_token)
        form.addRow("Telegram Chat ID:", self.ed_chat)

        btns = QHBoxLayout()
        b_test = QPushButton("Test Telegram")
        b_test.clicked.connect(self._test_tg)
        btns.addWidget(b_test)
        b_ok = QPushButton("Lưu")
        b_ok.clicked.connect(self.accept)
        btns.addWidget(b_ok)
        form.addRow(btns)

    def _test_tg(self) -> None:
        tok, cid = self.ed_token.text().strip(), self.ed_chat.text().strip()
        if not tok or not cid:
            QMessageBox.warning(self, "Thiếu thông tin", "Nhập Bot Token và Chat ID trước.")
            return
        try:
            r = httpx.post(
                f"https://api.telegram.org/bot{tok}/sendMessage",
                json={"chat_id": cid, "text": "✅ BETA TOOL đã kết nối Telegram thành công!"},
                timeout=10.0,
            )
            r.raise_for_status()
            QMessageBox.information(self, "Thành công", "Đã gửi tin nhắn thử tới Telegram.")
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi Telegram", str(exc))

    def apply(self, cfg: AutoConfig) -> None:
        cfg.youtube_api_keys = [k.strip() for k in self.ed_keys.toPlainText().splitlines() if k.strip()]
        cfg.telegram_bot_token = self.ed_token.text().strip()
        cfg.telegram_chat_id = self.ed_chat.text().strip()


class MonitorWorker(QThread):
    log_sig = Signal(str)
    video_sig = Signal(object)
    stopped_sig = Signal()

    def __init__(self, cfg: AutoConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        self.log_sig.emit(f"▶ Bắt đầu theo dõi {len([c for c in self.cfg.channels if not c.paused])} kênh...")
        while not self._stop.is_set():
            scan_once(self.cfg, self.log_sig.emit, self.video_sig.emit, self._stop.is_set)
            self.cfg.save(DATA_PATH)
            for _ in range(max(1, self.cfg.scan_interval_sec)):
                if self._stop.is_set():
                    break
                time.sleep(1.0)
        self.stopped_sig.emit()


class C2VAutoWindow(QMainWindow):
    """Main window matching C2V AUTO layout."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BETA TOOL — Theo dõi kênh YouTube & thông báo Telegram (v4.0)")
        self.resize(1240, 740)
        self.cfg = AutoConfig.load(DATA_PATH)
        self.worker: Optional[MonitorWorker] = None

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(splitter)

        # Left Pane
        left = QWidget()
        l_lay = QVBoxLayout(left)
        s_row = QHBoxLayout()
        s_row.addWidget(QLabel("🔍 Tìm kiếm:"))
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Nhập từ khóa để lọc kênh hoặc tên hiển thị...")
        self.ed_search.textChanged.connect(self._filter_table)
        s_row.addWidget(self.ed_search, 1)
        l_lay.addLayout(s_row)

        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["STT", "Kênh đang theo dõi", "Tên hiển thị", "Trạng thái"])
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tbl.customContextMenuRequested.connect(self._table_menu)
        l_lay.addWidget(self.tbl, 2)

        self.ed_paste = QPlainTextEdit()
        self.ed_paste.setPlaceholderText("Dán link kênh YouTube hoặc Channel ID (UC...)\nMỗi dòng một kênh (tùy chọn: URL | Tên hiển thị)")
        self.ed_paste.setMaximumHeight(110)
        l_lay.addWidget(self.ed_paste)

        l_btns = QHBoxLayout()
        for label, cb in (
            ("Thêm kênh", self._add_channels),
            ("Refresh", self._refresh_table),
            ("Xóa đã chọn", self._delete_selected),
        ):
            b = QPushButton(label)
            b.clicked.connect(cb)
            l_btns.addWidget(b)
        l_btns.addStretch(1)
        l_lay.addLayout(l_btns)
        splitter.addWidget(left)

        # Right Pane
        right = QWidget()
        r_lay = QVBoxLayout(right)

        top_r = QHBoxLayout()
        b_api = QPushButton("Cấu hình API")
        b_api.clicked.connect(self._open_api_dlg)
        top_r.addWidget(b_api)
        b_cancel = QPushButton("Hủy xử lý")
        b_cancel.clicked.connect(self._stop_monitor)
        top_r.addWidget(b_cancel)
        top_r.addStretch(1)
        r_lay.addLayout(top_r)

        r_lay.addWidget(QLabel("📋 Trạng thái Logs:"))
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setStyleSheet("border: 1.5px solid #cbd5e1; border-left: 4px solid #10b981; border-radius: 6px; background: #ffffff; color: #0f172a; font-family: 'Cascadia Code', Consolas, monospace; font-size: 12px; font-weight: 600; padding: 6px;")
        self.log_box.setMaximumHeight(180)
        r_lay.addWidget(self.log_box)

        opt1 = QHBoxLayout()
        opt1.addWidget(QLabel("Nghỉ quét (giây):"))
        self.sp_interval = QSpinBox()
        self.sp_interval.setRange(3, 3600)
        self.sp_interval.setValue(self.cfg.scan_interval_sec)
        opt1.addWidget(self.sp_interval)
        opt1.addWidget(QLabel("Video trong (phút):"))
        self.sp_lookback = QSpinBox()
        self.sp_lookback.setRange(1, 10080)
        self.sp_lookback.setValue(self.cfg.lookback_minutes)
        opt1.addWidget(self.sp_lookback)
        r_lay.addLayout(opt1)

        opt2 = QHBoxLayout()
        opt2.addWidget(QLabel("Lọc thời lượng:"))
        self.cb_dur = QComboBox()
        self.cb_dur.addItems(["Cả short và dài", "Chỉ short (<= 60s)", "Chỉ video dài (> 60s)", "Chỉ video dài (> 3 phút)"])
        self.cb_dur.setCurrentText(self.cfg.duration_filter)
        opt2.addWidget(self.cb_dur, 1)
        opt2.addWidget(QLabel("Bỏ qua (phút):"))
        self.sp_cool = QSpinBox()
        self.sp_cool.setRange(1, 10080)
        self.sp_cool.setValue(self.cfg.cooldown_minutes)
        opt2.addWidget(self.sp_cool)
        r_lay.addLayout(opt2)

        r_lay.addWidget(QLabel("Video mới phát hiện:"))
        self.list_found = QListWidget()
        self.list_found.itemDoubleClicked.connect(lambda it: webbrowser.open(it.data(256)))
        r_lay.addWidget(self.list_found, 1)

        bot = QHBoxLayout()
        bot.addStretch(1)
        self.btn_start = QPushButton("Bắt đầu")
        self.btn_start.setStyleSheet("background-color: #16a34a; border: 1px solid #15803d; color: #ffffff; font-weight: 700; padding: 7px 20px; border-radius: 6px;")
        self.btn_start.clicked.connect(self._start_monitor)
        bot.addWidget(self.btn_start)

        self.btn_stop = QPushButton("Dừng")
        self.btn_stop.setStyleSheet("background-color: #dc2626; border: 1px solid #b91c1c; color: #ffffff; font-weight: 700; padding: 7px 20px; border-radius: 6px;")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_monitor)
        bot.addWidget(self.btn_stop)

        b_save = QPushButton("⚙ Cấu hình")
        b_save.clicked.connect(self._save_settings)
        bot.addWidget(b_save)
        bot.addWidget(QLabel("Phiên bản 4.0"))
        r_lay.addLayout(bot)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)

        self._refresh_table()
        self.log_box.appendPlainText(f"✅ Đã tải {len(self.cfg.channels)} kênh từ bộ nhớ.")

    def _refresh_table(self) -> None:
        self.tbl.setRowCount(0)
        for idx, ch in enumerate(self.cfg.channels, start=1):
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            self.tbl.setItem(r, 0, QTableWidgetItem(str(idx)))
            self.tbl.setItem(r, 1, QTableWidgetItem(ch.channel_id))
            self.tbl.setItem(r, 2, QTableWidgetItem(ch.display_name or "—"))
            self.tbl.setItem(r, 3, QTableWidgetItem("⏸ Tạm dừng" if ch.paused else "✅ Đang theo dõi"))
        self._filter_table(self.ed_search.text())

    def _filter_table(self, txt: str) -> None:
        needle = txt.strip().lower()
        for r in range(self.tbl.rowCount()):
            row_txt = f"{self.tbl.item(r, 1).text()} {self.tbl.item(r, 2).text()}".lower()
            self.tbl.setRowHidden(r, bool(needle and needle not in row_txt))

    def _add_channels(self) -> None:
        lines = [ln.strip() for ln in self.ed_paste.toPlainText().splitlines() if ln.strip()]
        if not lines:
            return
        existing = {c.channel_id for c in self.cfg.channels}
        added = 0
        for ln in lines:
            try:
                cid, alias = resolve_channel_id(ln)
                if cid not in existing:
                    self.cfg.channels.append(MonitoredChannel(channel_id=cid, display_name=alias))
                    existing.add(cid)
                    added += 1
            except Exception as exc:
                self.log_box.appendPlainText(f"⚠️ Không thêm được '{ln}': {exc}")
        self.ed_paste.clear()
        self.cfg.save(DATA_PATH)
        self._refresh_table()
        self.log_box.appendPlainText(f"✅ Đã thêm {added} kênh mới.")

    def _delete_selected(self) -> None:
        rows = sorted({idx.row() for idx in self.tbl.selectedIndexes()}, reverse=True)
        for r in rows:
            if 0 <= r < len(self.cfg.channels):
                self.cfg.channels.pop(r)
        self.cfg.save(DATA_PATH)
        self._refresh_table()

    def _table_menu(self, pos) -> None:
        row = self.tbl.rowAt(pos.y())
        if row < 0 or row >= len(self.cfg.channels):
            return
        ch = self.cfg.channels[row]
        menu = QMenu(self)
        a_toggle = menu.addAction("Tiếp tục theo dõi" if ch.paused else "Tạm dừng theo dõi")
        a_open = menu.addAction("Mở kênh trên YouTube")
        a_copy = menu.addAction("Copy URL kênh")
        act = menu.exec(self.tbl.viewport().mapToGlobal(pos))
        if act == a_toggle:
            ch.paused = not ch.paused
            self.cfg.save(DATA_PATH)
            self._refresh_table()
        elif act == a_open:
            webbrowser.open(f"https://www.youtube.com/channel/{ch.channel_id}")
        elif act == a_copy:
            QApplication.clipboard().setText(f"https://www.youtube.com/channel/{ch.channel_id}")

    def _open_api_dlg(self) -> None:
        dlg = ApiConfigDialog(self.cfg, self)
        if dlg.exec():
            dlg.apply(self.cfg)
            self.cfg.save(DATA_PATH)
            self.log_box.appendPlainText("✅ Đã cập nhật cấu hình API / Telegram.")

    def _save_settings(self) -> None:
        self.cfg.scan_interval_sec = self.sp_interval.value()
        self.cfg.lookback_minutes = self.sp_lookback.value()
        self.cfg.duration_filter = self.cb_dur.currentText()
        self.cfg.cooldown_minutes = self.sp_cool.value()
        self.cfg.save(DATA_PATH)
        self.log_box.appendPlainText("✅ Đã lưu cấu hình quét.")

    def _on_video_found(self, vid: DetectedVideo) -> None:
        it = QListWidgetItem(f"[{vid.kind_label}] {vid.channel_name} — {vid.title}\n{vid.url}")
        it.setData(256, vid.url)
        self.list_found.insertItem(0, it)

    def _start_monitor(self) -> None:
        self._save_settings()
        if not [c for c in self.cfg.channels if not c.paused]:
            QMessageBox.warning(self, "Chưa có kênh", "Hãy thêm ít nhất 1 kênh đang theo dõi.")
            return
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.worker = MonitorWorker(self.cfg)
        self.worker.log_sig.connect(self.log_box.appendPlainText)
        self.worker.video_sig.connect(self._on_video_found)
        self.worker.stopped_sig.connect(self._on_stopped)
        self.worker.start()

    def _stop_monitor(self) -> None:
        if self.worker:
            self.worker.stop()

    def _on_stopped(self) -> None:
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.log_box.appendPlainText("⏹ Đã dừng theo dõi.")


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = C2VAutoWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

