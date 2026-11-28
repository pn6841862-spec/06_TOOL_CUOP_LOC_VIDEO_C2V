"""First-run setup: Docker Desktop + VPN image cho khách hàng."""

from __future__ import annotations

from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from app.bootstrap import (
    download_docker_installer,
    image_exists,
    install_wsl,
    is_docker_desktop_installed,
    is_docker_engine_ready,
    is_wsl_ready,
    load_bundled_image,
    open_docker_download_page,
    probe_status,
    run_docker_installer,
    start_docker_desktop,
    wait_for_docker,
    windows_reboot_pending,
)
from app.config import settings
from app.paths import get_project_root
from desktop.theme import APP_NAME

# Link lấy OpenVPN / service credentials (cùng nội dung file hướng dẫn trong repo)
VPN_KEY_LINKS: list[tuple[str, str | None, str]] = [
    (
        "NordVPN",
        "https://my.nordaccount.com/dashboard/nordvpn/manual-configuration/service-credentials/",
        "Service credentials",
    ),
    (
        "Surfshark",
        "https://my.surfshark.com/vpn/manual-setup/main/openvpn",
        "OpenVPN manual setup",
    ),
    (
        "ExpressVPN",
        "https://portal.expressvpn.com/setup#manual",
        "Manual setup",
    ),
    (
        "PIA",
        None,
        "User / Pass OpenVPN do PIA cấp",
    ),
]


def _fmt_bytes(n: float) -> str:
    n = float(n or 0)
    if n >= 1024 * 1024 * 1024:
        return f"{n / (1024 * 1024 * 1024):.2f} GB"
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n:.0f} B"


def _fmt_speed(bps: float) -> str:
    return f"{_fmt_bytes(bps)}/s"


class _Worker(QThread):
    ok = pyqtSignal(object)
    err = pyqtSignal(str)
    progress = pyqtSignal(int, int, float)  # downloaded, total, speed_bps
    status = pyqtSignal(str)

    def __init__(self, fn, *args):
        super().__init__()
        self._fn = fn
        self._args = args

    def run(self):
        try:
            self.ok.emit(self._fn(*self._args))
        except Exception as e:
            self.err.emit(str(e))


class SetupWizardDialog(QDialog):
    """Hiện khi Docker/image chưa sẵn sàng — khách không cần cài tay phức tạp."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Thiết lập lần đầu")
        self.setMinimumSize(560, 560)
        self.setModal(True)
        self.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        try:
            from desktop.app_icon import apply_window_icon

            apply_window_icon(self)
        except Exception:
            pass
        self._worker: _Worker | None = None
        self._ready_logged = False

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 16)
        root.setSpacing(12)

        title = QLabel("Chuẩn bị môi trường chạy")
        title.setObjectName("pageTitle")
        root.addWidget(title)

        self.lbl_status = QLabel("Đang kiểm tra…")
        self.lbl_status.setObjectName("pageSub")
        self.lbl_status.setWordWrap(True)
        root.addWidget(self.lbl_status)

        keys_title = QLabel("Lấy key / config VPN")
        keys_title.setStyleSheet(
            "color:#0f172a; font-size:13.5px; font-weight:800; margin-top:4px;"
        )
        root.addWidget(keys_title)

        keys_html_parts = [
            '<div style="line-height:1.6; font-size:12.5px; color:#1e293b;">'
        ]
        for name, url, note in VPN_KEY_LINKS:
            if url:
                keys_html_parts.append(
                    f'<div><b style="color:#1d4ed8; font-weight:800;">{name}</b> — '
                    f'<a href="{url}" style="color:#2563eb; font-weight:700;">{note}</a></div>'
                )
            else:
                keys_html_parts.append(
                    f'<div><b style="color:#1d4ed8; font-weight:800;">{name}</b> — {note}</div>'
                )
        keys_html_parts.append("</div>")
        self.lbl_vpn_keys = QLabel("".join(keys_html_parts))
        self.lbl_vpn_keys.setWordWrap(True)
        self.lbl_vpn_keys.setOpenExternalLinks(True)
        self.lbl_vpn_keys.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.lbl_vpn_keys.setStyleSheet(
            "background:#ffffff; border:1.5px solid #cbd5e1; border-radius:8px; padding:10px 12px; color:#0f172a;"
        )
        root.addWidget(self.lbl_vpn_keys)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(120)
        root.addWidget(self.log)

        self.lbl_progress = QLabel("")
        self.lbl_progress.setObjectName("pageSub")
        self.lbl_progress.setStyleSheet("color: #1d4ed8; font-weight: 800; font-size: 13.5px;")
        self.lbl_progress.setVisible(False)
        root.addWidget(self.lbl_progress)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)  # % hiện ở lbl_progress — dễ đọc hơn chữ trên thanh vàng
        self.progress.setFixedHeight(16)
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        row = QHBoxLayout()
        self.btn_install = QPushButton("Cài Docker")
        self.btn_install.setObjectName("btnCreate")
        self.btn_install.setCursor(Qt.PointingHandCursor)
        self.btn_install.clicked.connect(self._install_docker)
        row.addWidget(self.btn_install)

        self.btn_start = QPushButton("Khởi động Docker")
        self.btn_start.setObjectName("btnCreate")
        self.btn_start.setCursor(Qt.PointingHandCursor)
        self.btn_start.clicked.connect(self._start_docker)
        row.addWidget(self.btn_start)

        self.btn_image = QPushButton("Nạp image")
        self.btn_image.setObjectName("btnCreate")
        self.btn_image.setCursor(Qt.PointingHandCursor)
        self.btn_image.clicked.connect(self._load_image)
        row.addWidget(self.btn_image)
        root.addLayout(row)

        foot = QHBoxLayout()
        self.btn_browser = QPushButton("Mở trang tải Docker")
        self.btn_browser.setObjectName("btnGhost")
        self.btn_browser.setCursor(Qt.PointingHandCursor)
        self.btn_browser.clicked.connect(open_docker_download_page)
        foot.addWidget(self.btn_browser)
        foot.addStretch()
        self.btn_refresh = QPushButton("Kiểm tra lại")
        self.btn_refresh.setObjectName("btnCreate")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refresh)
        foot.addWidget(self.btn_refresh)
        self.btn_continue = QPushButton("Vào app")
        self.btn_continue.setObjectName("btnCreate")
        self.btn_continue.setCursor(Qt.PointingHandCursor)
        self.btn_continue.setEnabled(False)
        self.btn_continue.clicked.connect(self.accept)
        foot.addWidget(self.btn_continue)
        root.addLayout(foot)

        tip = QLabel(
            "Lần đầu: bấm «Cài Docker», đồng ý khi Windows hỏi quyền, đợi vài phút. "
            "Sau đó app tự nạp image VPN."
        )
        tip.setWordWrap(True)
        tip.setObjectName("pageSub")
        root.addWidget(tip)

        # Hiện cửa sổ trước — probe Docker/WSL có thể chậm; không block __init__
        QTimer.singleShot(0, self.refresh)

    def _append(self, text: str):
        self.log.append(text)

    def _busy(self, on: bool, indeterminate: bool = True):
        self.progress.setVisible(on)
        self.lbl_progress.setVisible(on)
        if on:
            if indeterminate:
                self.progress.setRange(0, 0)
                self.lbl_progress.setText("Đang xử lý…")
            else:
                self.progress.setRange(0, 100)
                self.progress.setValue(0)
                self.lbl_progress.setText("0%  ·  Chuẩn bị tải…")
        else:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.lbl_progress.setText("")
        for b in (
            self.btn_install,
            self.btn_start,
            self.btn_image,
            self.btn_refresh,
            self.btn_continue,
            self.btn_browser,
        ):
            b.setEnabled(not on)
        if not on:
            self.refresh()

    def _on_download_progress(self, downloaded: int, total: int, speed: float):
        if total and total > 0:
            pct = max(0, min(100, int(downloaded * 100 / total)))
            self.progress.setRange(0, 100)
            self.progress.setValue(pct)
            self.lbl_progress.setText(
                f"{pct}%  ·  {_fmt_bytes(downloaded)} / {_fmt_bytes(total)}  ·  {_fmt_speed(speed)}"
            )
        else:
            self.progress.setRange(0, 0)
            self.lbl_progress.setText(
                f"Đang tải: {_fmt_bytes(downloaded)}  ·  {_fmt_speed(speed)}"
            )

    def refresh(self):
        try:
            st = probe_status(settings.docker_image)
        except Exception as e:
            self.lbl_status.setText(f"Lỗi kiểm tra môi trường:\n{e}")
            self.btn_install.setEnabled(True)
            self.btn_start.setEnabled(False)
            self.btn_image.setEnabled(False)
            self.btn_continue.setEnabled(False)
            return

        self.lbl_status.setText(f"{st.message}\n{st.detail}")

        # Cài Docker cũng dùng để cài WSL nếu thiếu
        can_install = (not st.docker_installed) or (not st.wsl_ready)
        can_start = st.docker_installed and st.wsl_ready and not st.docker_running
        can_image = st.docker_running and not st.image_ready
        ready = st.docker_running and st.image_ready

        self.btn_install.setEnabled(can_install)
        self.btn_start.setEnabled(can_start)
        self.btn_image.setEnabled(can_image)
        self.btn_continue.setEnabled(ready)

        self.btn_install.setToolTip(
            "Cài Docker và thành phần cần thiết để dùng App"
            if can_install
            else "Đã cài Docker — không cần cài lại"
        )
        self.btn_start.setToolTip(
            "Mở Docker và đợi sẵn sàng"
            if can_start
            else (
                "Cần cài Docker trước"
                if not st.docker_installed
                else "Docker đang chạy"
            )
        )
        self.btn_image.setToolTip(
            "Nạp image VPN từ file tar cạnh app"
            if can_image
            else (
                "Cần Docker đang chạy trước"
                if not st.docker_running
                else "Image đã sẵn sàng"
            )
        )
        self.btn_continue.setToolTip(
            "Vào ứng dụng chính"
            if ready
            else "Cần Docker OK và đã nạp image trước"
        )

        # Ép stylesheet nhận lại trạng thái enabled/disabled
        for b in (self.btn_install, self.btn_start, self.btn_image, self.btn_continue):
            b.style().unpolish(b)
            b.style().polish(b)

        if ready and not self._ready_logged:
            self._ready_logged = True
            self._append("✓ Sẵn sàng — bấm «Vào app».")

    def _run(self, fn, *args, on_ok=None, indeterminate: bool = True):
        if self._worker and self._worker.isRunning():
            return
        self._busy(True, indeterminate=indeterminate)

        def _ok(result):
            self._busy(False)
            if on_ok:
                on_ok(result)
            else:
                self.refresh()

        def _err(msg):
            self._busy(False)
            self._append(f"✗ {msg}")
            QMessageBox.warning(self, APP_NAME, msg)
            self.refresh()

        self._worker = _Worker(fn, *args)
        self._worker.ok.connect(_ok)
        self._worker.err.connect(_err)
        self._worker.progress.connect(self._on_download_progress)
        self._worker.status.connect(self._append)
        self._worker.start()

    def _install_docker(self):
        reply = QMessageBox.question(
            self,
            "Cài Docker",
            "Sẽ lần lượt:\n"
            "1) Cài WSL nếu máy chưa có\n"
            "2) Tải và cài Docker\n\n"
            "Windows có thể hỏi quyền — chọn Đồng ý.\n\nTiếp tục?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        dest = get_project_root() / "bundle" / "DockerDesktopInstaller.exe"
        self._append("Đang chuẩn bị…")

        worker_ref = {"w": None}

        def work():
            w = worker_ref["w"]

            def status(msg: str):
                if w is not None:
                    w.status.emit(msg)

            # 1) Chưa có WSL → cài WSL trước (đúng như Docker báo)
            status("Đang kiểm tra WSL…")
            if not is_wsl_ready():
                status("Đang cài WSL…")
            ok_w, msg_w = install_wsl()
            if not ok_w:
                raise RuntimeError(msg_w)
            status(f"✓ {msg_w}")

            if is_docker_desktop_installed():
                status("✓ Docker đã có trên máy")
                return "Đã sẵn sàng — hãy khởi động Docker."

            def on_prog(done, total, speed):
                if w is not None:
                    w.progress.emit(int(done), int(total or 0), float(speed or 0))

            # 2) Cài Docker
            status("Đang tải Docker Desktop Installer…")
            ok, msg = download_docker_installer(dest, progress_cb=on_prog)
            if not ok:
                raise RuntimeError(f"Tải installer thất bại: {msg}")
            if w is not None:
                w.status.emit("✓ Tải xong — đang cài Docker Desktop…")
                w.progress.emit(0, 0, 0)
            ok2, msg2 = run_docker_installer(dest)
            if not ok2:
                raise RuntimeError(
                    f"Cài đặt thất bại: {msg2}\n"
                    "Thử «Mở trang tải Docker» và cài tay, rồi bấm Kiểm tra lại."
                )
            return msg2

        def done(msg):
            self._append(f"✓ {msg}")
            QMessageBox.information(
                self,
                APP_NAME,
                "Docker đã cài.\n"
                "App sẽ mở Docker Desktop — đợi bóng xanh,\n"
                "rồi «Nạp image» nếu chưa tự nạp.",
            )
            start_docker_desktop()
            self.refresh()

        if self._worker and self._worker.isRunning():
            return
        self._busy(True, indeterminate=True)
        self.lbl_progress.setText("Đang kiểm tra thành phần cần thiết…")
        self._worker = _Worker(work)
        worker_ref["w"] = self._worker

        def _ok(result):
            self._busy(False)
            done(result)

        def _err(msg):
            self._busy(False)
            self._append(f"✗ {msg}")
            if str(msg).startswith("NEED_REBOOT:"):
                text = str(msg).split(":", 1)[-1].strip()
                QMessageBox.information(self, APP_NAME, text)
            else:
                QMessageBox.warning(self, APP_NAME, msg)
            self.refresh()

        def _on_prog(done_b, total, speed):
            if total == 0 and done_b == 0:
                self.progress.setRange(0, 0)
                self.lbl_progress.setText("Đang cài Docker Desktop…")
                return
            self._on_download_progress(done_b, total, speed)

        def _on_status(msg: str):
            self._append(msg)
            low = msg.lower()
            if "kiểm tra thành phần" in low or "cài thành phần" in low:
                self.progress.setRange(0, 0)
                self.lbl_progress.setText(msg)
            elif "đang tải docker" in low:
                self.progress.setRange(0, 100)
                self.progress.setValue(0)
                self.lbl_progress.setText("0%  ·  Chuẩn bị tải Docker…")
            elif "tải xong" in low or "đang cài docker" in low:
                self.progress.setRange(0, 0)
                self.lbl_progress.setText("Đang cài Docker Desktop…")

        self._worker.ok.connect(_ok)
        self._worker.err.connect(_err)
        self._worker.progress.connect(_on_prog)
        self._worker.status.connect(_on_status)
        self._worker.start()

    def _start_docker(self):
        self._append("Đang mở Docker…")

        def work():
            if not start_docker_desktop():
                raise RuntimeError("Không mở được Docker trên máy.")
            if not wait_for_docker(timeout_sec=180):
                raise RuntimeError(
                    "Docker chưa sẵn sàng sau 3 phút.\n"
                    "Mở Docker thủ công, đợi ổn định rồi bấm Kiểm tra lại."
                )
            return True

        def done(_):
            self._append("✓ Docker đã chạy")
            st = probe_status(settings.docker_image)
            if st.docker_running and not st.image_ready:
                self._load_image()
            else:
                self.refresh()

        self._run(work, on_ok=done, indeterminate=True)

    def _load_image(self):
        self._append(f"Đang nạp {settings.docker_image}…")

        def work():
            ok, msg = load_bundled_image(settings.docker_image)
            if not ok:
                raise RuntimeError(msg)
            return msg

        def done(msg):
            self._append(f"✓ {msg}")
            self.refresh()

        self._run(work, on_ok=done, indeterminate=True)


def needs_setup() -> bool:
    """Chỉ check Docker/image — không gọi WSL (tránh treo UI trước khi mở wizard)."""
    try:
        if not is_docker_desktop_installed():
            return True
        if not is_docker_engine_ready(timeout_sec=2.0):
            return True
        return not image_exists(settings.docker_image)
    except Exception:
        return True



def run_setup_if_needed(parent=None) -> bool:
    """Luôn hiện bảng Docker/WSL khi mở app. True = vào app; False = thoát."""
    dlg = SetupWizardDialog(parent)
    dlg.setWindowModality(Qt.ApplicationModal)
    # Ép hiện trên Windows (tránh dialog nằm dưới / không paint)
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    app = QApplication.instance()
    if app is not None:
        app.processEvents()
    result = dlg.exec_()
    if result == QDialog.Accepted:
        return True
    try:
        st = probe_status(settings.docker_image)
        if st.docker_running and st.image_ready:
            return True
    except Exception:
        pass
    reply = QMessageBox.question(
        parent,
        APP_NAME,
        "Môi trường chưa sẵn sàng. Vẫn mở app?\n"
        "(Start proxy sẽ lỗi cho đến khi Docker + image OK)",
        QMessageBox.Yes | QMessageBox.No,
    )
    return reply == QMessageBox.Yes
