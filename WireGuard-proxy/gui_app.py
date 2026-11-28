"""WireGuard Proxy Desktop Manager (PySide6 + wireproxy.exe).

Chuyển đổi WireGuard thành SOCKS5 / HTTP Proxy pool cục bộ trên máy tính.
Hỗ trợ System Tray, Drag & Drop, Kiểm tra IP & Ping, Mở trình duyệt test.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor, QDragEnterEvent, QDropEvent, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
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
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

# Resolve ROOT
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gui_core import (
    CONF_DIR,
    DATA_DIR,
    WIREPROXY_EXE,
    WireProxyManager,
    WireProxyProfile,
    check_proxy_exit_ip,
    extract_wg_sections,
    load_profiles,
    save_profiles,
)

STYLE = """
* {
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Be Vietnam Pro", sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog {
    background-color: #f1f5f9;
    color: #0f172a;
}
QWidget {
    color: #0f172a;
}
QLabel {
    color: #1e293b;
    font-size: 13px;
    font-weight: 600;
}
QGroupBox {
    border: 1.5px solid #cbd5e1;
    border-radius: 8px;
    margin-top: 14px;
    padding: 14px 10px 10px 10px;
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
    color: #2563eb;
    font-weight: 800;
    font-size: 13px;
}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTableWidget {
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 8px;
    color: #0f172a;
    font-size: 13px;
    font-weight: 500;
    selection-background-color: #dbeafe;
    selection-color: #1e40af;
}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #3b82f6;
    background-color: #ffffff;
}
QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1.5px solid #cbd5e1;
    border-radius: 6px;
    gridline-color: #e2e8f0;
    color: #0f172a;
    font-size: 13px;
    selection-background-color: #eff6ff;
    selection-color: #1d4ed8;
}
QHeaderView::section {
    background-color: #f8fafc;
    color: #334155;
    padding: 8px 10px;
    border: none;
    border-bottom: 2px solid #cbd5e1;
    font-weight: 700;
    font-size: 13px;
}
QPushButton {
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 14px;
    color: #1e293b;
    font-weight: 600;
    font-size: 13px;
}
QPushButton:hover {
    background-color: #f1f5f9;
    border-color: #94a3b8;
    color: #0f172a;
}
QPushButton:pressed {
    background-color: #e2e8f0;
}
QPushButton:disabled {
    background-color: #f8fafc;
    color: #94a3b8;
    border-color: #e2e8f0;
}
QPushButton[role="accent"] {
    background-color: #2563eb;
    border: 1.5px solid #1d4ed8;
    color: #ffffff;
    font-weight: 700;
}
QPushButton[role="accent"]:hover {
    background-color: #1d4ed8;
}
QPushButton[role="start"] {
    background-color: #16a34a;
    border: 1.5px solid #15803d;
    color: #ffffff;
    font-weight: 700;
}
QPushButton[role="start"]:hover {
    background-color: #15803d;
}
QPushButton[role="stop"] {
    background-color: #ef4444;
    border: 1.5px solid #dc2626;
    color: #ffffff;
    font-weight: 700;
}
QPushButton[role="stop"]:hover {
    background-color: #dc2626;
}
QPushButton[role="secondary"] {
    background-color: #f8fafc;
    border: 1.5px solid #cbd5e1;
    color: #475569;
}
QPushButton[role="secondary"]:hover {
    background-color: #f1f5f9;
    border-color: #94a3b8;
    color: #0f172a;
}
QSplitter::handle {
    background-color: #cbd5e1;
    height: 3px;
}
QScrollBar:vertical {
    background: #f8fafc;
    width: 10px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}
QMenu {
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 6px;
    padding: 4px 0px;
}
QMenu::item {
    padding: 6px 20px;
    color: #0f172a;
}
QMenu::item:selected {
    background-color: #eff6ff;
    color: #1d4ed8;
}
"""


def get_app_icon() -> QIcon:
    """Return application QIcon."""
    icon_paths = [
        ROOT / "assets" / "app.ico",
        ROOT / "assets" / "app.png",
        ROOT / "assets" / "rapidproxy.png",
    ]
    for p in icon_paths:
        if p.is_file():
            return QIcon(str(p))
    return QIcon()


def launch_browser_test(proxy_url: str) -> None:
    """Launch Microsoft Edge or Chrome Incognito with the given proxy URL."""
    candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    browser_exe = None
    for c in candidates:
        if os.path.exists(c):
            browser_exe = c
            break

    if not browser_exe:
        raise FileNotFoundError("Không tìm thấy Microsoft Edge hoặc Google Chrome để chạy test.")

    is_edge = "msedge" in browser_exe.lower()
    inprivate_flag = "--inprivate" if is_edge else "--incognito"
    # Create isolated temp profile directory so it doesn't conflict with existing browser sessions
    cmd = [
        browser_exe,
        f"--proxy-server={proxy_url}",
        inprivate_flag,
        "https://browserleaks.com/ip",
    ]
    subprocess.Popen(cmd)


class IpCheckWorker(QThread):
    done_sig = Signal(str, str, str, int)  # pid, ip, country, latency_ms
    err_sig = Signal(str, str)

    def __init__(self, profile: WireProxyProfile) -> None:
        super().__init__()
        self.profile = profile

    def run(self) -> None:
        try:
            ip, cc, latency = check_proxy_exit_ip(self.profile)
            self.done_sig.emit(self.profile.id, ip, cc, latency)
        except Exception as exc:
            self.err_sig.emit(self.profile.id, str(exc))


class ProfileDialog(QDialog):
    """Dialog to create or edit a WireGuard proxy profile."""

    def __init__(self, profile: Optional[WireProxyProfile], default_socks: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cấu hình WireGuard Proxy" if not profile else f"Sửa Profile - {profile.name}")
        self.resize(580, 560)
        self.setWindowIcon(get_app_icon())
        self._editing = profile

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(8)

        self.ed_name = QLineEdit(profile.name if profile else f"WG-{default_socks}")
        self.cb_bind = QComboBox()
        self.cb_bind.addItems(["127.0.0.1", "0.0.0.0"])
        if profile:
            self.cb_bind.setCurrentText(profile.bind_host)

        self.sp_socks = QSpinBox()
        self.sp_socks.setRange(0, 65535)
        self.sp_socks.setValue(profile.socks_port if profile else default_socks)

        self.sp_http = QSpinBox()
        self.sp_http.setRange(0, 65535)
        self.sp_http.setValue(profile.http_port if profile else default_socks + 10000)

        self.ed_user = QLineEdit(profile.username if profile else "")
        self.ed_user.setPlaceholderText("Để trống nếu không đặt mật khẩu")
        self.ed_pass = QLineEdit(profile.password if profile else "")
        self.ed_pass.setPlaceholderText("Để trống nếu không đặt mật khẩu")
        self.ed_pass.setEchoMode(QLineEdit.EchoMode.Password)

        form.addRow("Tên Profile:", self.ed_name)
        form.addRow("Địa chỉ Bind (0.0.0.0 = cho phép LAN):", self.cb_bind)
        form.addRow("Cổng SOCKS5 (0 = tắt):", self.sp_socks)
        form.addRow("Cổng HTTP (0 = tắt):", self.sp_http)
        form.addRow("Proxy User (tùy chọn):", self.ed_user)
        form.addRow("Proxy Password (tùy chọn):", self.ed_pass)
        lay.addLayout(form)

        wg_head = QHBoxLayout()
        wg_head.addWidget(QLabel("Cấu hình WireGuard (.conf):"))
        b_load = QPushButton("📂 Nạp từ file .conf...")
        b_load.clicked.connect(self._load_file)
        wg_head.addWidget(b_load)
        lay.addLayout(wg_head)

        self.ed_wg = QPlainTextEdit(profile.wg_conf_text if profile else "")
        self.ed_wg.setPlaceholderText(
            "[Interface]\nPrivateKey = ...\nAddress = 10.x.x.x/32\nDNS = 1.1.1.1\n\n[Peer]\nPublicKey = ...\nEndpoint = ip:51820\nAllowedIPs = 0.0.0.0/0"
        )
        self.ed_wg.setStyleSheet("font-family: 'Cascadia Code', Consolas, monospace; font-size: 12px;")
        lay.addWidget(self.ed_wg, 1)

        lay.addWidget(QLabel("TunnelDomains (tùy chọn, mỗi dòng 1 domain hoặc regex, bỏ trống = toàn bộ traffic):"))
        self.ed_dom = QPlainTextEdit(profile.tunnel_domains if profile else "")
        self.ed_dom.setMaximumHeight(55)
        self.ed_dom.setPlaceholderText("Ví dụ: .*google\\.com\n.*facebook\\.com")
        lay.addWidget(self.ed_dom)

        opt_lay = QHBoxLayout()
        self.chk_log_dom = QCheckBox("Ghi log tên miền (LogDomains)")
        self.chk_log_dom.setChecked(profile.log_domains if profile else False)
        opt_lay.addWidget(self.chk_log_dom)

        self.chk_autostart = QCheckBox("Tự động bật khi mở App")
        self.chk_autostart.setChecked(profile.auto_start if profile else False)
        opt_lay.addWidget(self.chk_autostart)
        lay.addLayout(opt_lay)

        btn_box = QHBoxLayout()
        b_cancel = QPushButton("Hủy bỏ")
        b_cancel.clicked.connect(self.reject)
        btn_box.addWidget(b_cancel)

        b_save = QPushButton("💾 Lưu Profile")
        b_save.setProperty("role", "accent")
        b_save.clicked.connect(self._validate_and_accept)
        btn_box.addWidget(b_save)
        lay.addLayout(btn_box)

    def _load_file(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Chọn file WireGuard .conf", "", "WireGuard (*.conf *.ini);;All (*.*)")
        if f:
            p = Path(f)
            self.ed_wg.setPlainText(p.read_text(encoding="utf-8", errors="replace"))
            if not self.ed_name.text().strip() or self.ed_name.text().startswith("WG-"):
                self.ed_name.setText(p.stem)

    def _validate_and_accept(self) -> None:
        raw = self.ed_wg.toPlainText().strip()
        if not raw:
            QMessageBox.warning(self, "Thiếu cấu hình", "Vui lòng nhập nội dung cấu hình WireGuard [Interface] và [Peer].")
            return
        try:
            extract_wg_sections(raw)
        except Exception as exc:
            QMessageBox.warning(self, "Cấu hình chưa hợp lệ", f"Lỗi cấu hình WireGuard:\n{exc}")
            return
        self.accept()

    def build_profile(self) -> WireProxyProfile:
        base = self._editing or WireProxyProfile()
        return WireProxyProfile(
            id=base.id,
            name=self.ed_name.text().strip() or base.id,
            wg_conf_text=self.ed_wg.toPlainText().strip(),
            bind_host=self.cb_bind.currentText(),
            socks_port=self.sp_socks.value(),
            http_port=self.sp_http.value(),
            username=self.ed_user.text().strip(),
            password=self.ed_pass.text().strip(),
            tunnel_domains=self.ed_dom.toPlainText().strip(),
            log_domains=self.chk_log_dom.isChecked(),
            last_ip=base.last_ip,
            last_country=base.last_country,
            latency_ms=base.latency_ms,
            auto_start=self.chk_autostart.isChecked(),
        )


class WireGuardProxyWindow(QMainWindow):
    """Main desktop GUI managing multiple wireproxy instances."""

    proc_log_sig = Signal(str, str)
    proc_exit_sig = Signal(str, int)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WireGuard Proxy Pool — Desktop Manager")
        self.resize(1260, 780)
        self.setWindowIcon(get_app_icon())

        # Enable Drag & Drop
        self.setAcceptDrops(True)

        self.profiles: list[WireProxyProfile] = load_profiles()
        self.ip_workers: list[IpCheckWorker] = []
        self._filter_keyword: str = ""

        self.proc_log_sig.connect(self._on_proc_log)
        self.proc_exit_sig.connect(self._on_proc_exit)
        self.manager = WireProxyManager(
            lambda pid, msg: self.proc_log_sig.emit(pid, msg),
            lambda pid, rc: self.proc_exit_sig.emit(pid, rc),
        )

        self._init_tray()
        self._build_ui()
        self._refresh_table()

        # Check for auto-start profiles
        self._handle_auto_start()

    def _init_tray(self) -> None:
        """Setup System Tray Icon and actions."""
        self.tray_icon = QSystemTrayIcon(get_app_icon(), self)
        tray_menu = QMenu()

        act_show = QAction("Hiển thị ứng dụng", self)
        act_show.triggered.connect(self._show_window)
        tray_menu.addAction(act_show)

        tray_menu.addSeparator()

        act_start_all = QAction("▶ Bật tất cả Proxy", self)
        act_start_all.triggered.connect(self._start_all)
        tray_menu.addAction(act_start_all)

        act_stop_all = QAction("■ Tắt tất cả Proxy", self)
        act_stop_all.triggered.connect(self._stop_all)
        tray_menu.addAction(act_stop_all)

        tray_menu.addSeparator()

        act_quit = QAction("Thoát hoàn toàn", self)
        act_quit.triggered.connect(self._quit_application)
        tray_menu.addAction(act_quit)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._toggle_window_visibility()

    def _show_window(self) -> None:
        self.showNormal()
        self.activateWindow()

    def _toggle_window_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self._show_window()

    def _quit_application(self) -> None:
        self.manager.stop_all()
        self.tray_icon.hide()
        QApplication.quit()

    def _build_ui(self) -> None:
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.setCentralWidget(splitter)

        # Top Container
        top_w = QWidget()
        t_lay = QVBoxLayout(top_w)
        t_lay.setContentsMargins(12, 12, 12, 8)
        t_lay.setSpacing(10)

        # Top Toolbar
        bar = QHBoxLayout()
        bar.setSpacing(6)

        b_add = QPushButton("➕ Thêm Proxy")
        b_add.setProperty("role", "accent")
        b_add.clicked.connect(self._add_profile)
        bar.addWidget(b_add)

        b_imp = QPushButton("📂 Nạp file .conf")
        b_imp.clicked.connect(self._batch_import)
        bar.addWidget(b_imp)

        bar.addSpacing(10)

        b_start_all = QPushButton("▶ Bật tất cả")
        b_start_all.setProperty("role", "start")
        b_start_all.clicked.connect(self._start_all)
        bar.addWidget(b_start_all)

        b_stop_all = QPushButton("■ Tắt tất cả")
        b_stop_all.setProperty("role", "stop")
        b_stop_all.clicked.connect(self._stop_all)
        bar.addWidget(b_stop_all)

        bar.addSpacing(10)

        b_chk_all = QPushButton("🔍 Check IP tất cả")
        b_chk_all.clicked.connect(self._check_all_ips)
        bar.addWidget(b_chk_all)

        # Copy Menu
        b_copy_menu = QPushButton("📋 Sao chép...")
        copy_menu = QMenu(self)
        copy_menu.addAction("Copy SOCKS5 (socks5://host:port)", lambda: self._copy_all("socks_url"))
        copy_menu.addAction("Copy HTTP (http://host:port)", lambda: self._copy_all("http_url"))
        copy_menu.addAction("Copy dạng Host:Port (SOCKS5)", lambda: self._copy_all("socks_address"))
        copy_menu.addAction("Copy dạng Host:Port:User:Pass", lambda: self._copy_all("socks_full"))
        b_copy_menu.setMenu(copy_menu)
        bar.addWidget(b_copy_menu)

        bar.addStretch(1)

        # Filter box
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("🔍 Tìm theo tên, endpoint, IP, port...")
        self.ed_search.setFixedWidth(260)
        self.ed_search.textChanged.connect(self._on_search_changed)
        bar.addWidget(self.ed_search)

        t_lay.addLayout(bar)

        # Drag-drop hint label
        lbl_hint = QLabel("💡 Mẹo: Bạn có thể kéo thả trực tiếp một hoặc nhiều file WireGuard (.conf) vào bảng này.")
        lbl_hint.setStyleSheet("color: #64748b; font-size: 12px; font-weight: normal;")
        t_lay.addWidget(lbl_hint)

        # Table Widget
        self.tbl = QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels([
            "Tên Profile",
            "Endpoint WireGuard",
            "SOCKS5 Proxy",
            "HTTP Proxy",
            "Trạng thái",
            "IP Thoát / Ping",
            "Thao tác",
        ])
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl.setColumnWidth(0, 160)
        self.tbl.setColumnWidth(2, 170)
        self.tbl.setColumnWidth(3, 170)
        self.tbl.setColumnWidth(4, 110)
        self.tbl.setColumnWidth(5, 170)
        self.tbl.setColumnWidth(6, 320)
        self.tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tbl.customContextMenuRequested.connect(self._show_row_context_menu)
        t_lay.addWidget(self.tbl, 1)
        splitter.addWidget(top_w)

        # Bottom Log Container
        log_box = QGroupBox("Nhật ký tiến trình (wireproxy.exe)")
        l_lay = QVBoxLayout(log_box)
        l_lay.setContentsMargins(8, 12, 8, 8)

        # Log toolbar
        log_bar = QHBoxLayout()
        log_bar.addWidget(QLabel("Thời gian thực từ các tiến trình:"))
        log_bar.addStretch(1)

        b_clear_log = QPushButton("🧹 Xóa log")
        b_clear_log.setProperty("role", "secondary")
        b_clear_log.clicked.connect(self._clear_logs)
        log_bar.addWidget(b_clear_log)

        l_lay.addLayout(log_bar)

        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setStyleSheet(
            "border: 1.5px solid #cbd5e1; border-left: 4px solid #10b981; border-radius: 6px; "
            "background: #ffffff; color: #0f172a; font-family: 'Cascadia Code', Consolas, monospace; "
            "font-size: 12px; font-weight: 500; padding: 6px;"
        )
        l_lay.addWidget(self.logs)
        splitter.addWidget(log_box)

        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        files = [Path(u.toLocalFile()) for u in urls if u.isLocalFile()]
        conf_files = [f for f in files if f.suffix.lower() in (".conf", ".ini")]
        if not conf_files:
            return
        added = self._import_file_paths(conf_files)
        if added > 0:
            self.tray_icon.showMessage("Thành công", f"Đã nhập thành công {added} profile từ file kéo thả.", QSystemTrayIcon.MessageIcon.Information, 2500)

    def _next_socks_port(self) -> int:
        used = {p.socks_port for p in self.profiles}
        port = 30001
        while port in used:
            port += 1
        return port

    def _find_profile(self, pid: str) -> Optional[WireProxyProfile]:
        return next((p for p in self.profiles if p.id == pid), None)

    def _on_search_changed(self, text: str) -> None:
        self._filter_keyword = text.strip().lower()
        self._refresh_table()

    def _refresh_table(self) -> None:
        self.tbl.setRowCount(0)
        running_cnt = 0

        # Filter
        kw = self._filter_keyword
        filtered_profiles = []
        for p in self.profiles:
            if not kw:
                filtered_profiles.append(p)
                continue
            haystack = f"{p.name} {p.endpoint} {p.socks_port} {p.http_port} {p.last_ip} {p.last_country}".lower()
            if kw in haystack:
                filtered_profiles.append(p)

        for p in filtered_profiles:
            r = self.tbl.rowCount()
            self.tbl.insertRow(r)
            is_run = self.manager.is_running(p.id)
            if is_run:
                running_cnt += 1

            # 0. Tên
            item_name = QTableWidgetItem(p.name)
            if p.auto_start:
                item_name.setToolTip("Profile này tự động bật khi mở App")
            self.tbl.setItem(r, 0, item_name)

            # 1. Endpoint
            self.tbl.setItem(r, 1, QTableWidgetItem(p.endpoint))

            # 2. SOCKS5
            socks_txt = p.socks_url if p.socks_port > 0 else "— Tắt —"
            self.tbl.setItem(r, 2, QTableWidgetItem(socks_txt))

            # 3. HTTP
            http_txt = p.http_url if p.http_port > 0 else "— Tắt —"
            self.tbl.setItem(r, 3, QTableWidgetItem(http_txt))

            # 4. Trạng thái
            st_item = QTableWidgetItem("🟢 Đang chạy" if is_run else "⚪ Đã dừng")
            st_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tbl.setItem(r, 4, st_item)

            # 5. IP / Quốc gia / Ping
            if p.last_ip:
                latency_str = f" • {p.latency_ms}ms" if p.latency_ms > 0 else ""
                cc_str = f" ({p.last_country})" if p.last_country else ""
                ip_str = f"{p.last_ip}{cc_str}{latency_str}"
            else:
                ip_str = "—"
            ip_item = QTableWidgetItem(ip_str)
            self.tbl.setItem(r, 5, ip_item)

            # 6. Action widgets
            act_w = QWidget()
            act_l = QHBoxLayout(act_w)
            act_l.setContentsMargins(2, 2, 2, 2)
            act_l.setSpacing(4)

            # Toggle button
            b_tog = QPushButton("Tắt" if is_run else "Bật")
            b_tog.setProperty("role", "stop" if is_run else "start")
            b_tog.clicked.connect(lambda _=False, pid=p.id: self._toggle(pid))
            act_l.addWidget(b_tog)

            # Check IP
            b_ip = QPushButton("Check IP")
            b_ip.setEnabled(is_run)
            b_ip.clicked.connect(lambda _=False, pid=p.id: self._check_ip(pid))
            act_l.addWidget(b_ip)

            # Copy
            b_cp = QPushButton("Copy")
            b_cp.clicked.connect(lambda _=False, pid=p.id: self._copy_one(pid))
            act_l.addWidget(b_cp)

            # Browser Test
            b_test = QPushButton("🌐 Test")
            b_test.setToolTip("Mở trình duyệt (Edge / Chrome Incognito) test ngay qua proxy này")
            b_test.setEnabled(is_run)
            b_test.clicked.connect(lambda _=False, pid=p.id: self._test_browser(pid))
            act_l.addWidget(b_test)

            # Edit
            b_ed = QPushButton("Sửa")
            b_ed.clicked.connect(lambda _=False, pid=p.id: self._edit_profile(pid))
            act_l.addWidget(b_ed)

            # Delete
            b_del = QPushButton("Xóa")
            b_del.clicked.connect(lambda _=False, pid=p.id: self._delete_profile(pid))
            act_l.addWidget(b_del)

            self.tbl.setCellWidget(r, 6, act_w)
            self.tbl.setRowHeight(r, 40)

        total = len(self.profiles)
        filter_hint = f" (đang lọc {len(filtered_profiles)})" if kw else ""
        self.status_bar.showMessage(
            f"Tổng: {total} Profile | Đang chạy: {running_cnt} | Userspace WireGuard (Không cần driver hay quyền Admin){filter_hint}"
        )

    def _show_row_context_menu(self, pos: QPoint) -> None:
        item = self.tbl.itemAt(pos)
        if not item:
            return
        row = item.row()
        # Find profile by name or row
        if row >= len(self.profiles):
            return
        prof = self.profiles[row]
        is_run = self.manager.is_running(prof.id)

        menu = QMenu(self)
        act_tog = menu.addAction("Tắt Proxy" if is_run else "Bật Proxy")
        act_tog.triggered.connect(lambda: self._toggle(prof.id))

        if is_run:
            act_ip = menu.addAction("🔍 Kiểm tra IP & Ping")
            act_ip.triggered.connect(lambda: self._check_ip(prof.id))

            act_browse = menu.addAction("🌐 Mở trình duyệt ẩn danh test qua Proxy")
            act_browse.triggered.connect(lambda: self._test_browser(prof.id))

        menu.addSeparator()

        act_cp_s5 = menu.addAction("Copy SOCKS5 URL (socks5://...)")
        act_cp_s5.triggered.connect(lambda: self._copy_text(prof.socks_url))

        act_cp_http = menu.addAction("Copy HTTP URL (http://...)")
        act_cp_http.triggered.connect(lambda: self._copy_text(prof.http_url))

        act_cp_hp = menu.addAction("Copy Host:Port (SOCKS5)")
        act_cp_hp.triggered.connect(lambda: self._copy_text(prof.formatted_socks_string))

        menu.addSeparator()

        act_edit = menu.addAction("✏️ Sửa cấu hình")
        act_edit.triggered.connect(lambda: self._edit_profile(prof.id))

        act_del = menu.addAction("🗑️ Xóa Profile")
        act_del.triggered.connect(lambda: self._delete_profile(prof.id))

        menu.exec(self.tbl.viewport().mapToGlobal(pos))

    def _copy_text(self, text: str) -> None:
        QApplication.clipboard().setText(text)
        self.status_bar.showMessage(f"Đã sao chép vào bộ nhớ tạm: {text}")

    def _clear_logs(self) -> None:
        self.logs.clear()

    def _add_profile(self) -> None:
        dlg = ProfileDialog(None, self._next_socks_port(), self)
        if dlg.exec():
            new_prof = dlg.build_profile()
            self.profiles.append(new_prof)
            save_profiles(self.profiles)
            self._refresh_table()
            self.logs.appendPlainText(f"[OK] Đã tạo mới profile: {new_prof.name}")

    def _edit_profile(self, pid: str) -> None:
        prof = self._find_profile(pid)
        if not prof:
            return
        if self.manager.is_running(pid):
            QMessageBox.information(self, "Đang chạy", "Vui lòng tắt proxy trước khi sửa cấu hình.")
            return
        dlg = ProfileDialog(prof, prof.socks_port, self)
        if dlg.exec():
            updated = dlg.build_profile()
            idx = self.profiles.index(prof)
            self.profiles[idx] = updated
            save_profiles(self.profiles)
            self._refresh_table()
            self.logs.appendPlainText(f"[OK] Đã cập nhật profile: {updated.name}")

    def _delete_profile(self, pid: str) -> None:
        prof = self._find_profile(pid)
        name = prof.name if prof else pid
        confirm = QMessageBox.question(
            self,
            "Xác nhận xóa",
            f"Bạn có chắc chắn muốn xóa profile '{name}' không?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.manager.stop(pid)
            self.profiles = [p for p in self.profiles if p.id != pid]
            save_profiles(self.profiles)
            self._refresh_table()
            self.logs.appendPlainText(f"[OK] Đã xóa profile: {name}")

    def _import_file_paths(self, file_paths: list[Path]) -> int:
        added = 0
        for p in file_paths:
            try:
                raw = p.read_text(encoding="utf-8", errors="replace")
                extract_wg_sections(raw)
                sport = self._next_socks_port()
                prof = WireProxyProfile(
                    name=p.stem,
                    wg_conf_text=raw,
                    socks_port=sport,
                    http_port=sport + 10000,
                )
                self.profiles.append(prof)
                added += 1
            except Exception as exc:
                self.logs.appendPlainText(f"[LỖI] Không thể đọc {p.name}: {exc}")

        if added > 0:
            save_profiles(self.profiles)
            self._refresh_table()
            self.logs.appendPlainText(f"[OK] Đã nạp thành công {added} profile WireGuard.")
        return added

    def _batch_import(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Chọn một hoặc nhiều file WireGuard .conf", "", "WireGuard (*.conf *.ini)")
        if not files:
            return
        self._import_file_paths([Path(f) for f in files])

    def _toggle(self, pid: str) -> None:
        prof = self._find_profile(pid)
        if not prof:
            return
        if self.manager.is_running(pid):
            self.manager.stop(pid)
            self.logs.appendPlainText(f"[{prof.name}] Đã tắt.")
        else:
            try:
                self.manager.start(prof)
                self.logs.appendPlainText(f"[{prof.name}] Đã khởi chạy -> SOCKS5: {prof.socks_address} | HTTP: {prof.http_address}")
            except Exception as exc:
                QMessageBox.critical(self, "Lỗi khởi chạy", f"Không thể bật proxy '{prof.name}':\n{exc}")
        self._refresh_table()

    def _handle_auto_start(self) -> None:
        for p in self.profiles:
            if p.auto_start and not self.manager.is_running(p.id):
                try:
                    self.manager.start(p)
                    self.logs.appendPlainText(f"[{p.name}] Tự động khởi chạy.")
                except Exception as exc:
                    self.logs.appendPlainText(f"[{p.name}] Lỗi tự khởi chạy: {exc}")
        self._refresh_table()

    def _start_all(self) -> None:
        started = 0
        for p in self.profiles:
            if not self.manager.is_running(p.id):
                try:
                    self.manager.start(p)
                    started += 1
                except Exception as exc:
                    self.logs.appendPlainText(f"[{p.name}] Lỗi bật: {exc}")
        self._refresh_table()
        self.status_bar.showMessage(f"Đã bật {started} proxy.")

    def _stop_all(self) -> None:
        self.manager.stop_all()
        self._refresh_table()
        self.status_bar.showMessage("Đã tắt toàn bộ proxy.")

    def _check_ip(self, pid: str) -> None:
        prof = self._find_profile(pid)
        if not prof or not self.manager.is_running(pid):
            QMessageBox.information(self, "Chưa bật", "Vui lòng bật proxy trước khi kiểm tra IP.")
            return
        self.logs.appendPlainText(f"[{prof.name}] Đang kiểm tra IP và tốc độ ping qua proxy...")
        w = IpCheckWorker(prof)
        w.done_sig.connect(self._on_ip_done)
        w.err_sig.connect(lambda _id, e: self.logs.appendPlainText(f"[{prof.name}] Lỗi kiểm tra IP: {e}"))
        self.ip_workers.append(w)
        w.start()

    def _check_all_ips(self) -> None:
        for p in self.profiles:
            if self.manager.is_running(p.id):
                self._check_ip(p.id)

    def _on_ip_done(self, pid: str, ip: str, cc: str, latency: int) -> None:
        prof = self._find_profile(pid)
        if prof:
            prof.last_ip = ip
            prof.last_country = cc
            prof.latency_ms = latency
            save_profiles(self.profiles)
            msg = f"[{prof.name}] IP thoát: {ip} ({cc}) - Ping: {latency}ms"
            self.logs.appendPlainText(msg)
            self.tray_icon.showMessage("Kiểm tra IP thành công", msg, QSystemTrayIcon.MessageIcon.Information, 2000)
            self._refresh_table()

    def _test_browser(self, pid: str) -> None:
        prof = self._find_profile(pid)
        if not prof:
            return
        if not self.manager.is_running(pid):
            QMessageBox.information(self, "Chưa bật", "Vui lòng bật proxy trước khi test bằng trình duyệt.")
            return

        proxy_url = prof.http_url if prof.http_port > 0 else prof.socks_url
        try:
            launch_browser_test(proxy_url)
            self.logs.appendPlainText(f"[{prof.name}] Đã mở trình duyệt kiểm tra proxy qua: {proxy_url}")
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi mở trình duyệt", str(exc))

    def _copy_one(self, pid: str) -> None:
        prof = self._find_profile(pid)
        if prof:
            txt = prof.http_url if prof.http_port > 0 else prof.socks_url
            self._copy_text(txt)

    def _copy_all(self, kind: str) -> None:
        lines: list[str] = []
        for p in self.profiles:
            if kind == "socks_url":
                if p.socks_port > 0:
                    lines.append(p.socks_url)
            elif kind == "http_url":
                if p.http_port > 0:
                    lines.append(p.http_url)
            elif kind == "socks_address":
                if p.socks_port > 0:
                    lines.append(p.socks_address)
            elif kind == "socks_full":
                if p.socks_port > 0:
                    lines.append(p.formatted_socks_string)

        if lines:
            txt = "\n".join(lines)
            QApplication.clipboard().setText(txt)
            self.status_bar.showMessage(f"Đã sao chép {len(lines)} proxy vào clipboard.")
        else:
            self.status_bar.showMessage("Không có proxy nào phù hợp để sao chép.")

    def _on_proc_log(self, pid: str, msg: str) -> None:
        # Ignore noisy keepalive heartbeat logs so user doesn't confuse them with errors
        if "Receiving keepalive packet" in msg:
            return
        prof = self._find_profile(pid)
        label = prof.name if prof else pid
        self.logs.appendPlainText(f"[{label}] {msg}")

    def _on_proc_exit(self, pid: str, rc: int) -> None:
        prof = self._find_profile(pid)
        label = prof.name if prof else pid
        self.logs.appendPlainText(f"[{label}] Tiến trình đã dừng (exit={rc}).")
        self._refresh_table()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        """Minimize to system tray on close if user has running proxies, or ask."""
        running = [p for p in self.profiles if self.manager.is_running(p.id)]
        if running:
            # Hide to tray instead of quitting and killing proxies
            event.ignore()
            self.hide()
            self.tray_icon.showMessage(
                "WireGuard Proxy Pool",
                f"Ứng dụng vẫn đang chạy ngầm trong khay hệ thống ({len(running)} proxy đang hoạt động).",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
        else:
            self.manager.stop_all()
            self.tray_icon.hide()
            event.accept()


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("WireGuard Proxy Pool")
    app.setApplicationDisplayName("WireGuard Proxy Pool")
    app.setWindowIcon(get_app_icon())
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = WireGuardProxyWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
