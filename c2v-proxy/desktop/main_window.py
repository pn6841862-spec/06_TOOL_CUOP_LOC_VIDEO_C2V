import sys

import re

import desktop  # noqa: F401 — setup sys.path

from PyQt5.QtCore import QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QCloseEvent, QIcon, QKeySequence
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QShortcut,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.models import ProxyMode, ProxyStatus
from app.ovpn_catalog import list_countries, list_factories
from app.vpn_credentials import (
    VPN_PROVIDER_EXPRESS,
    VPN_PROVIDER_NORD,
    VPN_PROVIDER_PIA,
    VPN_PROVIDER_SURFSHARK,
    provider_concurrent_note,
    provider_label,
)
from desktop.controller import AppController
from desktop.api_docs_dialog import ApiDocsDialog
from desktop.dialogs import EditProxyDialog
from desktop.icons_ui import (
    PROVIDER_META,
    country_list_label,
    ensure_flags_cached,
    flag_icon,
    nav_action_icon,
    provider_chip_text,
    provider_icon,
)
from desktop.resources_monitor import ResourceStats, collect_stats
from desktop.theme import APP_NAME, APP_TAGLINE, APP_VERSION, STYLE as DARK_STYLE
from desktop.workers import TaskRunner, WorkerThread


STATUS_COLORS = {
    ProxyStatus.RUNNING: "#facc15",
    ProxyStatus.STOPPED: "#cbd5e1",
    ProxyStatus.STARTING: "#fbbf24",
    ProxyStatus.ROTATING: "#fbbf24",
    ProxyStatus.ERROR: "#f87171",
}

ACTION_LABELS = {
    "start": "Đang mở",
    "stop": "Đang đóng",
    "restart": "Đang Restart",
    "check": "Đang Check IP",
    "rotate": "Đang Rotate",
    "delete": "Đang Xóa",
}

ACTION_HINTS = {
    "start": "mở proxy đã chọn (~10–30 giây/proxy)",
            "stop": "đóng ngay proxy đã chọn",
    "restart": "khởi động lại VPN + proxy (~15–30 giây)",
    "check": "kiểm tra IP qua proxy (~5–10 giây)",
    "rotate": "đổi server VPN (~20–40 giây)",
    "delete": "xóa proxy và container",
    "import": "đang import file .ovpn",
    "bulk_create": "đang tạo proxy từ nhà máy UDP",
    "bulk_delete": "đang xóa các proxy đã chọn",
    "start_all": "start tất cả proxy (mỗi proxy ~10–30 giây)",
    "stop_all": "dừng tất cả container (~5 giây/proxy)",
}


def format_uptime(seconds: int | None) -> str:
    if not seconds:
        return "-"
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h{m}m"
    if m:
        return f"{m}m"
    return f"{s}s"


def short_server_name(name: str) -> str:
    m = re.search(r"([a-z]{2}\d+)", name.lower())
    return m.group(1).upper() if m else name[:10]


COL_PORT = 0
COL_PROVIDER = 1
COL_COUNTRY = 2
COL_FACTORY = 3
COL_MODE = 4
COL_PROXY = 5
COL_IP = 6
COL_STATUS = 7
COL_TIME = 8
COL_ACTIONS = 9


class MainWindow(QMainWindow):
    COLUMNS = [
        "Port",
        "Nhà cung cấp",
        "Quốc gia",
        "Nhà máy",
        "Chế độ",
        "Proxy",
        "IP",
        "Status",
        "Time",
        "Thao tác",
    ]

    def __init__(self):
        super().__init__()
        self._load_saved_settings()
        self.controller = AppController()
        self.runner = TaskRunner(self, max_workers=3)
        self.runner.task_done.connect(self._on_task_done)
        self.runner.task_error.connect(self._on_task_error)
        self._proxies = []
        self._active_tasks = 0
        self._refresh_thread: WorkerThread | None = None
        self._stats_thread: WorkerThread | None = None
        self._cached_settings = None
        self._pending: dict[int, str] = {}
        self._pending_dots = 0
        self._global_pending: str | None = None

        self.setWindowTitle(f"{APP_NAME} — {APP_TAGLINE}")
        self.setMinimumSize(1280, 720)
        self.resize(1440, 820)
        try:
            from desktop.app_icon import apply_window_icon

            apply_window_icon(self)
        except Exception:
            pass
        self._bulk_delete_ids: list[int] = []
        self._bulk_check_pending: set[int] = set()
        self._bulk_check_results: list[tuple] = []
        self._bulk_progress_total = 0
        self._bulk_progress_done = 0
        self._bulk_op_active = False
        self._bulk_op_errors: list[tuple] = []
        self._active_provider = VPN_PROVIDER_NORD
        self._provider_btns: dict[str, QPushButton] = {}
        self._build_ui()
        self._build_statusbar()
        self._finish_provider_panel_init()

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._request_refresh)
        self._refresh_timer.start(5000)

        self._refresh_coalesce = QTimer(self)
        self._refresh_coalesce.setSingleShot(True)
        self._refresh_coalesce.timeout.connect(self._start_refresh_thread)
        self._refresh_dirty = False

        self._stats_timer = QTimer(self)
        self._stats_timer.timeout.connect(self._request_stats)
        self._stats_timer.start(2000)

        self._pending_timer = QTimer(self)
        self._pending_timer.timeout.connect(self._animate_pending)
        self._pending_timer.setInterval(500)

        self._request_refresh()
        self._request_stats()
        try:
            from app.local_api import start_local_api

            url = start_local_api()
            self.statusBar().showMessage(f"API local: {url}", 8000)
        except Exception as e:
            self.statusBar().showMessage(f"API local chưa chạy: {e}", 8000)

    def open_api_docs(self):
        dlg = ApiDocsDialog(self)
        dlg.exec_()

    def open_docker_setup(self):
        from desktop.setup_wizard import SetupWizardDialog

        dlg = SetupWizardDialog(self)
        dlg.exec_()
        self._request_stats()
    def _load_saved_settings(self):
        from app.config import settings as app_settings
        from app.settings_store import apply_env_to_settings

        apply_env_to_settings(app_settings)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Sidebar (VPN-style) ──
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(236)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 20, 16, 16)
        side.setSpacing(8)

        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        side.addWidget(brand)
        tag = QLabel(f"{APP_TAGLINE}  ·  v{APP_VERSION}")
        tag.setObjectName("brandSub")
        side.addWidget(tag)
        side.addSpacing(18)

        def nav(text, slot, icon_kind: str | None = None):
            b = QPushButton(text)
            b.setObjectName("navBtn")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(text)
            if icon_kind:
                b.setIcon(nav_action_icon(icon_kind, 22))
                b.setIconSize(QSize(20, 20))
            b.clicked.connect(slot)
            side.addWidget(b)
            return b

        nav("Mở", self.start_selected, icon_kind="start")
        nav("Đóng", self.stop_selected, icon_kind="stop")
        nav("Check IP", self.check_selected, icon_kind="check")
        nav("Copy chọn", self.copy_selected, icon_kind="copy")
        nav("Xóa chọn", self.delete_selected, icon_kind="delete")
        nav("Tài liệu API", self.open_api_docs, icon_kind="docs")
        side.addStretch()

        side_stat = QFrame()
        side_stat.setObjectName("sideStat")
        ss = QVBoxLayout(side_stat)
        ss.setContentsMargins(12, 10, 12, 10)
        ss.setSpacing(4)
        self.lbl_docker_res = QLabel("RAM —")
        self.lbl_docker_res.setStyleSheet("color:#1e293b; font-size:12.5px; font-weight:700;")
        ss.addWidget(self.lbl_docker_res)
        side.addWidget(side_stat)
        root.addWidget(sidebar)

        # ── Main pane ──
        main = QWidget()
        main.setObjectName("mainPane")
        layout = QVBoxLayout(main)
        layout.setContentsMargins(22, 18, 22, 14)
        layout.setSpacing(14)

        head = QHBoxLayout()
        titles = QVBoxLayout()
        page_title = QLabel("Proxy Pool")
        page_title.setObjectName("pageTitle")
        titles.addWidget(page_title)
        self.lbl_page_sub = QLabel("Chọn nhà cung cấp → quốc gia → nhà máy UDP")
        self.lbl_page_sub.setObjectName("pageSub")
        titles.addWidget(self.lbl_page_sub)
        head.addLayout(titles, 1)
        layout.addLayout(head)

        # ── Chọn nhà cung cấp + nhập key ngay trên giao diện ──
        layout.addWidget(self._build_provider_panel())

        # Stats cards
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.stat_on = self._make_stat_card("Đang chạy", "0", "statValueOn")
        self.stat_off = self._make_stat_card("Đã dừng", "0", "statValueOff")
        self.stat_err = self._make_stat_card("Lỗi", "0", "statValueErr")
        self.stat_total = self._make_stat_card("Tổng proxy", "0", "statValue")
        for c in (self.stat_on, self.stat_off, self.stat_err, self.stat_total):
            cards.addWidget(c)
        layout.addLayout(cards)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setFocusPolicy(Qt.StrongFocus)
        self.table.setTextElideMode(Qt.ElideRight)

        hdr = self.table.horizontalHeader()
        hdr.setSectionsClickable(True)
        hdr.setSortIndicatorShown(True)
        hdr.setToolTip("Bấm tiêu đề cột để sắp xếp (Port · NCC · Quốc gia · Nhà máy…)")
        hdr.sectionClicked.connect(self._on_header_clicked)
        self._sort_column = COL_PORT
        self._sort_asc = True
        hdr.setSortIndicator(COL_PORT, Qt.AscendingOrder)

        hdr.setSectionResizeMode(COL_PORT, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_PROVIDER, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_COUNTRY, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_FACTORY, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_MODE, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_PROXY, QHeaderView.Stretch)
        hdr.setSectionResizeMode(COL_IP, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_TIME, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_ACTIONS, QHeaderView.Fixed)
        self.table.setColumnWidth(COL_ACTIONS, 580)
        vhdr = self.table.verticalHeader()
        vhdr.setSectionResizeMode(QHeaderView.Fixed)
        vhdr.setDefaultSectionSize(40)
        hdr.setStretchLastSection(False)
        # Không để cột khác ăn hết chỗ của Thao tác
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)

        layout.addWidget(self.table, 1)
        root.addWidget(main, 1)

        delete_shortcut = QShortcut(QKeySequence.Delete, self.table)
        delete_shortcut.activated.connect(self.delete_selected)
        copy_shortcut = QShortcut(QKeySequence.Copy, self.table)
        copy_shortcut.activated.connect(self.copy_selected)

    def _build_provider_panel(self) -> QFrame:
        box = QFrame()
        box.setObjectName("providerBox")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        title = QLabel("NHÀ CUNG CẤP VPN")
        title.setObjectName("providerTitle")
        lay.addWidget(title)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        self._provider_group = QButtonGroup(self)
        self._provider_group.setExclusive(True)
        for i, pid in enumerate(PROVIDER_META.keys()):
            btn = QPushButton(f"  {provider_chip_text(pid)}")
            btn.setObjectName("providerChip")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setIcon(provider_icon(pid, 22))
            btn.setIconSize(QSize(18, 18))
            btn.setMinimumHeight(32)
            btn.setMaximumHeight(34)
            btn.setProperty("provider_id", pid)
            self._provider_group.addButton(btn, i)
            self._provider_btns[pid] = btn
            chips.addWidget(btn)
        chips.addStretch()
        lay.addLayout(chips)
        self._provider_group.buttonClicked.connect(self._on_provider_chip)

        self.lbl_provider_note = QLabel(
            provider_concurrent_note(VPN_PROVIDER_NORD)
        )
        self.lbl_provider_note.setObjectName("providerNote")
        self.lbl_provider_note.setWordWrap(True)
        lay.addWidget(self.lbl_provider_note)

        cred_row = QHBoxLayout()
        self.lbl_cred_for = QLabel("Key NordVPN:")
        self.lbl_cred_for.setStyleSheet("font-weight:800; color:#0f172a; font-size:13.5px;")
        cred_row.addWidget(self.lbl_cred_for)
        self.inp_vpn_user = QLineEdit()
        self.inp_vpn_user.setPlaceholderText("Username / service ID")
        self.inp_vpn_user.setEchoMode(QLineEdit.Normal)
        cred_row.addWidget(self.inp_vpn_user, 1)
        self.inp_vpn_pass = QLineEdit()
        self.inp_vpn_pass.setPlaceholderText("Password / key")
        self.inp_vpn_pass.setEchoMode(QLineEdit.Normal)
        cred_row.addWidget(self.inp_vpn_pass, 1)
        self._vpn_keys_hidden = False
        self.btn_toggle_key_vis = QPushButton("Ẩn")
        self.btn_toggle_key_vis.setObjectName("btnGhost")
        self.btn_toggle_key_vis.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_key_vis.setFixedWidth(52)
        self.btn_toggle_key_vis.setToolTip("Ẩn / hiện cả hai ô key")
        self.btn_toggle_key_vis.clicked.connect(self._toggle_vpn_key_visibility)
        cred_row.addWidget(self.btn_toggle_key_vis)
        self.btn_save_key = QPushButton("Lưu key")
        self.btn_save_key.setObjectName("btnCreate")
        self.btn_save_key.setCursor(Qt.PointingHandCursor)
        self.btn_save_key.clicked.connect(self._save_active_provider_key)
        cred_row.addWidget(self.btn_save_key)
        lay.addLayout(cred_row)
        self.lbl_cred_status = QLabel("")
        lay.addWidget(self.lbl_cred_status)

        # Quốc gia | Nhà máy
        split = QSplitter(Qt.Horizontal)
        split.setMinimumHeight(180)
        split.setMaximumHeight(220)

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(6)
        lab_c = QLabel("QUỐC GIA")
        lab_c.setObjectName("providerTitle")
        left_l.addWidget(lab_c)
        self.country_filter = QLineEdit()
        self.country_filter.setPlaceholderText("Tìm quốc gia…")
        self.country_filter.textChanged.connect(self._filter_countries)
        left_l.addWidget(self.country_filter)
        self.country_list = QListWidget()
        self.country_list.setIconSize(QSize(28, 20))
        self.country_list.setSpacing(1)
        self.country_list.currentItemChanged.connect(self._on_country_selected)
        left_l.addWidget(self.country_list)
        split.addWidget(left)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.setSpacing(6)
        lab_f = QLabel("NHÀ MÁY (UDP)")
        lab_f.setObjectName("providerTitle")
        right_l.addWidget(lab_f)
        fbtns = QHBoxLayout()
        btn_all = QPushButton("Chọn tất cả")
        btn_all.setObjectName("btnGhost")
        btn_all.clicked.connect(lambda: self.factory_list.selectAll())
        btn_none = QPushButton("Bỏ chọn")
        btn_none.setObjectName("btnGhost")
        btn_none.clicked.connect(lambda: self.factory_list.clearSelection())
        fbtns.addWidget(btn_all)
        fbtns.addWidget(btn_none)
        fbtns.addStretch()
        right_l.addLayout(fbtns)
        self.factory_list = QListWidget()
        self.factory_list.setIconSize(QSize(28, 20))
        self.factory_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.factory_list.itemSelectionChanged.connect(self._update_factory_count)
        right_l.addWidget(self.factory_list)
        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        lay.addWidget(split)

        foot = QHBoxLayout()
        self.lbl_factory_count = QLabel("Đã chọn: 0 nhà máy")
        self.lbl_factory_count.setStyleSheet("color:#1d4ed8; font-weight:800; font-size:13.5px;")
        foot.addWidget(self.lbl_factory_count)
        foot.addStretch()
        self.btn_create_selected = QPushButton("Tạo proxy")
        self.btn_create_selected.setObjectName("btnCreate")
        self.btn_create_selected.setCursor(Qt.PointingHandCursor)
        self.btn_create_selected.setToolTip("Tạo proxy từ các nhà máy UDP đã chọn")
        self.btn_create_selected.clicked.connect(self.create_proxy_wizard)
        foot.addWidget(self.btn_create_selected)
        lay.addLayout(foot)

        self._all_countries: list[tuple[str, str, int]] = []
        self._provider_btns[VPN_PROVIDER_NORD].setChecked(True)
        return box

    def _finish_provider_panel_init(self):
        """Gọi sau khi UI sẵn sàng — load countries cho provider mặc định."""
        self._refresh_provider_panel()
        self._reload_countries()

    def _toggle_vpn_key_visibility(self):
        self._vpn_keys_hidden = not getattr(self, "_vpn_keys_hidden", False)
        mode = QLineEdit.Password if self._vpn_keys_hidden else QLineEdit.Normal
        self.inp_vpn_user.setEchoMode(mode)
        self.inp_vpn_pass.setEchoMode(mode)
        self.btn_toggle_key_vis.setText("Hiện" if self._vpn_keys_hidden else "Ẩn")

    def _on_provider_chip(self, btn: QPushButton):
        pid = btn.property("provider_id")
        if not pid:
            return
        self._active_provider = pid
        self._refresh_provider_panel()
        self._reload_countries()

    def _provider_cred_flags(self, provider: str) -> tuple[bool, bool]:
        s = self._cached_settings or self.controller.get_settings()
        if provider == VPN_PROVIDER_NORD:
            return s.vpn_username_set, s.vpn_password_set
        if provider == VPN_PROVIDER_SURFSHARK:
            return s.surfshark_vpn_username_set, s.surfshark_vpn_password_set
        if provider == VPN_PROVIDER_PIA:
            return s.pia_vpn_username_set, s.pia_vpn_password_set
        if provider == VPN_PROVIDER_EXPRESS:
            return s.express_vpn_username_set, s.express_vpn_password_set
        return False, False

    def _provider_saved_creds(self, provider: str) -> tuple[str, str]:
        from app.config import settings as app_settings

        if provider == VPN_PROVIDER_NORD:
            return app_settings.vpn_username or "", app_settings.vpn_password or ""
        if provider == VPN_PROVIDER_SURFSHARK:
            return (
                app_settings.surfshark_vpn_username or "",
                app_settings.surfshark_vpn_password or "",
            )
        if provider == VPN_PROVIDER_PIA:
            return (
                app_settings.pia_vpn_username or "",
                app_settings.pia_vpn_password or "",
            )
        if provider == VPN_PROVIDER_EXPRESS:
            return (
                app_settings.express_vpn_username or "",
                app_settings.express_vpn_password or "",
            )
        return "", ""

    def _refresh_provider_panel(self):
        label = provider_label(self._active_provider)
        self.lbl_cred_for.setText(f"Key {label}:")
        if hasattr(self, "lbl_provider_note"):
            self.lbl_provider_note.setText(
                provider_concurrent_note(self._active_provider)
            )
        user_ok, pass_ok = self._provider_cred_flags(self._active_provider)
        saved_user, saved_pass = self._provider_saved_creds(self._active_provider)

        # Hiện sẵn key đã lưu trong ô — tránh tưởng chưa gán
        self.inp_vpn_user.blockSignals(True)
        self.inp_vpn_pass.blockSignals(True)
        self.inp_vpn_user.setText(saved_user)
        self.inp_vpn_pass.setText(saved_pass)
        self.inp_vpn_user.blockSignals(False)
        self.inp_vpn_pass.blockSignals(False)

        if user_ok and pass_ok:
            self.inp_vpn_user.setPlaceholderText("")
            self.inp_vpn_pass.setPlaceholderText("")
            self.inp_vpn_user.setToolTip(
                f"Key {label} đang dùng (đã lưu). Sửa rồi bấm Lưu key để đổi."
            )
            self.inp_vpn_pass.setToolTip(
                f"Password {label} đang dùng (đã lưu). Sửa rồi bấm Lưu key để đổi."
            )
            self.lbl_cred_status.setText(
                f"✓ Đã gán key {label}: {saved_user}  — chọn quốc gia & nhà máy bên dưới"
            )
            self.lbl_cred_status.setObjectName("credHintOk")
        else:
            self.inp_vpn_user.setPlaceholderText(f"Nhập username {label}")
            self.inp_vpn_pass.setPlaceholderText(f"Nhập password / key {label}")
            self.inp_vpn_user.setToolTip("")
            self.inp_vpn_pass.setToolTip("")
            self.lbl_cred_status.setText(
                f"⚠ Chưa có key {label} — nhập rồi bấm Lưu key"
            )
            self.lbl_cred_status.setObjectName("credHintWarn")
        self.lbl_cred_status.style().unpolish(self.lbl_cred_status)
        self.lbl_cred_status.style().polish(self.lbl_cred_status)
        self.lbl_page_sub.setText(
            f"Đang dùng {label}  ·  chọn quốc gia (có cờ) → nhà máy UDP"
        )

    def _reload_countries(self):
        self._all_countries = list_countries(self._active_provider)
        try:
            ensure_flags_cached([c[0] for c in self._all_countries])
        except Exception:
            pass
        self._filter_countries()

    def _filter_countries(self):
        q = (self.country_filter.text() or "").strip().lower()
        self.country_list.blockSignals(True)
        self.country_list.clear()
        self.country_list.setIconSize(QSize(28, 20))
        for code, name, n in self._all_countries:
            if q and q not in name.lower() and q not in code.lower():
                continue
            item = QListWidgetItem(country_list_label(code, name, n))
            item.setData(Qt.UserRole, code)
            item.setIcon(flag_icon(code, 20))
            self.country_list.addItem(item)
        self.country_list.blockSignals(False)
        if self.country_list.count():
            self.country_list.setCurrentRow(0)
        else:
            self.factory_list.clear()
            self._update_factory_count()

    def _on_country_selected(self, current, _previous):
        self.factory_list.clear()
        self.factory_list.setIconSize(QSize(28, 20))
        if not current:
            self._update_factory_count()
            return
        code = current.data(Qt.UserRole)
        icon = flag_icon(code, 18)
        for srv in list_factories(self._active_provider, code):
            item = QListWidgetItem(srv.display_name)
            item.setData(
                Qt.UserRole,
                {
                    "path": srv.path,
                    "factory_id": srv.factory_id,
                    "country_code": srv.country_code,
                    "country_name": srv.country_name,
                    "display_name": srv.display_name,
                    "filename": srv.filename,
                },
            )
            item.setIcon(icon)
            self.factory_list.addItem(item)
        self._update_factory_count()

    def _update_factory_count(self):
        n = len(self.factory_list.selectedItems())
        self.lbl_factory_count.setText(f"Đã chọn: {n} nhà máy")

    def _selected_factory_entries(self) -> list[dict]:
        return [it.data(Qt.UserRole) for it in self.factory_list.selectedItems()]

    def _save_active_provider_key(self):
        user = self.inp_vpn_user.text().strip()
        password = self.inp_vpn_pass.text().strip()
        user_ok, pass_ok = self._provider_cred_flags(self._active_provider)
        if not user and not user_ok:
            QMessageBox.warning(self, "Thiếu username", "Hãy nhập username / service ID.")
            return
        if not password and not pass_ok:
            QMessageBox.warning(self, "Thiếu password", "Hãy nhập password / key.")
            return

        kwargs = {}
        pid = self._active_provider
        if pid == VPN_PROVIDER_NORD:
            if user:
                kwargs["vpn_username"] = user
            if password:
                kwargs["vpn_password"] = password
        elif pid == VPN_PROVIDER_SURFSHARK:
            if user:
                kwargs["surfshark_vpn_username"] = user
            if password:
                kwargs["surfshark_vpn_password"] = password
        elif pid == VPN_PROVIDER_PIA:
            if user:
                kwargs["pia_vpn_username"] = user
            if password:
                kwargs["pia_vpn_password"] = password
        elif pid == VPN_PROVIDER_EXPRESS:
            if user:
                kwargs["express_vpn_username"] = user
            if password:
                kwargs["express_vpn_password"] = password

        self._cached_settings = self.controller.update_settings(**kwargs)
        self._refresh_provider_panel()
        self.statusbar.showMessage(f"Đã lưu key {provider_label(pid)}", 4000)

    def _make_stat_card(self, label: str, value: str, value_obj: str) -> QFrame:
        card = QFrame()
        card.setObjectName("statCard")
        v = QVBoxLayout(card)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(2)
        val = QLabel(value)
        val.setObjectName(value_obj)
        val.setProperty("role", "value")
        lab = QLabel(label)
        lab.setObjectName("statLabel")
        v.addWidget(val)
        v.addWidget(lab)
        card._value_label = val  # type: ignore[attr-defined]
        return card

    def _update_stat_cards(self):
        on = sum(1 for p in self._proxies if p.status == ProxyStatus.RUNNING)
        err = sum(1 for p in self._proxies if p.status == ProxyStatus.ERROR)
        off = len(self._proxies) - on - err
        self.stat_on._value_label.setText(str(on))
        self.stat_off._value_label.setText(str(off))
        self.stat_err._value_label.setText(str(err))
        self.stat_total._value_label.setText(str(len(self._proxies)))
        # giữ dòng provider; chỉ cập nhật số proxy ở status nếu cần
        label = provider_label(getattr(self, "_active_provider", VPN_PROVIDER_NORD))
        self.lbl_page_sub.setText(
            f"{label}  ·  {on} đang chạy / {len(self._proxies)} proxy"
        )

    def _build_resource_panel(self) -> QFrame:
        return QFrame()

    def _build_toolbar(self):
        pass  # sidebar thay toolbar

    def _build_statusbar(self):
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)
        self.lbl_docker = QLabel()
        self.lbl_proxies = QLabel()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedWidth(140)
        self.progress_bar.setFixedHeight(12)
        self.progress_bar.setVisible(False)
        self.progress_bar.setTextVisible(False)
        self.lbl_bulk_progress = QLabel("")
        self.lbl_bulk_progress.setStyleSheet("color:#1d4ed8; font-weight:800; font-size:12.5px;")
        self.lbl_bulk_progress.setVisible(False)
        self.statusbar.addPermanentWidget(self.lbl_bulk_progress)
        self.statusbar.addPermanentWidget(self.progress_bar)
        self.statusbar.addPermanentWidget(self.lbl_docker)
        self.statusbar.addPermanentWidget(QLabel("  ·  "))
        self.statusbar.addPermanentWidget(self.lbl_proxies)

    def _update_resource_labels(self, stats: ResourceStats):
        run = stats.docker_running
        mb = stats.docker_mem_mb
        if mb >= 1024:
            mem_txt = f"{mb / 1024:.1f} GB"
        else:
            mem_txt = f"{mb:.0f} MB"
        self.lbl_docker_res.setText(f"RAM  {mem_txt}  ·  {run} chạy")

    def _update_statusbar(self):
        if self._cached_settings:
            s = self._cached_settings
            docker_txt = "Docker: OK" if s.docker_available else "Docker: Không có"
            self.lbl_docker.setText(docker_txt)
        self.lbl_proxies.setText(f"Proxies: {len(self._proxies)}")

    def _animate_pending(self):
        # Bulk nhiều dòng: bỏ animation chấm (...) — gây giật bảng
        if len(self._pending) > 3:
            return
        self._pending_dots = (self._pending_dots + 1) % 4
        dots = "." * self._pending_dots
        for proxy_id in list(self._pending.keys()):
            row = self._find_row(proxy_id)
            if row >= 0:
                item = self.table.item(row, COL_STATUS)
                if item:
                    label = ACTION_LABELS.get(self._pending[proxy_id], "Đang xử lý")
                    item.setText(f"{label}{dots}")

    def _begin_bulk_progress(self, total: int, label: str):
        """Thanh tiến độ xác định — không dùng busy (range 0,0) vì hay giật."""
        total = max(1, int(total))
        self._bulk_progress_total = total
        self._bulk_progress_done = 0
        self._bulk_op_active = True
        self._bulk_op_errors = []
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.lbl_bulk_progress.setText(f"{label} 0/{total}")
        self.lbl_bulk_progress.setVisible(True)

    def _tick_bulk_progress(self):
        if self._bulk_progress_total <= 0:
            return
        self._bulk_progress_done = min(
            self._bulk_progress_total, self._bulk_progress_done + 1
        )
        self.progress_bar.setValue(self._bulk_progress_done)
        text = self.lbl_bulk_progress.text()
        prefix = "Tiến độ"
        for p in ("Đang mở", "Đang đóng", "Check IP", "Đang xóa", "Tiến độ"):
            if text.startswith(p):
                prefix = p
                break
        self.lbl_bulk_progress.setText(
            f"{prefix} {self._bulk_progress_done}/{self._bulk_progress_total}"
        )

    def _end_bulk_progress(self):
        self._bulk_progress_total = 0
        self._bulk_progress_done = 0
        self._bulk_op_active = False
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self.lbl_bulk_progress.setVisible(False)
        self.lbl_bulk_progress.setText("")

    def _find_row(self, proxy_id: int) -> int:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.data(Qt.UserRole) == proxy_id:
                return row
        return -1

    def _set_pending(self, proxy_id: int, action: str, name: str = "", *, light: bool = False):
        self._pending[proxy_id] = action
        # Bulk dùng thanh xác định riêng — không bật busy bar từng dòng
        if not light:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.setVisible(True)
            hint = ACTION_HINTS.get(action, "đang xử lý...")
            self.statusbar.showMessage(f"⏳ {name or f'Proxy #{proxy_id}'}: {hint}")
        label = ACTION_LABELS.get(action, action)
        if not light and not self._pending_timer.isActive():
            self._pending_timer.start()
        elif light and self._pending_timer.isActive() and len(self._pending) > 3:
            self._pending_timer.stop()
        row = self._find_row(proxy_id)
        if row >= 0:
            item = self.table.item(row, COL_STATUS)
            if item:
                item.setText(f"{label}...")
                item.setForeground(QColor("#fbbf24"))
            if not light:
                old = self.table.cellWidget(row, COL_ACTIONS)
                if old:
                    old.deleteLater()
                proxy = next((p for p in self._proxies if p.id == proxy_id), None)
                if proxy:
                    self.table.setCellWidget(row, COL_ACTIONS, self._action_buttons(proxy))
                    self.table.setRowHeight(row, 40)

    def _clear_pending(self, proxy_id: int):
        self._pending.pop(proxy_id, None)
        if self._bulk_progress_total > 0:
            self._tick_bulk_progress()
        if not self._pending and not self._global_pending:
            self._pending_timer.stop()
            if self._bulk_progress_total <= 0:
                self.progress_bar.setVisible(False)
            if self._active_tasks == 0:
                self.statusbar.clearMessage()

    def _set_global_pending(self, action: str):
        self._global_pending = action
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        hint = ACTION_HINTS.get(action, "đang xử lý...")
        self.statusbar.showMessage(f"⏳ {hint}")
        if not self._pending_timer.isActive():
            self._pending_timer.start()

    def _clear_global_pending(self):
        self._global_pending = None
        if not self._pending:
            self._pending_timer.stop()
            self._end_bulk_progress()
            if self._active_tasks == 0:
                self.statusbar.clearMessage()

    def _request_stats(self):
        if self._stats_thread and self._stats_thread.isRunning():
            return
        self._stats_thread = WorkerThread(collect_stats)
        self._stats_thread.finished_ok.connect(self._update_resource_labels)
        self._stats_thread.start()

    def _request_refresh(self, force: bool = False):
        """Refresh bảng. Khi đang bulk start/stop → gom lại (debounce) tránh đơ UI."""
        if force or self._active_tasks == 0:
            self._refresh_coalesce.stop()
            self._start_refresh_thread()
            return
        # Còn task đang chạy: chỉ refresh tối đa ~1 lần / 700ms
        if not self._refresh_coalesce.isActive():
            self._refresh_coalesce.start(700)

    def _start_refresh_thread(self):
        if self._refresh_thread and self._refresh_thread.isRunning():
            self._refresh_dirty = True
            return
        self._refresh_dirty = False
        self._refresh_thread = WorkerThread(self._load_refresh_data)
        self._refresh_thread.finished_ok.connect(self._apply_refresh_data)
        self._refresh_thread.start()

    def _load_refresh_data(self):
        proxies, settings = self.controller.load_dashboard_data()
        return proxies, settings

    def _apply_refresh_data(self, data):
        proxies, settings = data
        self._proxies = proxies
        self._cached_settings = settings
        self._render_table(proxies)
        self._update_stat_cards()
        self._update_statusbar()
        # giữ panel key đồng bộ nếu settings đổi ngoài
        if hasattr(self, "lbl_cred_status"):
            user_ok, pass_ok = self._provider_cred_flags(self._active_provider)
            label = provider_label(self._active_provider)
            if user_ok and pass_ok:
                self.lbl_cred_status.setText(f"✓ Đã có key {label} — có thể tạo proxy")
                self.lbl_cred_status.setObjectName("credHintOk")
            else:
                self.lbl_cred_status.setText(f"⚠ Chưa có key {label} — nhập rồi bấm Lưu key")
                self.lbl_cred_status.setObjectName("credHintWarn")
            self.lbl_cred_status.style().unpolish(self.lbl_cred_status)
            self.lbl_cred_status.style().polish(self.lbl_cred_status)
        if self._refresh_dirty:
            self._refresh_dirty = False
            self._request_refresh(force=True)

    def _on_header_clicked(self, logical_index: int):
        if logical_index == COL_ACTIONS:
            return
        if self._sort_column == logical_index:
            self._sort_asc = not self._sort_asc
        else:
            self._sort_column = logical_index
            self._sort_asc = True
        order = Qt.AscendingOrder if self._sort_asc else Qt.DescendingOrder
        self.table.horizontalHeader().setSortIndicator(logical_index, order)
        self._sort_proxies_list()
        self.table.setUpdatesEnabled(False)
        try:
            self._rebuild_table(self._proxies)
        finally:
            self.table.setUpdatesEnabled(True)
        col_name = self.COLUMNS[logical_index] if logical_index < len(self.COLUMNS) else ""
        direction = "A→Z" if self._sort_asc else "Z→A"
        self.statusbar.showMessage(f"Sắp xếp theo {col_name} ({direction})", 2500)

    def _sort_proxies_list(self):
        """Sắp self._proxies theo cột đang chọn."""
        if not self._proxies:
            return
        col = self._sort_column
        reverse = not self._sort_asc

        def key(p):
            if col == COL_PORT:
                return (0, p.port or 0)
            if col == COL_PROVIDER:
                return (0, (getattr(p, "vpn_provider_label", None) or "").lower())
            if col == COL_COUNTRY:
                return (
                    0,
                    (getattr(p, "config_country", None) or p.country or "").lower(),
                )
            if col == COL_FACTORY:
                return (
                    0,
                    (getattr(p, "factory_label", None) or p.vpn_config_name or "").lower(),
                )
            if col == COL_MODE:
                return (0, 0 if p.mode == ProxyMode.ROTATE else 1)
            if col == COL_PROXY:
                return (0, p.port or 0)
            if col == COL_IP:
                return (0, p.public_ip or "")
            if col == COL_STATUS:
                return (0, p.status.value if p.status else "")
            if col == COL_TIME:
                return (0, p.uptime_seconds or 0)
            return (0, p.port or 0)

        self._proxies.sort(key=key, reverse=reverse)

    def _render_table(self, proxies):
        self._proxies = list(proxies)
        self._sort_proxies_list()
        self.table.setUpdatesEnabled(False)
        try:
            current_ids = [
                self.table.item(r, 0).data(Qt.UserRole) if self.table.item(r, 0) else None
                for r in range(self.table.rowCount())
            ]
            new_ids = [p.id for p in self._proxies]

            if current_ids != new_ids or self.table.rowCount() != len(self._proxies):
                self._rebuild_table(self._proxies)
            else:
                self._update_table_cells(self._proxies)
        finally:
            self.table.setUpdatesEnabled(True)

    def _rebuild_table(self, proxies):
        codes = [
            getattr(p, "config_country_code", None)
            for p in proxies
            if getattr(p, "config_country_code", None)
        ]
        if codes:
            ensure_flags_cached(codes)
        self.table.setRowCount(len(proxies))
        for row, p in enumerate(proxies):
            self._fill_row(row, p)
            self.table.setCellWidget(row, COL_ACTIONS, self._action_buttons(p))
            self.table.setRowHeight(row, 40)

    def _update_table_cells(self, proxies):
        for row, p in enumerate(proxies):
            self._fill_row(row, p, actions_only=False)
            old = self.table.cellWidget(row, COL_ACTIONS)
            if old:
                old.deleteLater()
            self.table.setCellWidget(row, COL_ACTIONS, self._action_buttons(p))
            self.table.setRowHeight(row, 40)

    def _fill_row(self, row: int, p, actions_only: bool = False):
        http_addr = getattr(p, "http_local_address", "-")
        proxy_txt = f"S5 {p.local_address}  ·  HTTP {http_addr}"
        status_txt = p.status.value
        if p.id in self._pending:
            label = ACTION_LABELS.get(self._pending[p.id], "Đang xử lý")
            status_txt = f"{label}..."

        provider = getattr(p, "vpn_provider_label", None) or "VPN"
        country = getattr(p, "config_country", None) or p.country or "—"
        factory = getattr(p, "factory_label", None) or short_server_name(
            p.vpn_config_name or ""
        )
        cc = getattr(p, "config_country_code", None) or ""
        is_rotate = p.mode == ProxyMode.ROTATE
        if is_rotate:
            sec = getattr(p, "rotate_interval_seconds", None) or max(
                60, (p.rotate_interval_minutes or 10) * 60
            )
            if sec >= 3600 and sec % 3600 == 0:
                interval = f"{sec // 3600}h"
            elif sec >= 60 and sec % 60 == 0:
                interval = f"{sec // 60}p"
            else:
                interval = f"{sec}s"
            strat = (getattr(p, "rotate_strategy", None) or "random").lower()
            strat_lbl = "ngẫu nhiên" if strat == "random" else "ds chọn"
            mode_txt = f"Xoay · {interval}"
            mode_tip = f"Chế độ xoay ({strat_lbl}), mỗi {interval}"
        else:
            mode_txt = "Cố định"
            mode_tip = "Chế độ cố định — không tự đổi server"

        cells = [
            str(p.port),
            provider,
            country,
            factory,
            mode_txt,
            proxy_txt,
            p.public_ip or "—",
            status_txt,
            format_uptime(p.uptime_seconds),
        ]
        for col, text in enumerate(cells):
            item = self.table.item(row, col)
            if item is None:
                item = QTableWidgetItem()
                self.table.setItem(row, col, item)
            item.setText(text)
            item.setData(Qt.UserRole, p.id)
            item.setForeground(QColor("#ffffff"))
            item.setIcon(QIcon())  # clear stale icons when recycling rows

            if col == COL_PROVIDER:
                pid = getattr(p, "vpn_provider", "") or ""
                item.setIcon(provider_icon(pid, 18))
                item.setToolTip(provider)

            if col == COL_COUNTRY:
                if cc:
                    item.setIcon(flag_icon(cc, 18))
                tip_parts = [country]
                if p.country and p.country != country:
                    tip_parts.append(f"IP geo: {p.country}")
                item.setToolTip("\n".join(tip_parts))

            if col == COL_FACTORY:
                item.setForeground(QColor("#fde047"))
                tip = getattr(p, "vpn_config_name", "") or ""
                if tip:
                    item.setToolTip(tip)

            if col == COL_MODE:
                if is_rotate:
                    item.setForeground(QColor("#facc15"))
                    font = QFont()
                    font.setBold(True)
                    item.setFont(font)
                else:
                    item.setForeground(QColor("#94a3b8"))
                item.setToolTip(mode_tip)

            if col == COL_STATUS:
                if p.id in self._pending:
                    color = "#fbbf24"
                else:
                    color = STATUS_COLORS.get(p.status, "#e2e8f0")
                item.setForeground(QColor(color))
                if p.status == ProxyStatus.ERROR:
                    tip = p.error_message or "Container VPN bị lỗi — thử Tắt rồi Bật lại"
                    item.setToolTip(tip)
                    if p.error_message and len(p.error_message) < 40:
                        item.setText(f"error: {p.error_message[:30]}")
                font = QFont()
                font.setBold(True)
                item.setFont(font)

            if col == COL_PROXY:
                item.setForeground(QColor("#fef08a"))
                tip = (
                    f"SOCKS5: {getattr(p, 'gpm_proxy_url', p.proxy_url)}\n"
                    f"HTTP: {getattr(p, 'gpm_http_proxy_url', '')}"
                )
                item.setToolTip(tip)

            if col == COL_IP and p.country:
                item.setToolTip(f"Quốc gia IP: {p.country}")

        self.table.setRowHeight(row, 40)

    def _action_buttons(self, p) -> QWidget:
        class _ActionBar(QWidget):
            def sizeHint(self):
                lay = self.layout()
                return lay.sizeHint() if lay else super().sizeHint()

            def minimumSizeHint(self):
                return self.sizeHint()

        w = _ActionBar()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(6)
        lay.setSizeConstraint(QHBoxLayout.SetFixedSize)
        is_pending = p.id in self._pending
        pid = p.id

        if is_pending:
            lbl = QLabel(ACTION_LABELS.get(self._pending[pid], "Đang xử lý") + "...")
            lbl.setStyleSheet("color:#b45309; font-size:12.5px; font-weight:700;")
            lay.addWidget(lbl)
            return w

        def add(text, tip, fn, enabled=True, style="Muted"):
            btn = QPushButton(text)
            btn.setObjectName("btnMini" + style)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(28)
            # horizontalAdvance + padding stylesheet (14*2) + buffer chống cắt chữ
            fm = btn.fontMetrics()
            tw = fm.horizontalAdvance(text) + 48
            btn.setFixedWidth(max(60, tw))
            btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            btn.setToolTip(tip)
            btn.setEnabled(enabled)
            btn.clicked.connect(fn)
            lay.addWidget(btn, 0, Qt.AlignVCenter)

        def sep():
            line = QFrame()
            line.setObjectName("actionSep")
            line.setFixedWidth(1)
            line.setFixedHeight(18)
            lay.addWidget(line, 0, Qt.AlignVCenter)

        add("Bật", "Chạy VPN + proxy",
            lambda: self._run_proxy("start", pid),
            p.status != ProxyStatus.RUNNING, "Start")
        add("Tắt", "Dừng proxy",
            lambda: self._run_proxy("stop", pid),
            p.status != ProxyStatus.STOPPED, "Stop")
        sep()
        add("Restart", "Khởi động lại VPN + proxy",
            lambda: self._run_proxy("restart", pid), True, "Muted")
        add("IP", "Check IP",
            lambda: self._run_proxy("check", pid),
            p.status == ProxyStatus.RUNNING, "Ip")
        sep()
        add("S5", "Copy SOCKS5",
            lambda: self._copy_proxy(p, "socks"), True, "Muted")
        add("HTTP", "Copy HTTP",
            lambda: self._copy_proxy(p, "http"), True, "Muted")
        sep()
        # Cùng độ rộng mọi hàng → Xóa thẳng cột; Cố định = khóa (gạch dọc)
        btn_xoay = QPushButton("Xoay")
        btn_xoay.setCursor(Qt.PointingHandCursor)
        btn_xoay.setFixedHeight(28)
        btn_xoay.setFixedWidth(72)
        btn_xoay.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        if p.mode == ProxyMode.ROTATE:
            btn_xoay.setObjectName("btnMiniStart")
            btn_xoay.setToolTip(
                "Xoay server/IP ngay (cần đang Bật).\n"
                "Port local giữ nguyên — không đợi hết chu kỳ."
            )
            btn_xoay.setEnabled(True)
            btn_xoay.clicked.connect(lambda: self._rotate_now(pid))
        else:
            btn_xoay.setObjectName("btnMiniLocked")
            btn_xoay.setText("┃ Xoay")
            btn_xoay.setToolTip(
                "Đã khóa — chế độ Cố định không xoay.\n"
                "Muốn mở: Sửa → chọn Xoay server → Lưu."
            )
            btn_xoay.setEnabled(False)
        lay.addWidget(btn_xoay, 0, Qt.AlignVCenter)
        add("Sửa", "Chỉnh sửa",
            lambda: self._edit_proxy(p), True, "Muted")
        add("Xóa", "Xóa proxy",
            lambda: self._delete_proxy(pid), True, "Stop")

        need = max(580, w.sizeHint().width() + 16)
        if self.table.columnWidth(COL_ACTIONS) < need:
            self.table.setColumnWidth(COL_ACTIONS, need)
        return w

    def _rotate_now(self, proxy_id: int):
        proxy = next((p for p in self._proxies if p.id == proxy_id), None)
        if not proxy:
            return
        if proxy.mode != ProxyMode.ROTATE:
            return
        if proxy.status != ProxyStatus.RUNNING:
            QMessageBox.information(
                self,
                "Xoay server",
                "Cần Bật proxy trước rồi mới xoay được.\n"
                "Nút Xoay = đổi nhà máy/IP ngay (không đợi hết chu kỳ).",
            )
            return
        self._run_proxy("rotate", proxy_id)

    def _inc_tasks(self):
        self._active_tasks += 1

    def _dec_tasks(self, proxy_id: int | None = None):
        self._active_tasks = max(0, self._active_tasks - 1)
        if proxy_id is not None:
            self._clear_pending(proxy_id)
        if self._active_tasks == 0:
            errors = list(self._bulk_op_errors) if self._bulk_op_active else []
            self._bulk_op_errors = []
            self._clear_global_pending()
            self._end_bulk_progress()
            self._request_refresh(force=True)
            if errors:
                QTimer.singleShot(80, lambda e=errors: self._show_bulk_op_errors(e))

    def _friendly_task_error(self, error: str) -> str:
        low = (error or "").lower()
        if "conflict" in low or "already in use" in low:
            return (
                "Container Docker cũ còn sót (trùng tên).\n"
                "App đã tự dọn — bấm Mở lại proxy này."
            )
        # Đã giải thích từ explain_check_ip_failure / diagnose — giữ nguyên
        if any(
            x in low
            for x in (
                "key ",
                "hết hạn",
                "giới hạn đồng thời",
                "bị từ chối",
                "nguyên nhân thường gặp",
            )
        ):
            text = (error or "").strip()
            if len(text) > 320:
                return text[:320] + "…"
            return text
        if "malformed reply" in low:
            return (
                "Check IP thất bại (VPN/SOCKS chưa sẵn sàng).\n"
                "Thường gặp: key sai · key hết hạn · vượt giới hạn đồng thời NCC.\n"
                "Đợi thêm rồi Check lại, hoặc giảm số proxy / kiểm tra key."
            )
        if "timed out" in low or "timeout" in low:
            return (
                "Hết thời gian chờ check IP.\n"
                "Có thể VPN chưa lên (key sai/hết hạn) hoặc vượt giới hạn luồng NCC."
            )
        text = (error or "").strip()
        if len(text) > 220:
            return text[:220] + "…"
        return text

    def _show_bulk_op_errors(self, errors: list):
        if not errors:
            return
        lines = []
        for port, name, msg in errors[:30]:
            lines.append(f"• {port} {name}: {msg.splitlines()[0]}")
        extra = ""
        if len(errors) > 30:
            extra = f"\n… và {len(errors) - 30} lỗi khác"
        QMessageBox.warning(
            self,
            "Một số proxy lỗi",
            f"{len(errors)} proxy gặp lỗi:\n\n" + "\n".join(lines) + extra,
        )

    def _run_proxy(self, action: str, proxy_id: int, *, light: bool = False):
        proxy = next((p for p in self._proxies if p.id == proxy_id), None)
        name = proxy.name if proxy else f"Proxy #{proxy_id}"
        self._set_pending(proxy_id, action, name, light=light)
        self._inc_tasks()
        fn_map = {
            "start": self.controller.start_proxy,
            "stop": self.controller.stop_proxy,
            "restart": self.controller.restart_proxy,
            "rotate": self.controller.rotate_proxy,
            "check": self.controller.check_ip,
        }
        self.runner.run(f"proxy_{action}_{proxy_id}", fn_map[action], proxy_id)

    def _on_task_done(self, task_id: str, result):
        proxy_id = self._task_proxy_id(task_id)
        self._dec_tasks(proxy_id)
        if task_id.startswith("proxy_check"):
            ip = getattr(result, "public_ip", "?")
            country = getattr(result, "country", "?")
            if proxy_id is not None and proxy_id in self._bulk_check_pending:
                name = next(
                    (p.name for p in self._proxies if p.id == proxy_id),
                    f"#{proxy_id}",
                )
                port = next(
                    (p.port for p in self._proxies if p.id == proxy_id),
                    "?",
                )
                self._bulk_check_results.append(
                    (port, name, ip or "?", country or "-", None)
                )
                self._bulk_check_pending.discard(proxy_id)
                if not self._bulk_check_pending:
                    self._show_bulk_check_summary()
            else:
                QMessageBox.information(
                    self, "Check IP", f"IP: {ip}\nCountry: {country or '-'}"
                )
        elif task_id == "start_all":
            ok, err = result
            QMessageBox.information(self, "Mở", f"Đã mở: {ok}\nLỗi: {err}")
        elif task_id == "stop_all":
            QMessageBox.information(self, "Đóng", "Đã đóng tất cả proxy")
        elif task_id == "import":
            QMessageBox.information(self, "Import", f"Đã import {result} config(s)")
        elif task_id == "bulk_create":
            if isinstance(result, tuple):
                created, skipped = result
            else:
                created, skipped = result, 0
            if created:
                ports = [p.port for p in created]
                msg = f"Đã tạo {len(created)} proxy (port {min(ports)}–{max(ports)})"
                if skipped:
                    msg += f"\nBỏ qua {skipped} config đã có"
            elif skipped:
                msg = "Không tạo được proxy."
            else:
                msg = "Không có nhà máy nào để tạo proxy"
            QMessageBox.information(self, "Tạo Proxy", msg)
        elif task_id == "bulk_delete":
            for proxy_id in self._bulk_delete_ids:
                self._clear_pending(proxy_id)
            self._bulk_delete_ids = []
            deleted, errors = result
            msg = f"Đã xóa {deleted} proxy"
            if errors:
                msg += f" ({errors} lỗi)"
            QMessageBox.information(self, "Xóa Proxy", msg)
        elif task_id.startswith("delete_"):
            self.statusbar.showMessage("Đã xóa proxy", 3000)
        elif task_id == "update_proxy":
            self.statusbar.showMessage("Đã cập nhật proxy", 3000)
        # Đang bulk: debounce; xong hết thì _dec_tasks đã force refresh
        if self._active_tasks > 0:
            self._request_refresh()

    def _on_task_error(self, task_id: str, error: str):
        proxy_id = self._task_proxy_id(task_id)
        if task_id == "bulk_delete":
            for pid in self._bulk_delete_ids:
                self._clear_pending(pid)
            self._bulk_delete_ids = []

        if task_id.startswith("proxy_check") and proxy_id is not None and proxy_id in self._bulk_check_pending:
            name = next((p.name for p in self._proxies if p.id == proxy_id), f"#{proxy_id}")
            port = next((p.port for p in self._proxies if p.id == proxy_id), "?")
            self._bulk_check_results.append((port, name, "—", "—", error or "Lỗi"))
            self._bulk_check_pending.discard(proxy_id)
            self._dec_tasks(proxy_id)
            if not self._bulk_check_pending:
                self._show_bulk_check_summary()
            else:
                self._request_refresh()
            return

        # Bulk mở/đóng: gom lỗi, không popup từng cái (tránh spam)
        if self._bulk_op_active and task_id.startswith("proxy_"):
            name = next((p.name for p in self._proxies if p.id == proxy_id), f"#{proxy_id}")
            port = next((p.port for p in self._proxies if p.id == proxy_id), "?")
            self._bulk_op_errors.append(
                (port, name, self._friendly_task_error(error or "Lỗi"))
            )
            self._dec_tasks(proxy_id)
            return

        self._dec_tasks(proxy_id)
        msg = self._friendly_task_error(error or "Lỗi")
        QMessageBox.warning(self, "Lỗi", msg)
        if self._active_tasks > 0:
            self._request_refresh()
        else:
            self._request_refresh(force=True)

    def _show_bulk_check_summary(self):
        rows = list(self._bulk_check_results)
        self._bulk_check_results = []
        self._bulk_check_pending = set()
        if not rows:
            return
        ok = sum(1 for r in rows if not r[4])
        fail = len(rows) - ok
        lines = []
        for port, name, ip, country, err in rows:
            if err:
                short = (err or "").split("\n")[0][:120]
                lines.append(f"• {port} {name}: LỖI — {short}")
            else:
                lines.append(f"• {port} {name}: {ip} ({country})")
        body = "\n".join(lines)

        dlg = QDialog(self)
        dlg.setWindowTitle("Check IP hàng loạt")
        dlg.setModal(True)
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None
        max_h = int(avail.height() * 0.72) if avail else 560
        max_w = min(720, int(avail.width() * 0.85)) if avail else 640
        dlg.setMinimumWidth(420)
        dlg.setMaximumHeight(max_h)
        dlg.resize(min(560, max_w), min(420, max_h))

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        summary = QLabel(f"Xong: {ok} OK · {fail} lỗi")
        summary.setStyleSheet("font-weight:800; font-size:14px; color:#1d4ed8;")
        lay.addWidget(summary)

        text = QTextEdit()
        text.setReadOnly(True)
        text.setPlainText(body)
        text.setLineWrapMode(QTextEdit.WidgetWidth)
        text.setMinimumHeight(160)
        text.setMaximumHeight(max(200, max_h - 140))
        text.setStyleSheet(
            "QTextEdit { background:#ffffff; color:#0f172a; border:1.5px solid #cbd5e1;"
            " border-radius:8px; padding:8px; font-size:13px; font-weight:500; }"
        )
        lay.addWidget(text, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_ok = QPushButton("Đóng")
        btn_ok.setDefault(True)
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setStyleSheet(
            "QPushButton { background:#2563eb; color:#ffffff; font-weight:700;"
            " border:1.5px solid #1d4ed8; border-radius:6px; padding:8px 18px; font-size:13px; }"
            "QPushButton:hover { background:#1d4ed8; }"
        )
        btn_ok.clicked.connect(dlg.accept)
        btn_row.addWidget(btn_ok)
        lay.addLayout(btn_row)

        dlg.exec_()
        self._request_refresh()

    def _task_proxy_id(self, task_id: str) -> int | None:
        if task_id.startswith("proxy_"):
            parts = task_id.split("_")
            if parts and parts[-1].isdigit():
                return int(parts[-1])
        if task_id.startswith("delete_"):
            return int(task_id.replace("delete_", ""))
        return None

    def _proxy_gpm_url(self, p, kind: str = "socks") -> str:
        if kind == "http":
            return getattr(p, "gpm_http_proxy_url", None) or getattr(
                p, "http_proxy_url", p.proxy_url
            )
        return getattr(p, "gpm_proxy_url", None) or p.proxy_url

    def _copy_proxy(self, p, kind: str = "socks"):
        url = self._proxy_gpm_url(p, kind)
        QApplication.clipboard().setText(url)
        label = "HTTP" if kind == "http" else "SOCKS5"
        self.statusbar.showMessage(f"Đã copy ({label}): {url}", 8000)

    def copy_selected(self):
        proxy_ids = self._selected_proxy_ids()
        if not proxy_ids:
            QMessageBox.information(
                self,
                "Copy Proxy",
                "Bôi đen một hoặc nhiều dòng rồi bấm 'Copy chọn'.\n"
                "Mặc định copy SOCKS5. Muốn HTTP: dùng nút HTTP trên từng dòng.",
            )
            return

        id_order = {pid: i for i, pid in enumerate(proxy_ids)}
        proxies = sorted(
            (p for p in self._proxies if p.id in id_order),
            key=lambda p: id_order[p.id],
        )
        urls = [self._proxy_gpm_url(p, "socks") for p in proxies]
        text = "\n".join(urls)
        QApplication.clipboard().setText(text)
        self.statusbar.showMessage(f"Đã copy {len(urls)} proxy SOCKS5 (GPM)", 8000)

    def _edit_proxy(self, p):
        dlg = EditProxyDialog(self.controller, p, self)
        if dlg.exec_() == EditProxyDialog.Accepted:
            self._inc_tasks()
            self.runner.run(
                "update_proxy",
                self.controller.update_proxy,
                p.id,
                dlg.get_update(),
            )

    def _selected_proxy_ids(self) -> list[int]:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        ids: list[int] = []
        seen: set[int] = set()
        for row in rows:
            item = self.table.item(row, COL_PORT)
            if not item:
                continue
            proxy_id = item.data(Qt.UserRole)
            if proxy_id and proxy_id not in seen:
                seen.add(proxy_id)
                ids.append(proxy_id)
        return ids

    def delete_selected(self):
        proxy_ids = self._selected_proxy_ids()
        if not proxy_ids:
            QMessageBox.information(
                self, "Xóa Proxy",
                "Bôi đen một hoặc nhiều dòng trong bảng rồi bấm 'Xóa chọn'.\n"
                "Giữ Ctrl để chọn nhiều dòng, Shift để chọn liên tiếp.",
            )
            return

        n = len(proxy_ids)
        reply = QMessageBox.question(
            self,
            "Xác nhận",
            f"Xóa {n} proxy đã chọn?\nProxy đang chạy sẽ được dừng trước.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        for proxy_id in proxy_ids:
            proxy = next((p for p in self._proxies if p.id == proxy_id), None)
            self._set_pending(proxy_id, "delete", proxy.name if proxy else "")

        self._bulk_delete_ids = proxy_ids
        self._set_global_pending("bulk_delete")
        self._inc_tasks()
        self.runner.run("bulk_delete", self.controller.delete_proxies, proxy_ids)

    def _delete_proxy(self, proxy_id: int):
        reply = QMessageBox.question(
            self, "Xác nhận", "Xóa proxy này?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        proxy = next((p for p in self._proxies if p.id == proxy_id), None)
        self._set_pending(proxy_id, "delete", proxy.name if proxy else "")
        self._inc_tasks()
        self.runner.run(f"delete_{proxy_id}", self.controller.delete_proxy, proxy_id)

    def import_configs(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Import VPN Config", "",
            "OpenVPN (*.ovpn);;Config (*.conf);;All (*.*)",
        )
        if not paths:
            return
        self._set_global_pending("import")
        self._inc_tasks()
        self.runner.run("import", self.controller.import_configs, paths)

    def create_proxy_wizard(self):
        user_ok, pass_ok = self._provider_cred_flags(self._active_provider)
        if not (user_ok and pass_ok):
            QMessageBox.warning(
                self,
                "Chưa có key",
                f"Hãy chọn {provider_label(self._active_provider)}, "
                "nhập username/password rồi bấm Lưu key trước.",
            )
            return
        entries = self._selected_factory_entries()
        if not entries:
            QMessageBox.warning(
                self,
                "Chưa chọn nhà máy",
                "Hãy chọn Quốc gia (có cờ) rồi chọn một hoặc nhiều Nhà máy (UDP).",
            )
            return
        self._set_global_pending("bulk_create")
        self._inc_tasks()
        self.runner.run(
            "bulk_create",
            self.controller.create_proxies_from_catalog,
            self._active_provider,
            entries,
        )

    def bulk_create(self):
        """Legacy: giữ shortcut cũ nếu cần — chuyển sang wizard."""
        self.create_proxy_wizard()

    def start_selected(self):
        proxy_ids = self._selected_proxy_ids()
        if not proxy_ids:
            QMessageBox.information(
                self,
                "Mở",
                "Bôi đen một hoặc nhiều dòng rồi bấm Mở.",
            )
            return
        light = len(proxy_ids) > 1
        if light:
            self._begin_bulk_progress(len(proxy_ids), "Đang mở")
        self.table.setUpdatesEnabled(False)
        try:
            for proxy_id in proxy_ids:
                self._run_proxy("start", proxy_id, light=light)
        finally:
            self.table.setUpdatesEnabled(True)
        n = len(proxy_ids)
        if n > 3:
            self.statusbar.showMessage(
                f"Đang mở {n} proxy (tối đa 3 cùng lúc)…",
                12000,
            )
        else:
            self.statusbar.showMessage(f"Đang mở {n} proxy đã chọn…", 5000)

    def stop_selected(self):
        proxy_ids = self._selected_proxy_ids()
        if not proxy_ids:
            QMessageBox.information(
                self,
                "Đóng",
                "Bôi đen một hoặc nhiều dòng rồi bấm Đóng.",
            )
            return
        light = len(proxy_ids) > 1
        if light:
            self._begin_bulk_progress(len(proxy_ids), "Đang đóng")
        self.table.setUpdatesEnabled(False)
        try:
            for proxy_id in proxy_ids:
                self._run_proxy("stop", proxy_id, light=light)
        finally:
            self.table.setUpdatesEnabled(True)
        n = len(proxy_ids)
        if n > 3:
            self.statusbar.showMessage(
                f"Đang đóng {n} proxy (tối đa 3 cùng lúc)…",
                10000,
            )
        else:
            self.statusbar.showMessage(f"Đang đóng {n} proxy đã chọn…", 5000)

    def check_selected(self):
        """Check IP hàng loạt cho các dòng đang chọn."""
        proxy_ids = self._selected_proxy_ids()
        if not proxy_ids:
            QMessageBox.information(
                self,
                "Check IP",
                "Bôi đen một hoặc nhiều dòng rồi bấm Check IP.",
            )
            return
        running_ids = [
            p.id
            for p in self._proxies
            if p.id in proxy_ids and p.status == ProxyStatus.RUNNING
        ]
        if not running_ids:
            QMessageBox.information(
                self,
                "Check IP",
                "Chỉ check được proxy đang chạy (running).\n"
                "Bật proxy trước rồi chọn lại.",
            )
            return
        self._bulk_check_pending = set(running_ids)
        self._bulk_check_results = []
        light = len(running_ids) > 1
        if light:
            self._begin_bulk_progress(len(running_ids), "Check IP")
        self.table.setUpdatesEnabled(False)
        try:
            for proxy_id in running_ids:
                self._run_proxy("check", proxy_id, light=light)
        finally:
            self.table.setUpdatesEnabled(True)
        self.statusbar.showMessage(
            f"Đang check IP {len(running_ids)} proxy "
            f"(tối đa 3 cùng lúc)…",
            12000,
        )

    def start_all(self):
        self._set_global_pending("start_all")
        self._inc_tasks()
        self.runner.run("start_all", self.controller.start_all)

    def stop_all(self):
        self._set_global_pending("stop_all")
        self._inc_tasks()
        self.runner.run("stop_all", self._do_stop_all)

    def _do_stop_all(self):
        self.controller.stop_all()
        return True

    def closeEvent(self, event: QCloseEvent):
        running = [p for p in self._proxies if p.status == ProxyStatus.RUNNING]
        if running:
            names = ", ".join(p.name for p in running[:3])
            if len(running) > 3:
                names += f" +{len(running) - 3}"
            reply = QMessageBox.question(
                self,
                "Thoát app",
                f"Đang có {len(running)} proxy chạy ({names}).\n\n"
                "Tắt app sẽ DỪNG HẾT proxy — không chạy ngầm.\n\n"
                "Thoát?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if reply != QMessageBox.Yes:
                event.ignore()
                return
            self.statusbar.showMessage("Đang đóng proxy ngay…")
            QApplication.processEvents()
            try:
                self.controller.stop_all()
            except Exception:
                pass
            self.statusbar.showMessage("Đã đóng hết proxy", 2000)
        try:
            from app.local_api import stop_local_api

            stop_local_api()
        except Exception:
            pass
        event.accept()
