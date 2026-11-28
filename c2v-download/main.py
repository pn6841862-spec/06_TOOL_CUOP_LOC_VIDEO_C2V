"""C2V DOWNLOAD — 4-Platform Video Downloader (PySide6 + yt-dlp)."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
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

from core.downloader import DownloadOptions, run_download_batch, scrape_channel_videos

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
QWidget#sidebar {
    background-color: #ffffff;
    border-right: 1.5px solid #cbd5e1;
}
QPushButton[role="nav"] {
    text-align: left;
    padding: 12px 16px;
    border: none;
    border-radius: 8px;
    background: transparent;
    font-weight: 700;
    font-size: 13.5px;
    color: #1e293b;
    margin: 2px 4px;
}
QPushButton[role="nav"]:hover {
    background-color: #e2e8f0;
    color: #000000;
}
QPushButton[role="nav"]:checked {
    background-color: #dbeafe;
    color: #1d4ed8;
    font-weight: 800;
    border-left: 4px solid #2563eb;
}
QPushButton[role="accent"] {
    background-color: #2563eb;
    border: 1.5px solid #1d4ed8;
    color: #ffffff;
    border-radius: 6px;
    padding: 7px 16px;
    font-weight: 800;
    font-size: 13px;
}
QPushButton[role="accent"]:hover {
    background-color: #1d4ed8;
}
QPushButton[role="accent"]:disabled {
    background-color: #93c5fd;
    border-color: #93c5fd;
    color: #ffffff;
}
QPushButton[role="danger"] {
    background-color: #dc2626;
    border: 1.5px solid #b91c1c;
    color: #ffffff;
    border-radius: 6px;
    padding: 7px 16px;
    font-weight: 800;
    font-size: 13px;
}
QPushButton[role="danger"]:hover {
    background-color: #b91c1c;
}
QPushButton[role="danger"]:disabled {
    background-color: #fca5a5;
    border-color: #fca5a5;
    color: #ffffff;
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
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QListWidget, QTableWidget {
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
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border-color: #2563eb;
    background-color: #ffffff;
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


class CookiesDialog(QDialog):
    def __init__(self, c_path: str, c_text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cookies (YouTube / TikTok / Facebook / Instagram)")
        self.resize(520, 380)
        lay = QVBoxLayout(self)

        hint = QLabel(
            "💡 <b>Mẹo YouTube:</b> Khi tải video/Shorts gặp lỗi <i>'Sign in to confirm you’re not a bot'</i>,<br>"
            "bạn cài extension <b>'Get cookies.txt LOCALLY'</b> trên trình duyệt (Chrome/Edge/Firefox),<br>"
            "vào youtube.com rồi xuất file <code>cookies.txt</code> và nạp vào đây."
        )
        hint.setStyleSheet("background: #eff6ff; color: #1e40af; border: 1px solid #bfdbfe; border-radius: 6px; padding: 8px;")
        lay.addWidget(hint)

        r = QHBoxLayout()
        self.ed_path = QLineEdit(c_path)
        self.ed_path.setPlaceholderText("Đường dẫn file cookies.txt...")
        b = QPushButton("Chọn file cookies.txt")
        b.clicked.connect(lambda: self._pick())
        r.addWidget(self.ed_path, 1)
        r.addWidget(b)
        lay.addLayout(r)
        lay.addWidget(QLabel("Hoặc dán nội dung Netscape cookies:"))
        self.ed_txt = QPlainTextEdit(c_text)
        self.ed_txt.setPlaceholderText("# Netscape HTTP Cookie File\n...")
        lay.addWidget(self.ed_txt, 1)
        ok = QPushButton("Lưu Cookies")
        ok.setProperty("role", "accent")
        ok.clicked.connect(self.accept)
        lay.addWidget(ok)

    def _pick(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Chọn cookies.txt", "", "Text (*.txt)")
        if f:
            self.ed_path.setText(f)


class ProxyDialog(QDialog):
    def __init__(self, proxies: list[str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Proxy (HTTP / SOCKS5)")
        self.resize(420, 260)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Mỗi dòng 1 proxy (http://user:pass@ip:port hoặc socks5://ip:port):"))
        self.ed_prox = QPlainTextEdit("\n".join(proxies))
        lay.addWidget(self.ed_prox, 1)
        ok = QPushButton("Lưu Proxy")
        ok.setProperty("role", "accent")
        ok.clicked.connect(self.accept)
        lay.addWidget(ok)


class DownloadWorker(QThread):
    log_sig = Signal(str)
    item_sig = Signal(str, str)
    counts_sig = Signal(int, int)
    done_sig = Signal(list)

    def __init__(self, urls: list[str], opts: DownloadOptions) -> None:
        super().__init__()
        self.urls = urls
        self.opts = opts
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        _, _, failed = run_download_batch(
            self.urls,
            self.opts,
            self.log_sig.emit,
            self.item_sig.emit,
            self.counts_sig.emit,
            self._cancel.is_set,
        )
        self.done_sig.emit(failed)


class ScrapeWorker(QThread):
    done_sig = Signal(list)
    err_sig = Signal(str)

    def __init__(self, url: str, limit: int, min_views: int) -> None:
        super().__init__()
        self.url, self.limit, self.min_views = url, limit, min_views

    def run(self) -> None:
        try:
            self.done_sig.emit(scrape_channel_videos(self.url, self.limit, self.min_views))
        except Exception as exc:
            self.err_sig.emit(str(exc))


class C2VDownloadWindow(QMainWindow):
    """Main window matching C2V DOWNLOAD 4-platform layout."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BETA TOOL — Tải video 4 nền tảng")
        self.resize(1180, 740)
        self.opts = DownloadOptions()
        self.worker: Optional[DownloadWorker] = None
        self.scrape_worker: Optional[ScrapeWorker] = None
        self.failed_urls: list[str] = []
        self.progress_items: dict[str, QListWidgetItem] = {}

        root_w = QWidget()
        self.setCentralWidget(root_w)
        main_h = QHBoxLayout(root_w)

        # Left Sidebar: 4 Platforms
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(160)
        s_lay = QVBoxLayout(side)
        self.plat_group = QButtonGroup(self)
        self.plat_group.setExclusive(True)
        for idx, plat in enumerate(("YouTube", "TikTok", "Facebook", "Instagram")):
            b = QPushButton(plat)
            b.setCheckable(True)
            b.setProperty("role", "nav")
            if idx == 0:
                b.setChecked(True)
            b.clicked.connect(lambda _=False, p=plat: self._set_platform(p))
            self.plat_group.addButton(b)
            s_lay.addWidget(b)
        s_lay.addStretch(1)
        main_h.addWidget(side)

        # Right Tabs
        self.tabs = QTabWidget()
        main_h.addWidget(self.tabs, 1)

        self._build_download_tab()
        self._build_channel_filter_tab()
        self._build_logs_tab()

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Thành công: 0 | Thất bại: 0")

    def _set_platform(self, plat: str) -> None:
        self.opts.platform = plat
        self.lbl_urls.setText(f"Danh sách URL video / kênh {plat} (mỗi dòng 1 link):")

    def _build_download_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Thư mục lưu:"))
        self.ed_out = QLineEdit(self.opts.output_dir)
        self.ed_out.setPlaceholderText("Chọn thư mục để lưu video...")
        r1.addWidget(self.ed_out, 1)
        b_out = QPushButton("📁 Chọn...")
        b_out.setProperty("role", "accent")
        b_out.clicked.connect(self._pick_out)
        r1.addWidget(b_out)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Chất lượng:"))
        self.cb_qual = QComboBox()
        self.cb_qual.addItems(["Best", "1080p", "720p", "480p", "360p", "Audio"])
        self.cb_qual.setCurrentText("720p")
        r2.addWidget(self.cb_qual)

        r2.addWidget(QLabel("Định dạng:"))
        self.cb_fmt = QComboBox()
        self.cb_fmt.addItems(["MP4", "MKV", "WEBM", "MP3"])
        r2.addWidget(self.cb_fmt)

        r2.addWidget(QLabel("Số luồng tải:"))
        self.sp_thr = QSpinBox()
        self.sp_thr.setRange(1, 16)
        self.sp_thr.setValue(3)
        r2.addWidget(self.sp_thr)

        self.chk_folder = QCheckBox("Tạo folder theo tên kênh")
        self.chk_folder.setChecked(True)
        r2.addWidget(self.chk_folder)

        self.chk_subs = QCheckBox("Tải kịch bản")
        r2.addWidget(self.chk_subs)
        self.cb_sub_fmt = QComboBox()
        self.cb_sub_fmt.addItems(["SRT", "VTT", "TXT"])
        r2.addWidget(self.cb_sub_fmt)

        b_ck = QPushButton("Cookies...")
        b_ck.setProperty("role", "accent")
        b_ck.clicked.connect(self._open_cookies)
        r2.addWidget(b_ck)

        b_px = QPushButton("Proxy...")
        b_px.setProperty("role", "accent")
        b_px.clicked.connect(self._open_proxy)
        r2.addWidget(b_px)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("Tải kênh:"))
        self.ch_mode_grp = QButtonGroup(self)
        self.rb_all = QRadioButton("Tất cả")
        self.rb_new = QRadioButton("Mới nhất")
        self.rb_old = QRadioButton("Cũ nhất")
        self.rb_new.setChecked(True)
        for rb in (self.rb_all, self.rb_new, self.rb_old):
            self.ch_mode_grp.addButton(rb)
            r3.addWidget(rb)
        r3.addWidget(QLabel("Số lượng:"))
        self.sp_ch_cnt = QSpinBox()
        self.sp_ch_cnt.setRange(1, 500)
        self.sp_ch_cnt.setValue(4)
        r3.addWidget(self.sp_ch_cnt)
        r3.addStretch(1)
        lay.addLayout(r3)

        self.lbl_urls = QLabel("Danh sách URL video / kênh YouTube (mỗi dòng 1 link):")
        lay.addWidget(self.lbl_urls)
        self.ed_urls = QPlainTextEdit()
        self.ed_urls.setPlaceholderText("Nhập URL video/kênh, mỗi dòng 1 link...")
        lay.addWidget(self.ed_urls, 1)

        r4 = QHBoxLayout()
        self.btn_start = QPushButton("Bắt đầu tải")
        self.btn_start.setProperty("role", "accent")
        self.btn_start.clicked.connect(self._start_dl)
        r4.addWidget(self.btn_start)

        self.btn_stop = QPushButton("Dừng tất cả")
        self.btn_stop.setProperty("role", "danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda: self.worker and self.worker.cancel())
        r4.addWidget(self.btn_stop)

        b_clr = QPushButton("Xóa logs")
        b_clr.clicked.connect(lambda: (self.list_prog.clear(), self.log_box.clear()))
        r4.addWidget(b_clr)

        b_err = QPushButton("Copy link lỗi")
        b_err.clicked.connect(self._copy_failed)
        r4.addWidget(b_err)
        r4.addStretch(1)
        lay.addLayout(r4)

        lay.addWidget(QLabel("Tiến độ:"))
        self.list_prog = QListWidget()
        lay.addWidget(self.list_prog, 1)

        self.tabs.addTab(tab, "TẢI VIDEO")

    def _build_channel_filter_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        r = QHBoxLayout()
        r.addWidget(QLabel("Link kênh:"))
        self.ed_ch_url = QLineEdit()
        self.ed_ch_url.setPlaceholderText("https://www.youtube.com/@handle hoặc link kênh TikTok/IG/FB")
        r.addWidget(self.ed_ch_url, 1)
        r.addWidget(QLabel("Số video quét:"))
        self.sp_scan_lim = QSpinBox()
        self.sp_scan_lim.setRange(5, 500)
        self.sp_scan_lim.setValue(30)
        r.addWidget(self.sp_scan_lim)
        r.addWidget(QLabel("View ≥:"))
        self.sp_min_views = QSpinBox()
        self.sp_min_views.setRange(0, 100_000_000)
        r.addWidget(self.sp_min_views)
        self.btn_scrape = QPushButton("Lọc kênh")
        self.btn_scrape.setProperty("role", "accent")
        self.btn_scrape.clicked.connect(self._start_scrape)
        r.addWidget(self.btn_scrape)
        lay.addLayout(r)

        self.tbl_ch = QTableWidget(0, 4)
        self.tbl_ch.setHorizontalHeaderLabels(["Chọn", "Tiêu đề", "Lượt xem", "URL"])
        self.tbl_ch.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.tbl_ch, 1)

        b_row = QHBoxLayout()
        b_send = QPushButton("Gửi link đã chọn sang TẢI VIDEO")
        b_send.setProperty("role", "accent")
        b_send.clicked.connect(self._send_selected_to_dl)
        b_row.addWidget(b_send)
        b_copy = QPushButton("Copy link đã chọn")
        b_copy.clicked.connect(self._copy_selected_ch)
        b_row.addWidget(b_copy)
        b_row.addStretch(1)
        lay.addLayout(b_row)
        self.tabs.addTab(tab, "LỌC KÊNH")

    def _build_logs_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        lay.addWidget(self.log_box)
        self.tabs.addTab(tab, "LOGS")

    def _pick_out(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu")
        if d:
            self.ed_out.setText(d)

    def _open_cookies(self) -> None:
        dlg = CookiesDialog(self.opts.cookies_path, self.opts.cookies_text, self)
        if dlg.exec():
            self.opts.cookies_path = dlg.ed_path.text().strip()
            self.opts.cookies_text = dlg.ed_txt.toPlainText()

    def _open_proxy(self) -> None:
        dlg = ProxyDialog(self.opts.proxies, self)
        if dlg.exec():
            self.opts.proxies = [x.strip() for x in dlg.ed_prox.toPlainText().splitlines() if x.strip()]

    def _start_dl(self) -> None:
        urls = [u.strip() for u in self.ed_urls.toPlainText().splitlines() if u.strip()]
        if not urls:
            QMessageBox.warning(self, "Trống", "Dán ít nhất 1 URL video hoặc kênh.")
            return
        self.opts.output_dir = self.ed_out.text().strip() or str(ROOT / "downloads")
        self.opts.quality = self.cb_qual.currentText()
        self.opts.fmt = self.cb_fmt.currentText()
        self.opts.threads = self.sp_thr.value()
        self.opts.folder_by_channel = self.chk_folder.isChecked()
        self.opts.download_subs = self.chk_subs.isChecked()
        self.opts.sub_format = self.cb_sub_fmt.currentText()
        self.opts.channel_limit = self.sp_ch_cnt.value()
        for rb in self.ch_mode_grp.buttons():
            if rb.isChecked():
                self.opts.channel_mode = rb.text()
                break

        self.progress_items.clear()
        self.list_prog.clear()
        self.failed_urls.clear()
        for u in urls:
            it = QListWidgetItem(f"{u} — Đang chờ...")
            self.list_prog.addItem(it)
            self.progress_items[u] = it

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.status_bar.showMessage("Thành công: 0 | Thất bại: 0")

        self.worker = DownloadWorker(urls, self.opts)
        self.worker.log_sig.connect(self.log_box.appendPlainText)
        self.worker.item_sig.connect(self._upd_item)
        self.worker.counts_sig.connect(lambda ok, err: self.status_bar.showMessage(f"Thành công: {ok} | Thất bại: {err}"))
        self.worker.done_sig.connect(self._done_dl)
        self.worker.start()

    def _upd_item(self, u: str, msg: str) -> None:
        it = self.progress_items.get(u)
        if it:
            it.setText(f"{u} — {msg}")

    def _done_dl(self, failed: list) -> None:
        self.failed_urls = failed
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    def _copy_failed(self) -> None:
        if self.failed_urls:
            QApplication.clipboard().setText("\n".join(self.failed_urls))
            QMessageBox.information(self, "Đã copy", f"Đã copy {len(self.failed_urls)} link lỗi.")

    def _start_scrape(self) -> None:
        u = self.ed_ch_url.text().strip()
        if not u:
            return
        self.btn_scrape.setEnabled(False)
        self.scrape_worker = ScrapeWorker(u, self.sp_scan_lim.value(), self.sp_min_views.value())
        self.scrape_worker.done_sig.connect(self._show_scraped)
        self.scrape_worker.err_sig.connect(lambda e: (self.btn_scrape.setEnabled(True), QMessageBox.critical(self, "Lỗi", e)))
        self.scrape_worker.start()

    def _show_scraped(self, rows: list[dict]) -> None:
        self.btn_scrape.setEnabled(True)
        self.tbl_ch.setRowCount(0)
        for row in rows:
            r = self.tbl_ch.rowCount()
            self.tbl_ch.insertRow(r)
            chk = QTableWidgetItem()
            chk.setCheckState(Qt.CheckState.Checked)
            self.tbl_ch.setItem(r, 0, chk)
            self.tbl_ch.setItem(r, 1, QTableWidgetItem(row["title"]))
            self.tbl_ch.setItem(r, 2, QTableWidgetItem(f"{row['views']:,}"))
            self.tbl_ch.setItem(r, 3, QTableWidgetItem(row["url"]))

    def _checked_ch_urls(self) -> list[str]:
        urls: list[str] = []
        for r in range(self.tbl_ch.rowCount()):
            if self.tbl_ch.item(r, 0).checkState() == Qt.CheckState.Checked:
                urls.append(self.tbl_ch.item(r, 3).text())
        return urls

    def _send_selected_to_dl(self) -> None:
        urls = self._checked_ch_urls()
        if urls:
            cur = self.ed_urls.toPlainText().strip()
            self.ed_urls.setPlainText((cur + "\n" if cur else "") + "\n".join(urls))
            self.tabs.setCurrentIndex(0)

    def _copy_selected_ch(self) -> None:
        urls = self._checked_ch_urls()
        if urls:
            QApplication.clipboard().setText("\n".join(urls))


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = C2VDownloadWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

