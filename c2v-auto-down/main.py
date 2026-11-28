"""C2V AUTO DOWN — YouTube Monitor + Auto Download + Auto Render + Telegram (PySide6)."""

from __future__ import annotations

import datetime
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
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
    QProgressBar,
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

from core.pipeline import (
    AutoDownConfig,
    ChannelEntry,
    download_and_render_video,
    fetch_channel_uploads,
    resolve_channel,
    send_telegram_alert,
)

DATA_PATH = ROOT / "c2v_auto_down.json"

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
QProgressBar {
    background-color: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    text-align: center;
    height: 18px;
    color: #0f172a;
    font-weight: 700;
    font-size: 12px;
}
QProgressBar::chunk {
    background-color: #16a34a;
    border-radius: 5px;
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


class ApiDialog(QDialog):
    def __init__(self, cfg: AutoDownConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cấu hình API (YouTube & Telegram)")
        form = QFormLayout(self)
        self.ed_keys = QPlainTextEdit("\n".join(cfg.youtube_api_keys))
        self.ed_tok = QLineEdit(cfg.telegram_bot_token)
        self.ed_cid = QLineEdit(cfg.telegram_chat_id)
        form.addRow("YouTube API Keys (tùy chọn):", self.ed_keys)
        form.addRow("Telegram Bot Token:", self.ed_tok)
        form.addRow("Telegram Chat ID:", self.ed_cid)
        b = QPushButton("Lưu")
        b.clicked.connect(self.accept)
        form.addRow(b)

    def apply(self, cfg: AutoDownConfig) -> None:
        cfg.youtube_api_keys = [k.strip() for k in self.ed_keys.toPlainText().splitlines() if k.strip()]
        cfg.telegram_bot_token = self.ed_tok.text().strip()
        cfg.telegram_chat_id = self.ed_cid.text().strip()


class CookiesDialog(QDialog):
    def __init__(self, cfg: AutoDownConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cấu hình Cookies (Netscape)")
        lay = QVBoxLayout(self)
        r = QHBoxLayout()
        self.ed_path = QLineEdit(cfg.cookies_path)
        b_pick = QPushButton("Chọn file cookies.txt")
        b_pick.clicked.connect(self._pick)
        r.addWidget(self.ed_path, 1)
        r.addWidget(b_pick)
        lay.addLayout(r)
        lay.addWidget(QLabel("Hoặc dán nội dung Netscape cookies:"))
        self.ed_txt = QPlainTextEdit(cfg.cookies_text)
        lay.addWidget(self.ed_txt, 1)
        b = QPushButton("Lưu Cookies")
        b.clicked.connect(self.accept)
        lay.addWidget(b)

    def _pick(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Chọn cookies.txt", "", "Text (*.txt)")
        if f:
            self.ed_path.setText(f)

    def apply(self, cfg: AutoDownConfig) -> None:
        cfg.cookies_path = self.ed_path.text().strip()
        cfg.cookies_text = self.ed_txt.toPlainText()


class ProxyDialog(QDialog):
    def __init__(self, cfg: AutoDownConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cấu hình Proxy (HTTP / SOCKS5)")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Mỗi dòng 1 proxy (vd: http://user:pass@127.0.0.1:40001 hoặc socks5://127.0.0.1:30001):"))
        self.ed_prox = QPlainTextEdit("\n".join(cfg.global_proxies))
        lay.addWidget(self.ed_prox, 1)
        b = QPushButton("Lưu Proxy")
        b.clicked.connect(self.accept)
        lay.addWidget(b)

    def apply(self, cfg: AutoDownConfig) -> None:
        cfg.global_proxies = [p.strip() for p in self.ed_prox.toPlainText().splitlines() if p.strip()]


class AdvancedRenderDialog(QDialog):
    def __init__(self, cfg: AutoDownConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nâng cao (Auto Render)")
        form = QFormLayout(self)
        self.sp_part = QSpinBox()
        self.sp_part.setRange(10, 3600)
        self.sp_part.setValue(cfg.part_duration_sec)
        self.cb_fmt = QComboBox()
        self.cb_fmt.addItems(["9:16", "16:9", "Gốc"])
        self.cb_fmt.setCurrentText(cfg.output_format)
        self.sp_spd = QDoubleSpinBox()
        self.sp_spd.setRange(0.5, 2.5)
        self.sp_spd.setValue(cfg.speed)
        self.chk_del = QCheckBox("Xóa video gốc sau khi render")
        self.chk_del.setChecked(cfg.delete_raw_after_render)
        form.addRow("Thời lượng mỗi Part (giây):", self.sp_part)
        form.addRow("Định dạng render:", self.cb_fmt)
        form.addRow("Tốc độ:", self.sp_spd)
        form.addRow(self.chk_del)
        b = QPushButton("Lưu")
        b.clicked.connect(self.accept)
        form.addRow(b)

    def apply(self, cfg: AutoDownConfig) -> None:
        cfg.part_duration_sec = self.sp_part.value()
        cfg.output_format = self.cb_fmt.currentText()
        cfg.speed = self.sp_spd.value()
        cfg.delete_raw_after_render = self.chk_del.isChecked()


class QueueItemCard(QWidget):
    """Queue card matching C2V AUTO DOWN item progress display."""

    def __init__(self, channel_name: str, url: str) -> None:
        super().__init__()
        self.setStyleSheet("background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 4px;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        self.lbl_title = QLabel(f"📺 {channel_name}")
        self.lbl_title.setStyleSheet("font-weight: 800; color: #0f172a; font-size: 13px; border: none;")
        self.lbl_msg = QLabel(f"Đang chờ: {url}")
        self.lbl_msg.setStyleSheet("color: #1e293b; font-weight: 600; font-size: 12px; border: none;")
        self.bar = QProgressBar()
        self.bar.setStyleSheet("QProgressBar { background: #e2e8f0; border: none; border-radius: 4px; height: 12px; text-align: center; } QProgressBar::chunk { background: #16a34a; border-radius: 4px; }")
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_msg)
        lay.addWidget(self.bar)

    def update_state(self, pct: int, msg: str) -> None:
        self.bar.setValue(pct)
        self.lbl_msg.setText(msg)


class AutoDownWorker(QThread):
    log_sig = Signal(str)
    queue_add_sig = Signal(str, str, str)
    queue_upd_sig = Signal(str, int, str)
    stopped_sig = Signal()

    def __init__(self, cfg: AutoDownConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        active = [c for c in self.cfg.channels if not c.paused]
        api_key = self.cfg.youtube_api_keys[0] if self.cfg.youtube_api_keys else ""
        self.log_sig.emit(f"🔍 Bắt đầu kiểm tra {len(active)} kênh...")

        while not self._stop.is_set():
            pending_jobs: list[tuple[ChannelEntry, dict]] = []
            for idx, ch in enumerate(active, start=1):
                if self._stop.is_set():
                    break
                try:
                    self.log_sig.emit(f"🔍 [{idx}/{len(active)}] Kiểm tra kênh: {ch.channel_id}")
                    vids = fetch_channel_uploads(ch, api_key)
                    for v in vids:
                        vid_id = v["video_id"]
                        if vid_id in self.cfg.seen_videos:
                            continue
                        dur = int(v.get("duration") or 0)
                        if "> 3 phút" in self.cfg.duration_filter and 0 < dur <= 180:
                            continue
                        if "Chỉ short" in self.cfg.duration_filter and dur > 60:
                            continue
                        self.cfg.seen_videos[vid_id] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                        pending_jobs.append((ch, v))
                except Exception as exc:
                    self.log_sig.emit(f"⚠️ Lỗi quét {ch.channel_id}: {exc}")

            if pending_jobs:
                with ThreadPoolExecutor(max_workers=max(1, self.cfg.worker_threads)) as pool:
                    futs = []
                    for ch, v in pending_jobs:
                        vid_id = v["video_id"]
                        url = f"https://www.youtube.com/watch?v={vid_id}"
                        self.queue_add_sig.emit(vid_id, v["channel_name"], url)
                        futs.append(
                            pool.submit(
                                self._process_one,
                                ch,
                                v,
                            )
                        )
                    for fut in futs:
                        try:
                            fut.result()
                        except Exception as exc:
                            self.log_sig.emit(f"❌ {exc}")

            self.cfg.save(DATA_PATH)
            for _ in range(max(1, self.cfg.scan_interval_sec)):
                if self._stop.is_set():
                    break
                time.sleep(1.0)
        self.stopped_sig.emit()

    def _process_one(self, ch: ChannelEntry, v: dict) -> None:
        vid_id = v["video_id"]
        url = f"https://www.youtube.com/watch?v={vid_id}"
        parts = download_and_render_video(
            v,
            ch,
            self.cfg,
            self.log_sig.emit,
            lambda pct, msg: self.queue_upd_sig.emit(vid_id, pct, msg),
            self._stop.is_set,
        )
        send_telegram_alert(self.cfg, v["channel_name"], url, v["title"], len(parts))
        self.queue_upd_sig.emit(vid_id, 100, f"✅ Hoàn tất & đã báo Telegram ({len(parts)} part): {url}")


class C2VAutoDownWindow(QMainWindow):
    """Main window matching C2V AUTO DOWN layout."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BETA TOOL — Theo dõi, Tự tải & Render Video (v4.2)")
        self.resize(1300, 780)
        self.cfg = AutoDownConfig.load(DATA_PATH)
        self.worker: Optional[AutoDownWorker] = None
        self.cards: dict[str, QueueItemCard] = {}

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(splitter)

        # Left pane
        left = QWidget()
        l_lay = QVBoxLayout(left)
        s_row = QHBoxLayout()
        s_row.addWidget(QLabel("🔍 Tìm kiếm:"))
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Nhập từ khóa để lọc kênh hoặc tên hiển thị...")
        self.ed_search.textChanged.connect(self._filter_table)
        s_row.addWidget(self.ed_search, 1)
        l_lay.addLayout(s_row)

        self.tbl = QTableWidget(0, 5)
        self.tbl.setHorizontalHeaderLabels(["STT", "Kênh đang theo dõi", "Tên hiển thị", "Proxy", "Trạng thái"])
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tbl.customContextMenuRequested.connect(self._table_menu)
        l_lay.addWidget(self.tbl, 2)

        self.ed_paste = QPlainTextEdit()
        self.ed_paste.setPlaceholderText("Dán link kênh YouTube hoặc Channel ID (UC...)\nMỗi dòng một kênh")
        self.ed_paste.setMaximumHeight(100)
        l_lay.addWidget(self.ed_paste)

        l_btns = QHBoxLayout()
        for label, cb in (("Thêm kênh", self._add_channels), ("Refresh", self._refresh_table), ("Xóa đã chọn", self._del_sel)):
            b = QPushButton(label)
            b.clicked.connect(cb)
            l_btns.addWidget(b)
        l_lay.addLayout(l_btns)
        splitter.addWidget(left)

        # Right pane
        right = QWidget()
        r_lay = QVBoxLayout(right)

        top_r = QHBoxLayout()
        for label, cb in (
            ("Cấu hình API", self._open_api),
            ("Hủy xử lý", self._stop_worker),
            ("Cookies", self._open_cookies),
            ("Proxy", self._open_proxy),
        ):
            b = QPushButton(label)
            b.clicked.connect(cb)
            top_r.addWidget(b)
        top_r.addStretch(1)
        r_lay.addLayout(top_r)

        dl_r = QHBoxLayout()
        dl_r.addWidget(QLabel("Thư mục tải video:"))
        self.ed_dl = QLineEdit(self.cfg.download_dir)
        dl_r.addWidget(self.ed_dl, 1)
        b_dl = QPushButton("Chọn...")
        b_dl.clicked.connect(lambda: self._pick_dir(self.ed_dl))
        dl_r.addWidget(b_dl)
        r_lay.addLayout(dl_r)

        rn_r = QHBoxLayout()
        rn_r.addWidget(QLabel("Thư mục render:"))
        self.ed_rn = QLineEdit(self.cfg.render_dir)
        rn_r.addWidget(self.ed_rn, 1)
        b_rn = QPushButton("Chọn...")
        b_rn.clicked.connect(lambda: self._pick_dir(self.ed_rn))
        rn_r.addWidget(b_rn)
        r_lay.addLayout(rn_r)

        r_lay.addWidget(QLabel("📋 Trạng thái Logs:"))
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setStyleSheet("border: 1.5px solid #cbd5e1; border-left: 4px solid #10b981; border-radius: 6px; background: #ffffff; color: #0f172a; font-family: 'Cascadia Code', Consolas, monospace; font-size: 12px; font-weight: 600; padding: 6px;")
        self.log_box.setMaximumHeight(160)
        r_lay.addWidget(self.log_box)

        opt1 = QHBoxLayout()
        opt1.addWidget(QLabel("Nghỉ quét (giây):"))
        self.sp_int = QSpinBox()
        self.sp_int.setRange(3, 3600)
        self.sp_int.setValue(self.cfg.scan_interval_sec)
        opt1.addWidget(self.sp_int)
        opt1.addWidget(QLabel("Video trong (phút):"))
        self.sp_look = QSpinBox()
        self.sp_look.setRange(1, 10080)
        self.sp_look.setValue(self.cfg.lookback_minutes)
        opt1.addWidget(self.sp_look)
        opt1.addWidget(QLabel("Luồng tải/render:"))
        self.sp_thr = QSpinBox()
        self.sp_thr.setRange(1, 12)
        self.sp_thr.setValue(self.cfg.worker_threads)
        opt1.addWidget(self.sp_thr)
        r_lay.addLayout(opt1)

        opt2 = QHBoxLayout()
        opt2.addWidget(QLabel("Lọc thời lượng:"))
        self.cb_dur = QComboBox()
        self.cb_dur.addItems(["Chỉ video dài (> 3 phút)", "Cả short và dài", "Chỉ short (<= 60s)"])
        self.cb_dur.setCurrentText(self.cfg.duration_filter)
        opt2.addWidget(self.cb_dur, 1)
        opt2.addWidget(QLabel("Bỏ qua (phút):"))
        self.sp_cool = QSpinBox()
        self.sp_cool.setRange(1, 10080)
        self.sp_cool.setValue(self.cfg.cooldown_minutes)
        opt2.addWidget(self.sp_cool)
        r_lay.addLayout(opt2)

        r_lay.addWidget(QLabel("Hàng chờ tải / render:"))
        self.queue_list = QListWidget()
        r_lay.addWidget(self.queue_list, 1)

        bot = QHBoxLayout()
        bot.addStretch(1)
        self.btn_start = QPushButton("Bắt đầu")
        self.btn_start.setStyleSheet("background-color: #16a34a; border: 1px solid #15803d; color: #ffffff; font-weight: 700; padding: 7px 20px; border-radius: 6px;")
        self.btn_start.clicked.connect(self._start_worker)
        bot.addWidget(self.btn_start)

        self.btn_stop = QPushButton("Dừng")
        self.btn_stop.setStyleSheet("background-color: #dc2626; border: 1px solid #b91c1c; color: #ffffff; font-weight: 700; padding: 7px 20px; border-radius: 6px;")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_worker)
        bot.addWidget(self.btn_stop)

        b_save = QPushButton("⚙ Cấu hình")
        b_save.clicked.connect(self._save_cfg)
        bot.addWidget(b_save)
        b_adv = QPushButton("Nâng cao")
        b_adv.clicked.connect(self._open_adv)
        bot.addWidget(b_adv)
        bot.addWidget(QLabel("Phiên bản 4.2"))
        r_lay.addLayout(bot)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        self._refresh_table()

    def _pick_dir(self, ed: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục")
        if d:
            ed.setText(d)

    def _refresh_table(self) -> None:
        self.tbl.setRowCount(0)
        for i, ch in enumerate(self.cfg.channels, start=1):
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            self.tbl.setItem(r, 0, QTableWidgetItem(str(i)))
            self.tbl.setItem(r, 1, QTableWidgetItem(ch.channel_id))
            self.tbl.setItem(r, 2, QTableWidgetItem(ch.display_name or "—"))
            self.tbl.setItem(r, 3, QTableWidgetItem(ch.proxy or "—"))
            self.tbl.setItem(r, 4, QTableWidgetItem("🚫 Không quét" if ch.paused else "✅ Đang theo dõi"))
        self._filter_table(self.ed_search.text())

    def _filter_table(self, txt: str) -> None:
        n = txt.strip().lower()
        for r in range(self.tbl.rowCount()):
            s = f"{self.tbl.item(r, 1).text()} {self.tbl.item(r, 2).text()}".lower()
            self.tbl.setRowHidden(r, bool(n and n not in s))

    def _add_channels(self) -> None:
        lines = [ln.strip() for ln in self.ed_paste.toPlainText().splitlines() if ln.strip()]
        seen = {c.channel_id for c in self.cfg.channels}
        added = 0
        for ln in lines:
            try:
                cid, alias = resolve_channel(ln)
                if cid not in seen:
                    self.cfg.channels.append(ChannelEntry(channel_id=cid, display_name=alias))
                    seen.add(cid)
                    added += 1
            except Exception as exc:
                self.log_box.appendPlainText(f"⚠️ {ln}: {exc}")
        self.ed_paste.clear()
        self.cfg.save(DATA_PATH)
        self._refresh_table()
        self.log_box.appendPlainText(f"✅ Đã thêm {added} kênh.")

    def _del_sel(self) -> None:
        for r in sorted({idx.row() for idx in self.tbl.selectedIndexes()}, reverse=True):
            if 0 <= r < len(self.cfg.channels):
                self.cfg.channels.pop(r)
        self.cfg.save(DATA_PATH)
        self._refresh_table()

    def _table_menu(self, pos) -> None:
        r = self.tbl.rowAt(pos.y())
        if r < 0 or r >= len(self.cfg.channels):
            return
        ch = self.cfg.channels[r]
        m = QMenu(self)
        a_tog = m.addAction("Bật lại quét" if ch.paused else "Tạm dừng quét")
        chosen = m.exec(self.tbl.viewport().mapToGlobal(pos))
        if chosen == a_tog:
            ch.paused = not ch.paused
            self.cfg.save(DATA_PATH)
            self._refresh_table()

    def _open_api(self) -> None:
        dlg = ApiDialog(self.cfg, self)
        if dlg.exec():
            dlg.apply(self.cfg)
            self.cfg.save(DATA_PATH)

    def _open_cookies(self) -> None:
        dlg = CookiesDialog(self.cfg, self)
        if dlg.exec():
            dlg.apply(self.cfg)
            self.cfg.save(DATA_PATH)

    def _open_proxy(self) -> None:
        dlg = ProxyDialog(self.cfg, self)
        if dlg.exec():
            dlg.apply(self.cfg)
            self.cfg.save(DATA_PATH)

    def _open_adv(self) -> None:
        dlg = AdvancedRenderDialog(self.cfg, self)
        if dlg.exec():
            dlg.apply(self.cfg)
            self.cfg.save(DATA_PATH)

    def _save_cfg(self) -> None:
        self.cfg.download_dir = self.ed_dl.text().strip()
        self.cfg.render_dir = self.ed_rn.text().strip()
        self.cfg.scan_interval_sec = self.sp_int.value()
        self.cfg.lookback_minutes = self.sp_look.value()
        self.cfg.worker_threads = self.sp_thr.value()
        self.cfg.duration_filter = self.cb_dur.currentText()
        self.cfg.cooldown_minutes = self.sp_cool.value()
        self.cfg.save(DATA_PATH)
        self.log_box.appendPlainText("✅ Đã lưu cấu hình.")

    def _add_card(self, vid_id: str, ch_name: str, url: str) -> None:
        card = QueueItemCard(ch_name, url)
        it = QListWidgetItem(self.queue_list)
        it.setSizeHint(card.sizeHint())
        self.queue_list.insertItem(0, it)
        self.queue_list.setItemWidget(it, card)
        self.cards[vid_id] = card

    def _update_card(self, vid_id: str, pct: int, msg: str) -> None:
        card = self.cards.get(vid_id)
        if card:
            card.update_state(pct, msg)

    def _start_worker(self) -> None:
        self._save_cfg()
        if not [c for c in self.cfg.channels if not c.paused]:
            QMessageBox.warning(self, "Chưa có kênh", "Hãy thêm ít nhất 1 kênh đang hoạt động.")
            return
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.worker = AutoDownWorker(self.cfg)
        self.worker.log_sig.connect(self.log_box.appendPlainText)
        self.worker.queue_add_sig.connect(self._add_card)
        self.worker.queue_upd_sig.connect(self._update_card)
        self.worker.stopped_sig.connect(lambda: (self.btn_start.setEnabled(True), self.btn_stop.setEnabled(False)))
        self.worker.start()

    def _stop_worker(self) -> None:
        if self.worker:
            self.worker.stop()


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = C2VAutoDownWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

