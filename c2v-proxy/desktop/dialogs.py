from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.config import settings
from app.models import ProxyMode
from app.ovpn_catalog import (
    PROVIDER_DISPLAY,
    list_countries,
    list_factories,
    list_providers_available,
    list_servers,
)
from app.schemas import ProxyOut, ProxyUpdate
from app.services.vpn_service import is_ugly_proxy_name, suggest_proxy_name
from app.settings_store import mask_saved_value
from app.vpn_credentials import (
    VPN_PROVIDER_EXPRESS,
    VPN_PROVIDER_NORD,
    VPN_PROVIDER_PIA,
    VPN_PROVIDER_SURFSHARK,
)
from desktop.theme import APP_NAME


def _cred_row(layout, title, set_user, set_pass, user_attr, pass_attr, placeholder_brand):
    sep = QLabel(f"— {title} —")
    sep.setStyleSheet("color: #1e293b; font-size: 12.5px; font-weight: 700; margin-top: 8px;")
    layout.addRow(sep)

    if set_user:
        hint = QLabel(f"✓ Đã lưu: {mask_saved_value(getattr(settings, user_attr))}")
        hint.setStyleSheet("color: #15803d; font-size: 12px; font-weight: 700;")
    else:
        hint = QLabel(f"Chưa lưu {placeholder_brand} credentials")
        hint.setStyleSheet("color: #b45309; font-size: 12px; font-weight: 700;")
    hint.setWordWrap(True)
    layout.addRow(hint)

    user = QLineEdit()
    user.setPlaceholderText(
        f"{placeholder_brand} username" if not set_user else "Để trống = giữ username đã lưu"
    )
    layout.addRow(f"{placeholder_brand} Username:", user)

    pwd = QLineEdit()
    pwd.setEchoMode(QLineEdit.Password)
    pwd.setPlaceholderText(
        f"{placeholder_brand} password" if not set_pass else "Để trống = giữ password đã lưu"
    )
    layout.addRow(f"{placeholder_brand} Password:", pwd)
    return user, pwd


class SettingsDialog(QDialog):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(f"{APP_NAME} — Settings")
        self.setMinimumWidth(540)

        s = controller.get_settings()
        layout = QFormLayout(self)

        self.vpn_user, self.vpn_pass = _cred_row(
            layout,
            "NordVPN",
            s.vpn_username_set,
            s.vpn_password_set,
            "vpn_username",
            "vpn_password",
            "NordVPN",
        )
        self.surfshark_user, self.surfshark_pass = _cred_row(
            layout,
            "Surfshark",
            s.surfshark_vpn_username_set,
            s.surfshark_vpn_password_set,
            "surfshark_vpn_username",
            "surfshark_vpn_password",
            "Surfshark",
        )
        self.pia_user, self.pia_pass = _cred_row(
            layout,
            "PIA (Private Internet Access)",
            s.pia_vpn_username_set,
            s.pia_vpn_password_set,
            "pia_vpn_username",
            "pia_vpn_password",
            "PIA",
        )
        self.express_user, self.express_pass = _cred_row(
            layout,
            "ExpressVPN (Manual OpenVPN)",
            s.express_vpn_username_set,
            s.express_vpn_password_set,
            "express_vpn_username",
            "express_vpn_password",
            "ExpressVPN",
        )

        proxy_sep = QLabel("— Proxy local (GPM) —")
        proxy_sep.setStyleSheet("color: #1e293b; font-size: 12.5px; font-weight: 700; margin-top: 8px;")
        layout.addRow(proxy_sep)

        self.proxy_user = QLineEdit(s.default_proxy_user)
        layout.addRow("Proxy Username:", self.proxy_user)

        self.proxy_pass = QLineEdit(s.default_proxy_pass)
        self.proxy_pass.setEchoMode(QLineEdit.Password)
        layout.addRow("Proxy Password:", self.proxy_pass)

        self.allow_lan = QCheckBox("Cho phép máy khác trong mạng LAN dùng proxy")
        self.allow_lan.setToolTip(
            "Bật: thiết bị cùng Wi‑Fi có thể kết nối qua IP máy này.\n"
            "Tắt: chỉ máy đang chạy app (127.0.0.1) mới dùng được."
        )
        self.allow_lan.setChecked(s.allow_lan)
        layout.addRow(self.allow_lan)

        info = QLabel(
            f"LAN IP: {s.lan_ip}  |  Docker: {'OK' if s.docker_available else 'Không có'}\n"
            "Tạo proxy: chọn Nhà cung cấp → Quốc gia → Nhà máy (UDP)."
        )
        info.setStyleSheet("color: #334155; font-size: 12px; font-weight: 600;")
        info.setWordWrap(True)
        layout.addRow(info)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save(self):
        self.controller.update_settings(
            vpn_username=self.vpn_user.text() or None,
            vpn_password=self.vpn_pass.text() or None,
            surfshark_vpn_username=self.surfshark_user.text() or None,
            surfshark_vpn_password=self.surfshark_pass.text() or None,
            pia_vpn_username=self.pia_user.text() or None,
            pia_vpn_password=self.pia_pass.text() or None,
            express_vpn_username=self.express_user.text() or None,
            express_vpn_password=self.express_pass.text() or None,
            default_proxy_user=self.proxy_user.text(),
            default_proxy_pass=self.proxy_pass.text(),
            allow_lan=self.allow_lan.isChecked(),
        )


class CreateProxyDialog(QDialog):
    """Quốc gia → Nhà máy (UDP). Provider đã chọn sẵn trên màn hình chính."""

    def __init__(self, controller, parent=None, fixed_provider: str | None = None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(f"{APP_NAME} — Tạo proxy")
        self.setMinimumSize(920, 560)
        self.resize(980, 600)
        self._provider = fixed_provider or VPN_PROVIDER_PIA
        self._country_code = ""
        self.selected_entries: list[dict] = []
        self._fixed = bool(fixed_provider)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 16)
        root.setSpacing(12)

        head = QLabel(f"Chọn máy chủ — {PROVIDER_DISPLAY.get(self._provider, self._provider)}")
        head.setObjectName("pageTitle")
        root.addWidget(head)
        steps = QLabel("① Quốc gia  →  ② Nhà máy UDP  →  Tạo proxy")
        steps.setObjectName("wizardStepActive")
        root.addWidget(steps)

        row = QHBoxLayout()
        row.addWidget(QLabel("Nhà cung cấp:"))
        self.provider = QComboBox()
        for pid, label, count in list_providers_available():
            self.provider.addItem(f"{label}  ({count} UDP)", pid)
        # chọn provider đã cố định / ưu tiên PIA
        target = self._provider
        for i in range(self.provider.count()):
            if self.provider.itemData(i) == target:
                self.provider.setCurrentIndex(i)
                break
        self.provider.currentIndexChanged.connect(self._on_provider)
        if self._fixed:
            self.provider.setEnabled(False)
        row.addWidget(self.provider, 1)
        self.cred_status = QLabel("")
        self.cred_status.setStyleSheet("color: #334155; font-size: 12px; font-weight: 600;")
        row.addWidget(self.cred_status)
        root.addLayout(row)

        split = QSplitter(Qt.Horizontal)

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.addWidget(QLabel("Quốc gia"))
        self.country_filter = QLineEdit()
        self.country_filter.setPlaceholderText("Lọc quốc gia…")
        self.country_filter.textChanged.connect(self._filter_countries)
        left_l.addWidget(self.country_filter)
        self.countries = QListWidget()
        self.countries.currentItemChanged.connect(self._on_country)
        left_l.addWidget(self.countries)
        split.addWidget(left)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.addWidget(QLabel("Nhà máy (UDP)"))
        factory_btns = QHBoxLayout()
        btn_all = QPushButton("Chọn tất cả")
        btn_all.clicked.connect(self._select_all_factories)
        btn_none = QPushButton("Bỏ chọn")
        btn_none.clicked.connect(lambda: self.factories.clearSelection())
        factory_btns.addWidget(btn_all)
        factory_btns.addWidget(btn_none)
        factory_btns.addStretch()
        right_l.addLayout(factory_btns)
        self.factories = QListWidget()
        self.factories.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.factories.itemSelectionChanged.connect(self._update_count)
        right_l.addWidget(self.factories)
        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        root.addWidget(split, 1)

        foot = QHBoxLayout()
        self.count_lbl = QLabel("Đã chọn: 0 nhà máy")
        self.count_lbl.setStyleSheet("color: #1d4ed8; font-weight: 700; font-size: 13px;")
        foot.addWidget(self.count_lbl)
        foot.addStretch()
        cancel = QPushButton("Hủy")
        cancel.clicked.connect(self.reject)
        create = QPushButton("Tạo proxy")
        create.setObjectName("btnCreate")
        create.setCursor(Qt.PointingHandCursor)
        create.clicked.connect(self._accept_create)
        foot.addWidget(cancel)
        foot.addWidget(create)
        root.addLayout(foot)

        self._all_countries: list[tuple[str, str, int]] = []
        if self.provider.count():
            self._on_provider()

    def _provider_id(self) -> str:
        return self.provider.currentData() or VPN_PROVIDER_PIA

    def _cred_ok(self, provider: str) -> bool:
        s = self.controller.get_settings()
        if provider == VPN_PROVIDER_NORD:
            return s.vpn_username_set and s.vpn_password_set
        if provider == VPN_PROVIDER_SURFSHARK:
            return s.surfshark_vpn_username_set and s.surfshark_vpn_password_set
        if provider == VPN_PROVIDER_PIA:
            return s.pia_vpn_username_set and s.pia_vpn_password_set
        if provider == VPN_PROVIDER_EXPRESS:
            return s.express_vpn_username_set and s.express_vpn_password_set
        return True

    def _on_provider(self):
        pid = self._provider_id()
        label = PROVIDER_DISPLAY.get(pid, pid)
        if self._cred_ok(pid):
            self.cred_status.setText(f"✓ {label} sẵn sàng")
            self.cred_status.setStyleSheet("color: #15803d; font-size: 12px; font-weight: 700;")
        else:
            self.cred_status.setText(f"⚠ Thiếu credentials {label}")
            self.cred_status.setStyleSheet("color: #b45309; font-size: 12px; font-weight: 700;")

        self._all_countries = list_countries(pid)
        self._filter_countries()
        self.factories.clear()
        self._update_count()

    def _filter_countries(self):
        q = (self.country_filter.text() or "").strip().lower()
        self.countries.blockSignals(True)
        self.countries.clear()
        for code, name, n in self._all_countries:
            if q and q not in name.lower() and q not in code.lower():
                continue
            item = QListWidgetItem(f"{name}  ({n})")
            item.setData(Qt.UserRole, code)
            self.countries.addItem(item)
        self.countries.blockSignals(False)
        if self.countries.count():
            self.countries.setCurrentRow(0)
        else:
            self.factories.clear()

    def _on_country(self, current, _previous):
        self.factories.clear()
        if not current:
            self._update_count()
            return
        code = current.data(Qt.UserRole)
        for srv in list_factories(self._provider_id(), code):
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
            self.factories.addItem(item)
        self._update_count()

    def _select_all_factories(self):
        self.factories.selectAll()

    def _update_count(self):
        n = len(self.factories.selectedItems())
        self.count_lbl.setText(f"Đã chọn: {n} nhà máy")

    def _accept_create(self):
        items = self.factories.selectedItems()
        if not items:
            QMessageBox.warning(self, "Chưa chọn", "Hãy chọn ít nhất 1 nhà máy (UDP).")
            return
        pid = self._provider_id()
        if not self._cred_ok(pid):
            reply = QMessageBox.question(
                self,
                "Thiếu credentials",
                f"Chưa lưu credentials cho {PROVIDER_DISPLAY.get(pid)}.\n"
                "Vẫn tạo proxy? (Start sẽ lỗi cho đến khi nhập key trên màn hình chính)",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
        self.selected_entries = [it.data(Qt.UserRole) for it in items]
        self._provider = pid
        self.accept()

    def result_payload(self) -> tuple[str, list[dict]]:
        return self._provider, self.selected_entries


class EditProxyDialog(QDialog):
    def __init__(self, controller, proxy: ProxyOut, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.proxy = proxy

        nice_name = suggest_proxy_name(
            proxy.vpn_provider or "nord",
            getattr(proxy, "config_country", None) or proxy.country,
            getattr(proxy, "factory_label", None),
        )
        shown_name = nice_name if is_ugly_proxy_name(proxy.name) else (proxy.name or nice_name)

        self.setWindowTitle(f"Sửa proxy — {shown_name}")
        self.setMinimumWidth(640)
        self.resize(720, 760)

        layout = QFormLayout(self)
        layout.setSpacing(10)

        self.name = QLineEdit(shown_name)
        self.name.setPlaceholderText("Ví dụ: Surfshark · Pakistan · PK-KHI")
        layout.addRow("Tên:", self.name)
        name_hint = QLabel("Tên gọn theo NCC · Quốc gia · Nhà máy (không lấy tên file .ovpn).")
        name_hint.setStyleSheet("color:#334155; font-size:12px; font-weight:600;")
        name_hint.setWordWrap(True)
        layout.addRow("", name_hint)

        self.mode = QComboBox()
        self.mode.addItem("Cố định (Static)", ProxyMode.STATIC)
        self.mode.addItem("Xoay server (Rotate)", ProxyMode.ROTATE)
        self.mode.setCurrentIndex(0 if proxy.mode == ProxyMode.STATIC else 1)
        self.mode.currentIndexChanged.connect(self._toggle_rotate)
        layout.addRow("Chế độ:", self.mode)

        # —— Chu kỳ xoay (giây / phút / giờ) ——
        interval_row = QWidget()
        interval_l = QHBoxLayout(interval_row)
        interval_l.setContentsMargins(0, 0, 0, 0)
        interval_l.setSpacing(6)
        self.btn_interval_minus = QPushButton("−")
        self.btn_interval_minus.setObjectName("btnIntervalStep")
        self.btn_interval_minus.setFixedSize(36, 36)
        self.btn_interval_minus.setCursor(Qt.PointingHandCursor)
        self.btn_interval_minus.setToolTip("Giảm")
        self.rotate_value = QSpinBox()
        self.rotate_value.setRange(1, 10080)
        self.rotate_value.setAlignment(Qt.AlignCenter)
        self.rotate_value.setButtonSymbols(QSpinBox.NoButtons)
        self.btn_interval_plus = QPushButton("+")
        self.btn_interval_plus.setObjectName("btnIntervalStep")
        self.btn_interval_plus.setFixedSize(36, 36)
        self.btn_interval_plus.setCursor(Qt.PointingHandCursor)
        self.btn_interval_plus.setToolTip("Tăng")
        self.rotate_unit = QComboBox()
        self.rotate_unit.addItem("giây", "sec")
        self.rotate_unit.addItem("phút", "min")
        self.rotate_unit.addItem("giờ", "hour")
        sec = getattr(proxy, "rotate_interval_seconds", None) or max(
            60, (proxy.rotate_interval_minutes or 10) * 60
        )
        if sec % 3600 == 0 and sec >= 3600:
            self.rotate_unit.setCurrentIndex(2)
            self.rotate_value.setValue(sec // 3600)
        elif sec % 60 == 0:
            self.rotate_unit.setCurrentIndex(1)
            self.rotate_value.setValue(max(1, sec // 60))
        else:
            self.rotate_unit.setCurrentIndex(0)
            self.rotate_value.setValue(max(30, sec))
        self.btn_interval_minus.clicked.connect(
            lambda: self.rotate_value.setValue(self.rotate_value.value() - 1)
        )
        self.btn_interval_plus.clicked.connect(
            lambda: self.rotate_value.setValue(self.rotate_value.value() + 1)
        )
        interval_l.addWidget(self.btn_interval_minus)
        interval_l.addWidget(self.rotate_value, 1)
        interval_l.addWidget(self.btn_interval_plus)
        interval_l.addWidget(self.rotate_unit)
        layout.addRow("Thời gian xoay:", interval_row)
        hint = QLabel("Ví dụ: 30 giây · 5 phút · 1 giờ — chỉnh tự do, không cố định 10 phút.")
        hint.setStyleSheet("color:#334155; font-size:12px; font-weight:600;")
        hint.setWordWrap(True)
        layout.addRow("", hint)

        # —— Chiến lược xoay ——
        strat_box = QWidget()
        strat_l = QVBoxLayout(strat_box)
        strat_l.setContentsMargins(0, 0, 0, 0)
        strat_l.setSpacing(6)
        self.strategy_group = QButtonGroup(self)
        self.radio_random = QRadioButton("Ngẫu nhiên — đổi sang nhà máy bất kỳ của nhà cung cấp")
        self.radio_pool = QRadioButton("Chọn nhà máy — xoay lần lượt trong danh sách bạn chọn")
        self.radio_random.setCursor(Qt.PointingHandCursor)
        self.radio_pool.setCursor(Qt.PointingHandCursor)
        self.strategy_group.addButton(self.radio_random)
        self.strategy_group.addButton(self.radio_pool)
        strategy = (getattr(proxy, "rotate_strategy", None) or "random").lower()
        pool = list(getattr(proxy, "rotate_pool", None) or [])
        if strategy == "pool" or (pool and strategy != "random"):
            self.radio_pool.setChecked(True)
        else:
            self.radio_random.setChecked(True)
        self.radio_random.toggled.connect(self._on_strategy_clicked)
        self.radio_pool.toggled.connect(self._on_strategy_clicked)
        strat_l.addWidget(self.radio_random)
        strat_l.addWidget(self.radio_pool)
        tip_mode = QLabel("Muốn xoay: chọn một cách bên trên (sẽ tự đổi Chế độ → Xoay server).")
        tip_mode.setStyleSheet("color:#334155; font-size:12px; font-weight:600;")
        tip_mode.setWordWrap(True)
        strat_l.addWidget(tip_mode)
        layout.addRow("Cách xoay:", strat_box)

        self._original_provider = proxy.vpn_provider
        self.vpn_provider = QComboBox()
        self.vpn_provider.addItem("NordVPN", VPN_PROVIDER_NORD)
        self.vpn_provider.addItem("Surfshark", VPN_PROVIDER_SURFSHARK)
        self.vpn_provider.addItem("PIA", VPN_PROVIDER_PIA)
        self.vpn_provider.addItem("ExpressVPN", VPN_PROVIDER_EXPRESS)
        for i in range(self.vpn_provider.count()):
            if self.vpn_provider.itemData(i) == proxy.vpn_provider:
                self.vpn_provider.setCurrentIndex(i)
                break
        # Proxy cũ từng là "custom" → mặc định Surfshark
        if proxy.vpn_provider not in (
            VPN_PROVIDER_NORD,
            VPN_PROVIDER_SURFSHARK,
            VPN_PROVIDER_PIA,
            VPN_PROVIDER_EXPRESS,
        ):
            self.vpn_provider.setCurrentIndex(
                self.vpn_provider.findData(VPN_PROVIDER_SURFSHARK)
            )
            self._original_provider = VPN_PROVIDER_SURFSHARK
        self.vpn_provider.currentIndexChanged.connect(self._on_provider_changed)
        layout.addRow("Nhà cung cấp VPN:", self.vpn_provider)
        self.lbl_provider_warn = QLabel(
            "Rotate chỉ trong 1 nhà cung cấp. Đổi NCC = đổi hẳn proxy đó "
            "(dùng key + nhà máy của NCC mới), không trộn Surfshark + Nord trên cùng 1 proxy."
        )
        self.lbl_provider_warn.setStyleSheet("color:#334155; font-size:12px; font-weight:600;")
        self.lbl_provider_warn.setWordWrap(True)
        layout.addRow("", self.lbl_provider_warn)

        # —— Chọn nhà máy (pool) ——
        self.pool_panel = QWidget()
        self.pool_panel.setMinimumHeight(280)
        pool_l = QVBoxLayout(self.pool_panel)
        pool_l.setContentsMargins(0, 0, 0, 0)
        pool_l.setSpacing(6)
        pool_l.addWidget(QLabel("Quốc gia → tick ≥ 2 nhà máy (có thể chọn nhiều nước):"))
        split = QSplitter(Qt.Horizontal)
        split.setMinimumHeight(220)
        self.pool_countries = QListWidget()
        self.pool_countries.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pool_countries.setTextElideMode(Qt.ElideRight)
        self.pool_countries.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.pool_countries.currentItemChanged.connect(self._on_pool_country)
        split.addWidget(self.pool_countries)
        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        self.pool_factories = QListWidget()
        self.pool_factories.setSelectionMode(QAbstractItemView.NoSelection)
        self.pool_factories.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pool_factories.setTextElideMode(Qt.ElideRight)
        self.pool_factories.itemChanged.connect(self._on_factory_item_changed)
        btns = QHBoxLayout()
        btn_all = QPushButton("Tick tất cả (nước này)")
        btn_all.clicked.connect(self._check_all_factories)
        btn_none = QPushButton("Bỏ tick (nước này)")
        btn_none.clicked.connect(self._uncheck_all_factories)
        btns.addWidget(btn_all)
        btns.addWidget(btn_none)
        btns.addStretch()
        right_l.addLayout(btns)
        hint_fac = QLabel("Bấm ô vuông bên trái mỗi nhà máy để chọn / bỏ chọn.")
        hint_fac.setStyleSheet("color:#334155; font-size:12px; font-weight:600;")
        hint_fac.setWordWrap(True)
        right_l.addWidget(hint_fac)
        right_l.addWidget(self.pool_factories, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([240, 320])
        pool_l.addWidget(split, 1)
        self.pool_count = QLabel("Đã chọn: 0 nhà máy (mọi quốc gia)")
        self.pool_count.setStyleSheet("color:#1d4ed8; font-weight:800; font-size:13px;")
        self.pool_count.setWordWrap(True)
        self.pool_count.setMinimumHeight(40)
        pool_l.addWidget(self.pool_count)
        layout.addRow(self.pool_panel)
        self._selected_pool_paths: set[str] = set()
        self._path_meta: dict[str, dict] = {}
        for e in pool:
            path = e.get("path") or ""
            if path:
                self._selected_pool_paths.add(path)
                self._path_meta[path] = e
        self._pool_ui_ready = False
        self._pool_ui_provider = ""
        self._path_to_cc: dict[str, str] = {}
        # Không scan catalog lúc mở dialog (tránh đơ) — load khi cần panel pool

        self.proxy_user = QLineEdit(proxy.proxy_username)
        layout.addRow("User proxy:", self.proxy_user)

        self.proxy_pass = QLineEdit(proxy.proxy_password)
        self.proxy_pass.setEchoMode(QLineEdit.Password)
        layout.addRow("Mật khẩu proxy:", self.proxy_pass)

        self.allow_lan = QCheckBox("Cho phép máy khác trong mạng LAN dùng proxy")
        self.allow_lan.setToolTip(
            "Bật: thiết bị cùng Wi‑Fi có thể kết nối qua IP máy này.\n"
            "Tắt: chỉ máy đang chạy app (127.0.0.1) mới dùng được."
        )
        self.allow_lan.setChecked(proxy.allow_lan)
        layout.addRow(self.allow_lan)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Lưu")
        buttons.button(QDialogButtonBox.Cancel).setText("Hủy")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

        self._toggle_rotate()
        self._toggle_strategy()

    def _provider_id(self) -> str:
        combo = getattr(self, "vpn_provider", None)
        if combo is not None and combo.currentData():
            return combo.currentData()
        return getattr(self.proxy, "vpn_provider", None) or "nord"

    def _ensure_pool_catalog(self):
        provider = self._provider_id()
        if self._pool_ui_ready and self._pool_ui_provider == provider:
            return
        self._path_to_cc = {}
        for s in list_servers(provider):
            self._path_to_cc[s.path] = s.country_code
            if s.path not in self._path_meta:
                self._path_meta[s.path] = {
                    "path": s.path,
                    "factory_id": s.factory_id,
                    "country_code": s.country_code,
                    "country_name": s.country_name,
                    "display_name": s.display_name,
                    "filename": s.filename,
                }
        self._pool_ui_provider = provider
        self._pool_ui_ready = True

    def _ensure_pool_ui(self):
        """Load list quốc gia lần đầu khi hiện panel (không block lúc mở Sửa)."""
        need_reload = (not self._pool_ui_ready) or (
            self._pool_ui_provider != self._provider_id()
        )
        if not need_reload:
            self._update_pool_count()
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._ensure_pool_catalog()
            self._load_pool_countries()
            self._update_pool_count()
            # Mở sẵn quốc gia đã có tick
            if self._selected_pool_paths:
                want = {
                    self._path_to_cc.get(p)
                    or (self._path_meta.get(p) or {}).get("country_code")
                    for p in self._selected_pool_paths
                }
                want.discard(None)
                for i in range(self.pool_countries.count()):
                    if self.pool_countries.item(i).data(Qt.UserRole) in want:
                        self.pool_countries.setCurrentRow(i)
                        break
        finally:
            QApplication.restoreOverrideCursor()

    def _load_pool_countries(self):
        self.pool_countries.clear()
        for code, name, count in list_countries(self._provider_id()):
            item = QListWidgetItem(f"{name}  ({count})")
            item.setData(Qt.UserRole, code)
            item.setData(Qt.UserRole + 1, (name, count))
            self.pool_countries.addItem(item)
        self._refresh_country_labels()

    def _selected_count_by_country(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for path in self._selected_pool_paths:
            meta = self._path_meta.get(path) or {}
            cc = meta.get("country_code") or self._path_to_cc.get(path)
            if not cc:
                continue
            counts[cc] = counts.get(cc, 0) + 1
        return counts

    def _refresh_country_labels(self):
        by_cc = self._selected_count_by_country()
        for i in range(self.pool_countries.count()):
            item = self.pool_countries.item(i)
            code = item.data(Qt.UserRole)
            meta = item.data(Qt.UserRole + 1) or ("?", 0)
            name, total = meta
            sel = by_cc.get(code, 0)
            font = QFont()
            if sel:
                item.setText(f"✓ {name}  ×{sel}/{total}")
                item.setToolTip(f"{name}: đã chọn {sel}/{total} nhà máy")
                item.setForeground(QColor("#facc15"))
                font.setBold(True)
            else:
                item.setText(f"{name}  ({total})")
                item.setToolTip(f"{name}: {total} nhà máy — chưa chọn")
                item.setForeground(QColor("#f8fafc"))
                font.setBold(False)
            item.setFont(font)

    def _on_pool_country(self, current, _previous):
        self.pool_factories.blockSignals(True)
        self.pool_factories.clear()
        if not current:
            self.pool_factories.blockSignals(False)
            self._update_pool_count()
            return
        code = current.data(Qt.UserRole)
        for srv in list_factories(self._provider_id(), code):
            item = QListWidgetItem(srv.display_name.replace(" · UDP", ""))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            data = {
                "path": srv.path,
                "factory_id": srv.factory_id,
                "country_code": srv.country_code,
                "country_name": srv.country_name,
                "display_name": srv.display_name,
                "filename": srv.filename,
            }
            item.setData(Qt.UserRole, data)
            self._path_meta[srv.path] = data
            checked = srv.path in self._selected_pool_paths
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.pool_factories.addItem(item)
        self.pool_factories.blockSignals(False)
        self._update_pool_count()

    def _on_factory_item_changed(self, item: QListWidgetItem):
        data = item.data(Qt.UserRole) or {}
        path = data.get("path") or ""
        if not path:
            return
        self._path_meta[path] = data
        if item.checkState() == Qt.Checked:
            self._selected_pool_paths.add(path)
        else:
            self._selected_pool_paths.discard(path)
        self._update_pool_count()

    def _check_all_factories(self):
        self.pool_factories.blockSignals(True)
        for i in range(self.pool_factories.count()):
            item = self.pool_factories.item(i)
            item.setCheckState(Qt.Checked)
            data = item.data(Qt.UserRole) or {}
            path = data.get("path") or ""
            if path:
                self._selected_pool_paths.add(path)
                self._path_meta[path] = data
        self.pool_factories.blockSignals(False)
        self._update_pool_count()

    def _uncheck_all_factories(self):
        self.pool_factories.blockSignals(True)
        for i in range(self.pool_factories.count()):
            item = self.pool_factories.item(i)
            item.setCheckState(Qt.Unchecked)
            data = item.data(Qt.UserRole) or {}
            path = data.get("path") or ""
            if path:
                self._selected_pool_paths.discard(path)
        self.pool_factories.blockSignals(False)
        self._update_pool_count()

    def _remember_factory_selection(self):
        for i in range(self.pool_factories.count()):
            item = self.pool_factories.item(i)
            data = item.data(Qt.UserRole) or {}
            path = data.get("path") or ""
            if not path:
                continue
            self._path_meta[path] = data
            if item.checkState() == Qt.Checked:
                self._selected_pool_paths.add(path)
            else:
                self._selected_pool_paths.discard(path)

    def _update_pool_count(self):
        if self.pool_countries.count() == 0:
            n = len(self._selected_pool_paths)
            self.pool_count.setText(f"Đã chọn: {n} nhà máy (mọi quốc gia)")
            return
        self._refresh_country_labels()
        n = len(self._selected_pool_paths)
        by_cc = self._selected_count_by_country()
        if by_cc:
            names = []
            for i in range(self.pool_countries.count()):
                item = self.pool_countries.item(i)
                code = item.data(Qt.UserRole)
                if code in by_cc:
                    meta = item.data(Qt.UserRole + 1) or (code, 0)
                    names.append(f"{meta[0]}×{by_cc[code]}")
            detail = ", ".join(names[:6])
            if len(names) > 6:
                detail += f"… (+{len(names) - 6})"
            self.pool_count.setText(f"Đã chọn: {n} nhà máy — {detail}")
        else:
            self.pool_count.setText("Đã chọn: 0 nhà máy (mọi quốc gia)")

    def _on_provider_changed(self):
        self._selected_pool_paths.clear()
        self._path_meta.clear()
        self._pool_ui_ready = False
        self.pool_factories.clear()
        self.pool_countries.clear()
        self._update_pool_count()
        if self.pool_panel.isVisible():
            self._ensure_pool_ui()
        new_p = self._provider_id()
        if new_p != self._original_provider:
            from app.vpn_credentials import provider_label

            self.lbl_provider_warn.setStyleSheet(
                "color:#b45309; font-size:12px; font-weight:700;"
            )
            self.lbl_provider_warn.setText(
                f"Bạn đang đổi sang {provider_label(new_p)}. "
                f"Sau khi Lưu, proxy này dùng key + nhà máy {provider_label(new_p)} "
                f"(không còn xoay chung với nhà cung cấp cũ)."
            )
        else:
            self.lbl_provider_warn.setStyleSheet("color:#334155; font-size:12px; font-weight:600;")
            self.lbl_provider_warn.setText(
                "Rotate chỉ trong 1 nhà cung cấp. Đổi NCC = đổi hẳn proxy đó "
                "(dùng key + nhà máy của NCC mới), không trộn Surfshark + Nord trên cùng 1 proxy."
            )

    def _toggle_rotate(self):
        rotate = self.mode.currentData() == ProxyMode.ROTATE
        self.rotate_value.setEnabled(rotate)
        self.rotate_unit.setEnabled(rotate)
        self.btn_interval_minus.setEnabled(rotate)
        self.btn_interval_plus.setEnabled(rotate)
        self.radio_random.setEnabled(True)
        self.radio_pool.setEnabled(True)
        self._toggle_strategy()

    def _on_strategy_clicked(self, checked: bool = False):
        if not checked:
            return
        if self.mode.currentData() != ProxyMode.ROTATE:
            idx = self.mode.findData(ProxyMode.ROTATE)
            if idx >= 0:
                self.mode.blockSignals(True)
                self.mode.setCurrentIndex(idx)
                self.mode.blockSignals(False)
                self._toggle_rotate()
                return
        self._toggle_strategy()

    def _toggle_strategy(self):
        rotate = self.mode.currentData() == ProxyMode.ROTATE
        show_pool = rotate and self.radio_pool.isChecked()
        self.pool_panel.setVisible(show_pool)
        self.pool_panel.setEnabled(show_pool)
        if show_pool:
            self.pool_panel.setMinimumHeight(280)
            self.resize(max(self.width(), 720), max(self.height(), 760))
            self._ensure_pool_ui()
        else:
            self.pool_panel.setMinimumHeight(0)

    def _interval_seconds(self) -> int:
        value = self.rotate_value.value()
        unit = self.rotate_unit.currentData()
        if unit == "hour":
            return max(30, value * 3600)
        if unit == "min":
            return max(30, value * 60)
        return max(30, value)

    def _collect_pool(self) -> list[dict]:
        self._remember_factory_selection()
        out = []
        for path in sorted(self._selected_pool_paths):
            meta = self._path_meta.get(path)
            if meta:
                out.append(meta)
                continue
            # fallback từ catalog nếu thiếu meta
            self._ensure_pool_catalog()
            meta = self._path_meta.get(path)
            if meta:
                out.append(meta)
        return out

    def _accept(self):
        if self.mode.currentData() == ProxyMode.ROTATE and self.radio_pool.isChecked():
            pool = self._collect_pool()
            if len(pool) < 2:
                QMessageBox.warning(
                    self,
                    "Chưa đủ nhà máy",
                    "Chế độ chọn nhà máy cần ít nhất 2 nhà máy để xoay.",
                )
                return
        new_p = self._provider_id()
        if new_p != self._original_provider:
            from app.vpn_credentials import provider_label

            reply = QMessageBox.question(
                self,
                "Đổi nhà cung cấp?",
                f"Proxy gốc đang là {provider_label(self._original_provider)}.\n"
                f"Bạn chọn {provider_label(new_p)} → sau khi Lưu, proxy này "
                f"sẽ dùng key + nhà máy {provider_label(new_p)} khi rotate.\n\n"
                f"Không thể vừa Surfshark vừa Nord trên cùng 1 proxy.\n"
                f"Muốn dùng cả hai: tạo 2 proxy riêng.\n\nTiếp tục lưu?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
        self.accept()

    def get_update(self) -> ProxyUpdate:
        mode = self.mode.currentData()
        seconds = self._interval_seconds()
        strategy = "pool" if self.radio_pool.isChecked() else "random"
        pool = self._collect_pool() if strategy == "pool" else []
        provider = self.vpn_provider.currentData()
        kwargs = dict(
            name=self.name.text(),
            mode=mode,
            rotate_interval_seconds=seconds,
            rotate_interval_minutes=max(1, (seconds + 59) // 60),
            rotate_strategy=strategy if mode == ProxyMode.ROTATE else "random",
            rotate_pool=pool if mode == ProxyMode.ROTATE and strategy == "pool" else [],
            rotate_config_ids=[],  # bỏ list config cũ
            vpn_provider=provider,
            proxy_username=self.proxy_user.text(),
            proxy_password=self.proxy_pass.text(),
            allow_lan=self.allow_lan.isChecked(),
        )
        return ProxyUpdate(**kwargs)
