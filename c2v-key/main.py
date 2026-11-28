"""C2V KEY — YouTube Niche & Channel Research Tool (PySide6)."""

from __future__ import annotations

import json
import os
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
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

from core.youtube_client import (
    ChannelAnalysis,
    ChannelRecord,
    analyze_channel,
    export_channels_csv,
    import_channels_csv,
    search_channels_by_keywords,
)
from ui_theme import C2V_KEY_STYLE

CONFIG_PATH = ROOT / "c2v_key_config.json"


class SearchWorker(QThread):
    log_sig = Signal(str)
    batch_sig = Signal(list)
    done_sig = Signal()
    err_sig = Signal(str)

    def __init__(self, fn) -> None:
        super().__init__()
        self._fn = fn
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            self._fn(self.log_sig.emit, self.batch_sig.emit, self._cancel.is_set)
            self.done_sig.emit()
        except Exception as exc:
            self.err_sig.emit(str(exc))


class AnalyzeWorker(QThread):
    done_sig = Signal(object)
    err_sig = Signal(str)

    def __init__(self, keys: list[str], target: str, recent_n: int) -> None:
        super().__init__()
        self.keys = keys
        self.target = target
        self.recent_n = recent_n

    def run(self) -> None:
        try:
            res = analyze_channel(self.keys, self.target, self.recent_n)
            self.done_sig.emit(res)
        except Exception as exc:
            self.err_sig.emit(str(exc))


class ApiKeysDialog(QDialog):
    """Manage multi-line YouTube Data API v3 keys."""

    def __init__(self, keys: list[str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Quản lý API keys (YouTube Data API v3)")
        self.resize(480, 320)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Mỗi dòng 1 YouTube Data API v3 key (tự động đổi key khi hết quota):"))
        self.ed_keys = QPlainTextEdit("\n".join(keys))
        lay.addWidget(self.ed_keys, 1)
        btn = QPushButton("Lưu API Keys")
        btn.clicked.connect(self.accept)
        lay.addWidget(btn)

    def keys(self) -> list[str]:
        return [k.strip() for k in self.ed_keys.toPlainText().splitlines() if k.strip()]


class NumericItem(QTableWidgetItem):
    """Table item sorting numerically instead of lexicographically."""

    def __init__(self, display: str, num: float) -> None:
        super().__init__(display)
        self._num = num

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, NumericItem):
            return self._num < other._num
        return super().__lt__(other)


class C2VKeyWindow(QMainWindow):
    """Main window with Tab Tìm kênh & Tab Phân tích kênh."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BETA TOOL — Nghiên cứu kênh & từ khóa YouTube")
        self.resize(1280, 800)
        self.api_keys: list[str] = self._load_keys()
        self.channels: list[ChannelRecord] = []
        self.search_worker: Optional[SearchWorker] = None
        self.analyze_worker: Optional[AnalyzeWorker] = None

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self._build_search_tab()
        self._build_analyze_tab()

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage(f"API Keys đã lưu: {len(self.api_keys)} | Phiên bản 2.1")

    @staticmethod
    def _read_env_key(name: str) -> str:
        val = os.environ.get(name, "").strip()
        if val:
            return val
        if os.name == "nt":
            try:
                import winreg

                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                    return str(winreg.QueryValueEx(k, name)[0]).strip()
            except OSError:
                return ""
        return ""

    def _load_keys(self) -> list[str]:
        keys: list[str] = []
        if CONFIG_PATH.exists():
            try:
                keys = list(json.loads(CONFIG_PATH.read_text(encoding="utf-8")).get("api_keys", []))
            except Exception:
                keys = []
        if not keys:
            env_k = self._read_env_key("YOUTUBE_API_KEY")
            if env_k:
                keys = [k.strip() for k in env_k.split(",") if k.strip()]
        return keys

    def _save_keys(self) -> None:
        CONFIG_PATH.write_text(json.dumps({"api_keys": self.api_keys}, indent=2), encoding="utf-8")

    def _manage_keys(self) -> None:
        dlg = ApiKeysDialog(self.api_keys, self)
        if dlg.exec():
            self.api_keys = dlg.keys()
            self._save_keys()
            self.status_bar.showMessage(f"Đã lưu {len(self.api_keys)} API Key | Phiên bản 2.1")

    # ---------------- TAB 1: TÌM KÊNH ----------------
    def _build_search_tab(self) -> None:
        tab = QWidget()
        splitter = QSplitter(Qt.Orientation.Horizontal, tab)
        outer = QVBoxLayout(tab)
        outer.addWidget(splitter)

        # Left controls
        left = QWidget()
        left.setMaximumWidth(380)
        l_lay = QVBoxLayout(left)
        form = QFormLayout()

        btn_keys = QPushButton("Quản lý API keys")
        btn_keys.clicked.connect(self._manage_keys)
        form.addRow("API Keys (mỗi dòng 1 key):", btn_keys)

        self.ed_region = QComboBox()
        self.ed_region.setEditable(True)
        self.ed_region.addItems(["", "US", "JP", "GB", "VN", "KR", "DE", "FR", "BR"])
        form.addRow("Khu vực (US,GB,JP... | rỗng = global):", self.ed_region)

        self.ed_keywords = QPlainTextEdit()
        self.ed_keywords.setPlaceholderText("2ch\nscary stories\nfishing")
        self.ed_keywords.setMaximumHeight(90)
        form.addRow("Từ khóa:", self.ed_keywords)

        self.sp_max = QSpinBox()
        self.sp_max.setRange(10, 5000)
        self.sp_max.setValue(200)
        form.addRow("Kết quả tối đa / từ khóa:", self.sp_max)

        self.cb_days = QComboBox()
        self.cb_days.addItems(["7", "30", "90", "365"])
        self.cb_days.setCurrentText("30")
        form.addRow("Video đăng trong (ngày):", self.cb_days)

        self.btn_adv = QPushButton("⚙ Tính năng nâng cao")
        self.btn_adv.setCheckable(True)
        self.btn_adv.toggled.connect(self._toggle_advanced)
        form.addRow(self.btn_adv)
        l_lay.addLayout(form)

        self.adv_panel = QWidget()
        adv_form = QFormLayout(self.adv_panel)
        self.sp_min_subs = QSpinBox()
        self.sp_min_subs.setRange(0, 500_000_000)
        self.sp_max_subs = QSpinBox()
        self.sp_max_subs.setRange(0, 500_000_000)
        self.sp_min_age = QSpinBox()
        self.sp_min_age.setRange(0, 10000)
        self.sp_max_age = QSpinBox()
        self.sp_max_age.setRange(0, 10000)
        adv_form.addRow("Sub tối thiểu:", self.sp_min_subs)
        adv_form.addRow("Sub tối đa (0=∞):", self.sp_max_subs)
        adv_form.addRow("Tuổi kênh tối thiểu (ngày):", self.sp_min_age)
        adv_form.addRow("Tuổi kênh tối đa (0=∞):", self.sp_max_age)
        self.adv_panel.setVisible(False)
        l_lay.addWidget(self.adv_panel)

        btn_row = QHBoxLayout()
        self.btn_find = QPushButton("Bắt đầu tìm")
        self.btn_find.setProperty("variant", "primary")
        self.btn_find.clicked.connect(self._start_search)
        btn_row.addWidget(self.btn_find)
        self.btn_stop = QPushButton("Dừng")
        self.btn_stop.setProperty("variant", "danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_search)
        btn_row.addWidget(self.btn_stop)
        l_lay.addLayout(btn_row)
        l_lay.addStretch(1)
        splitter.addWidget(left)

        # Right table + export + log
        right = QWidget()
        r_lay = QVBoxLayout(right)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Lọc:"))
        self.ed_filter = QLineEdit()
        self.ed_filter.setPlaceholderText("Lọc nhanh (theo bất kỳ cột nào)...")
        self.ed_filter.textChanged.connect(self._apply_filter)
        filter_row.addWidget(self.ed_filter, 1)
        r_lay.addLayout(filter_row)

        self.tbl_channels = QTableWidget(0, 9)
        self.tbl_channels.setHorizontalHeaderLabels(
            ["#", "Tên Kênh", "Mã kênh", "Quốc gia", "Ngày tạo", "Tuổi kênh (ngày)", "Người đăng ký", "Tổng lượt xem", "Tổng video"]
        )
        self.tbl_channels.setSortingEnabled(True)
        self.tbl_channels.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_channels.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tbl_channels.customContextMenuRequested.connect(self._channel_context_menu)
        r_lay.addWidget(self.tbl_channels, 3)

        csv_row = QHBoxLayout()
        btn_imp = QPushButton("Import CSV")
        btn_imp.clicked.connect(self._import_csv)
        csv_row.addWidget(btn_imp)
        btn_exp = QPushButton("Export CSV / Excel")
        btn_exp.clicked.connect(self._export_csv)
        csv_row.addWidget(btn_exp)
        r_lay.addLayout(csv_row)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(130)
        r_lay.addWidget(self.log_box)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 3)

        self.tabs.addTab(tab, "Tìm kênh")

    def _toggle_advanced(self, checked: bool) -> None:
        self.adv_panel.setVisible(checked)

    def _start_search(self) -> None:
        kws = [k.strip() for k in self.ed_keywords.toPlainText().splitlines() if k.strip()]
        if not kws:
            QMessageBox.warning(self, "Thiếu từ khóa", "Nhập ít nhất 1 từ khóa.")
            return
        self.channels.clear()
        self.tbl_channels.setRowCount(0)
        self.tbl_channels.setSortingEnabled(False)
        self.btn_find.setEnabled(False)
        self.btn_stop.setEnabled(True)

        self.search_worker = SearchWorker(
            lambda log, batch, cancel: search_channels_by_keywords(
                self.api_keys,
                kws,
                self.ed_region.currentText().strip(),
                int(self.cb_days.currentText()),
                self.sp_max.value(),
                self.sp_min_subs.value(),
                self.sp_max_subs.value(),
                float(self.sp_min_age.value()),
                float(self.sp_max_age.value()),
                log,
                batch,
                cancel,
            )
        )
        self.search_worker.log_sig.connect(self.log_box.appendPlainText)
        self.search_worker.batch_sig.connect(self._append_channels)
        self.search_worker.done_sig.connect(self._finish_search)
        self.search_worker.err_sig.connect(lambda e: (self._finish_search(), QMessageBox.critical(self, "Lỗi", e)))
        self.search_worker.start()

    def _stop_search(self) -> None:
        if self.search_worker:
            self.search_worker.cancel()
            self.log_box.appendPlainText("Đang dừng quét (giữ nguyên kết quả đã tìm)...")

    def _finish_search(self) -> None:
        self.btn_find.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.tbl_channels.setSortingEnabled(True)

    def _append_channels(self, batch: list[ChannelRecord]) -> None:
        for ch in batch:
            self.channels.append(ch)
            r = self.tbl_channels.rowCount()
            self.tbl_channels.insertRow(r)
            self.tbl_channels.setItem(r, 0, NumericItem(str(r + 1), r + 1))
            self.tbl_channels.setItem(r, 1, QTableWidgetItem(ch.title))
            self.tbl_channels.setItem(r, 2, QTableWidgetItem(ch.channel_id))
            self.tbl_channels.setItem(r, 3, QTableWidgetItem(ch.country))
            self.tbl_channels.setItem(r, 4, QTableWidgetItem(ch.published_at[:10]))
            self.tbl_channels.setItem(r, 5, NumericItem(f"{ch.age_days:.1f}", ch.age_days))
            self.tbl_channels.setItem(r, 6, NumericItem(f"{ch.subscribers:,}", ch.subscribers))
            self.tbl_channels.setItem(r, 7, NumericItem(f"{ch.total_views:,}", ch.total_views))
            self.tbl_channels.setItem(r, 8, NumericItem(f"{ch.total_videos:,}", ch.total_videos))

    def _apply_filter(self, txt: str) -> None:
        needle = txt.strip().lower()
        for r in range(self.tbl_channels.rowCount()):
            if not needle:
                self.tbl_channels.setRowHidden(r, False)
                continue
            row_text = " ".join(
                (self.tbl_channels.item(r, c).text() if self.tbl_channels.item(r, c) else "")
                for c in range(self.tbl_channels.columnCount())
            ).lower()
            self.tbl_channels.setRowHidden(r, needle not in row_text)

    def _channel_context_menu(self, pos) -> None:
        row = self.tbl_channels.rowAt(pos.y())
        if row < 0:
            return
        cid_item = self.tbl_channels.item(row, 2)
        if not cid_item:
            return
        cid = cid_item.text()
        url = f"https://www.youtube.com/channel/{cid}"
        menu = QMenu(self)
        act_copy = menu.addAction("Copy link kênh")
        act_id = menu.addAction("Copy mã kênh")
        act_open = menu.addAction("Mở kênh trên trình duyệt")
        act_ana = menu.addAction("Phân tích kênh này")
        chosen = menu.exec(self.tbl_channels.viewport().mapToGlobal(pos))
        if chosen == act_copy:
            QApplication.clipboard().setText(url)
        elif chosen == act_id:
            QApplication.clipboard().setText(cid)
        elif chosen == act_open:
            webbrowser.open(url)
        elif chosen == act_ana:
            self.ed_analyze_url.setText(url)
            self.tabs.setCurrentIndex(1)
            self._start_analyze()

    def _export_csv(self) -> None:
        if not self.channels:
            QMessageBox.information(self, "Trống", "Chưa có dữ liệu kênh để xuất.")
            return
        f, _ = QFileDialog.getSaveFileName(self, "Xuất CSV/Excel", "c2v_channels.csv", "CSV (*.csv)")
        if f:
            export_channels_csv(self.channels, f)
            self.log_box.appendPlainText(f"Đã xuất {len(self.channels)} kênh ra {f}")

    def _import_csv(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Import CSV", "", "CSV (*.csv)")
        if f:
            recs = import_channels_csv(f)
            self.channels.clear()
            self.tbl_channels.setRowCount(0)
            self._append_channels(recs)
            self.log_box.appendPlainText(f"Đã nhập {len(recs)} kênh từ {f}")

    # ---------------- TAB 2: PHÂN TÍCH KÊNH ----------------
    def _build_analyze_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        top = QHBoxLayout()
        top.addWidget(QLabel("Kênh:"))
        self.ed_analyze_url = QLineEdit()
        self.ed_analyze_url.setPlaceholderText("https://www.youtube.com/channel/UC... hoặc @handle")
        top.addWidget(self.ed_analyze_url, 1)
        top.addWidget(QLabel("Recent videos:"))
        self.sp_recent = QSpinBox()
        self.sp_recent.setRange(1, 50)
        self.sp_recent.setValue(8)
        top.addWidget(self.sp_recent)
        self.btn_analyze = QPushButton("Phân tích")
        self.btn_analyze.setProperty("variant", "primary")
        self.btn_analyze.clicked.connect(self._start_analyze)
        top.addWidget(self.btn_analyze)
        lay.addLayout(top)

        self.lbl_ana_status = QLabel("Nhập kênh cần phân tích và bấm Phân tích.")
        lay.addWidget(self.lbl_ana_status)

        self.txt_summary = QPlainTextEdit()
        self.txt_summary.setReadOnly(True)
        self.txt_summary.setMaximumHeight(190)
        lay.addWidget(self.txt_summary)

        lay.addWidget(QLabel("Top tags (bấm để copy nhanh từ khóa):"))
        self.tags_box = QWidget()
        self.tags_lay = QHBoxLayout(self.tags_box)
        self.tags_lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.tags_box)

        lay.addWidget(QLabel("Kênh tương tự (dựa trên tags/keywords):"))
        self.tbl_sim = QTableWidget(0, 7)
        self.tbl_sim.setHorizontalHeaderLabels(
            ["#", "Channel Name", "Channel ID", "Subscribers", "Total Views", "Total Videos", "Score"]
        )
        self.tbl_sim.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_sim.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tbl_sim.customContextMenuRequested.connect(self._sim_context_menu)
        lay.addWidget(self.tbl_sim, 1)

        self.tabs.addTab(tab, "Phân tích kênh")

    def _start_analyze(self) -> None:
        target = self.ed_analyze_url.text().strip()
        if not target:
            QMessageBox.warning(self, "Thiếu kênh", "Nhập link hoặc Channel ID.")
            return
        self.btn_analyze.setEnabled(False)
        self.lbl_ana_status.setText("Đang phân tích kênh...")
        self.analyze_worker = AnalyzeWorker(self.api_keys, target, self.sp_recent.value())
        self.analyze_worker.done_sig.connect(self._show_analysis)
        self.analyze_worker.err_sig.connect(
            lambda e: (self.btn_analyze.setEnabled(True), self.lbl_ana_status.setText("Lỗi"), QMessageBox.critical(self, "Lỗi", e))
        )
        self.analyze_worker.start()

    def _show_analysis(self, res: ChannelAnalysis) -> None:
        self.btn_analyze.setEnabled(True)
        self.lbl_ana_status.setText("Phân tích hoàn tất!")
        c = res.channel
        top_v = f"{res.top_video.url} (views={res.top_video.views:,})" if res.top_video else "N/A"
        lines = [
            f"Channel: {c.title} ({c.channel_id})",
            f"URL: {c.custom_url or c.url}",
            f"Country: {c.country or 'N/A'}",
            f"Created: {c.published_at} | Age: {c.age_days:.1f} days",
            f"Subs: {c.subscribers:,} | Total views: {c.total_views:,} | Videos: {c.total_videos:,}",
            f"Recent analyzed: {len(res.recent_videos)} | Views/day: avg {res.avg_views_per_day:.2f} • max {res.max_views_per_day:.2f}",
            f"Top video: {top_v}",
        ]
        self.txt_summary.setPlainText("\n".join(lines))

        # Tag chips
        while self.tags_lay.count():
            item = self.tags_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for tag, cnt in res.top_tags[:10]:
            b = QPushButton(f"{tag} ({cnt})")
            b.clicked.connect(lambda _=False, t=tag: QApplication.clipboard().setText(t))
            self.tags_lay.addWidget(b)
        self.tags_lay.addStretch(1)

        self.tbl_sim.setRowCount(0)
        for idx, sim in enumerate(res.similar_channels, start=1):
            r = self.tbl_sim.rowCount()
            self.tbl_sim.insertRow(r)
            self.tbl_sim.setItem(r, 0, NumericItem(str(idx), idx))
            self.tbl_sim.setItem(r, 1, QTableWidgetItem(sim.title))
            self.tbl_sim.setItem(r, 2, QTableWidgetItem(sim.channel_id))
            self.tbl_sim.setItem(r, 3, NumericItem(f"{sim.subscribers:,}", sim.subscribers))
            self.tbl_sim.setItem(r, 4, NumericItem(f"{sim.total_views:,}", sim.total_views))
            self.tbl_sim.setItem(r, 5, NumericItem(f"{sim.total_videos:,}", sim.total_videos))
            self.tbl_sim.setItem(r, 6, NumericItem(str(sim.score), sim.score))

    def _sim_context_menu(self, pos) -> None:
        row = self.tbl_sim.rowAt(pos.y())
        if row < 0:
            return
        cid = self.tbl_sim.item(row, 2).text()
        url = f"https://www.youtube.com/channel/{cid}"
        menu = QMenu(self)
        a_copy = menu.addAction("Copy link kênh")
        a_open = menu.addAction("Mở kênh trên trình duyệt")
        chosen = menu.exec(self.tbl_sim.viewport().mapToGlobal(pos))
        if chosen == a_copy:
            QApplication.clipboard().setText(url)
        elif chosen == a_open:
            webbrowser.open(url)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(C2V_KEY_STYLE)
    win = C2VKeyWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

