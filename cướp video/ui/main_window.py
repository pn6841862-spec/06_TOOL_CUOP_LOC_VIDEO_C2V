"""Main Window for BETA TOOL - Auto YouTube to TikTok Reup."""

from __future__ import annotations

import datetime
import os
import subprocess
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager, ReupConfig, VideoRecord
from core.tiktok_uploader import TikTokUploader
from core.worker import ReupWorker
from core.youtube_monitor import YouTubeChannelResolver, YouTubeMonitor
from ui.theme import APP_NAME, APP_TAGLINE, APP_VERSION, LIGHT_STYLE


class LoginWorker(QThread):
    """Thread to open browser for TikTok login without freezing GUI."""

    log_signal = Signal(str)
    done_signal = Signal(bool)

    def run(self):
        uploader = TikTokUploader()
        try:
            uploader.open_login_browser(callback=lambda msg: self.log_signal.emit(msg))
            logged_in = uploader.is_logged_in()
            self.done_signal.emit(logged_in)
        except Exception as e:
            self.log_signal.emit(f"❌ Lỗi đăng nhập TikTok: {e}")
            self.done_signal.emit(False)


class ResolveWorker(QThread):
    """Thread to resolve YouTube channel ID from URL or @handle."""

    resolved = Signal(str, str)  # (channel_id, channel_title)
    failed = Signal(str)

    def __init__(self, raw_input: str):
        super().__init__()
        self.raw_input = raw_input

    def run(self):
        try:
            ch_id, title = YouTubeChannelResolver.resolve_channel(self.raw_input)
            self.resolved.emit(ch_id, title)
        except Exception as e:
            self.failed.emit(str(e))


class MainWindow(QMainWindow):
    """Main Application Window."""

    def __init__(self):
        super().__init__()
        self.cfg_mgr = ConfigManager()
        self.worker = ReupWorker(self.cfg_mgr)
        self.login_worker: Optional[LoginWorker] = None
        self.resolve_worker: Optional[ResolveWorker] = None

        self.setWindowTitle(f"{APP_NAME} — {APP_TAGLINE} {APP_VERSION}")
        self.resize(1120, 780)
        self.setStyleSheet(LIGHT_STYLE)

        self._build_ui()
        self._wire_signals()
        self._load_saved_data()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(18, 16, 18, 14)
        main_layout.setSpacing(12)

        # ── 1. Top Header ──────────────────────────────────────────
        header_card = QFrame()
        header_card.setObjectName("card")
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(12, 10, 12, 10)

        brand_col = QVBoxLayout()
        brand_row = QHBoxLayout()
        brand_lbl = QLabel(APP_NAME)
        brand_lbl.setObjectName("headerBrand")
        ver_lbl = QLabel(APP_VERSION)
        ver_lbl.setStyleSheet(
            "background: #eff6ff; color: #2563eb; font-weight: 800; font-size: 11px; "
            "padding: 2px 7px; border-radius: 5px; border: 1px solid #bfdbfe;"
        )
        brand_row.addWidget(brand_lbl)
        brand_row.addWidget(ver_lbl)
        brand_row.addStretch()

        tagline_lbl = QLabel(APP_TAGLINE)
        tagline_lbl.setObjectName("headerSub")
        brand_col.addLayout(brand_row)
        brand_col.addWidget(tagline_lbl)
        h_layout.addLayout(brand_col)

        h_layout.addStretch()

        # Engine state badge
        self.status_pill = QLabel("⏹ Đã dừng")
        self.status_pill.setStyleSheet(
            "background: #f1f5f9; color: #475569; font-weight: 800; font-size: 13px; "
            "padding: 6px 14px; border-radius: 8px; border: 1.5px solid #cbd5e1;"
        )
        h_layout.addWidget(self.status_pill)
        main_layout.addWidget(header_card)

        # ── 2. Channel & Method Configuration Bar ──────────────────
        config_card = QFrame()
        config_card.setObjectName("card")
        c_layout = QVBoxLayout(config_card)
        c_layout.setContentsMargins(14, 12, 14, 12)
        c_layout.setSpacing(10)

        # Row 1: Channel input + Resolve
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("<b>Kênh YouTube mục tiêu:</b>"))
        self.txt_channel = QLineEdit()
        self.txt_channel.setPlaceholderText("Nhập @handle (vd: @MrBeast), URL kênh, hoặc Channel ID (UC...)")
        row1.addWidget(self.txt_channel, stretch=1)

        self.btn_resolve = QPushButton("🔍 Kiểm tra kênh")
        self.btn_resolve.setObjectName("btnPrimary")
        row1.addWidget(self.btn_resolve)
        c_layout.addLayout(row1)

        # Row 2: Method selection (RSS vs API v3)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("<b>Phương thức phát hiện video:</b>"))
        self.rb_rss = QRadioButton("🟢 YouTube RSS Feed (Khuyên dùng - Miễn phí 100%, 0 Quota, không cần Key)")
        self.rb_api = QRadioButton("⚡ YouTube Data API v3 (Yêu cầu API Key)")
        self.method_group = QButtonGroup()
        self.method_group.addButton(self.rb_rss, 1)
        self.method_group.addButton(self.rb_api, 2)
        self.rb_rss.setChecked(True)
        row2.addWidget(self.rb_rss)
        row2.addWidget(self.rb_api)
        row2.addStretch()
        c_layout.addLayout(row2)

        # Row 3: Action Buttons
        row3 = QHBoxLayout()
        self.btn_start = QPushButton("▶ Bắt đầu tự động")
        self.btn_start.setObjectName("btnStart")
        self.btn_stop = QPushButton("⏹ Dừng")
        self.btn_stop.setObjectName("btnStop")
        self.btn_stop.setEnabled(False)

        self.btn_scan_now = QPushButton("⚡ Quét thử ngay")
        self.btn_open_folder = QPushButton("📂 Mở thư mục video")

        row3.addWidget(self.btn_start)
        row3.addWidget(self.btn_stop)
        row3.addWidget(self.btn_scan_now)
        row3.addWidget(self.btn_open_folder)
        row3.addStretch()

        self.lbl_countdown = QLabel("Lần quét kế: —")
        self.lbl_countdown.setStyleSheet("font-weight: 700; color: #1e293b;")
        row3.addWidget(self.lbl_countdown)
        c_layout.addLayout(row3)

        main_layout.addWidget(config_card)

        # ── 3. Quick Stats Cards ───────────────────────────────────
        stats_layout = QHBoxLayout()
        stats_layout.setSpacing(10)

        self.card_detected, self.lbl_stat_detected = self._make_stat_card("VIDEO PHÁT HIỆN", "0")
        self.card_downloaded, self.lbl_stat_downloaded = self._make_stat_card("ĐÃ TẢI VỀ", "0", color="#15803d")
        self.card_uploaded, self.lbl_stat_uploaded = self._make_stat_card("ĐÃ ĐĂNG TIKTOK", "0", color="#2563eb")
        self.card_tiktok_status, self.lbl_stat_tiktok = self._make_stat_card("TIKTOK SESSION", "Chưa kết nối", color="#dc2626")

        stats_layout.addWidget(self.card_detected)
        stats_layout.addWidget(self.card_downloaded)
        stats_layout.addWidget(self.card_uploaded)
        stats_layout.addWidget(self.card_tiktok_status)
        main_layout.addLayout(stats_layout)

        # ── 4. Main Tabs ───────────────────────────────────────────
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_table_tab(), "📋 Danh sách Video & Tiến trình")
        self.tabs.addTab(self._build_tiktok_tab(), "📱 Cài đặt TikTok (Upload)")
        self.tabs.addTab(self._build_settings_tab(), "⚙️ Cài đặt & API Key")
        self.tabs.addTab(self._build_logs_tab(), "📝 Nhật ký hoạt động")
        main_layout.addWidget(self.tabs, stretch=1)

        # Status bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Sẵn sàng")

    def _make_stat_card(self, label: str, init_val: str, color: str = "#0f172a") -> tuple[QFrame, QLabel]:
        card = QFrame()
        card.setObjectName("statCard")
        vl = QVBoxLayout(card)
        vl.setContentsMargins(10, 8, 10, 8)
        vl.setSpacing(2)

        lbl_val = QLabel(init_val)
        lbl_val.setObjectName("statNumber")
        if color != "#0f172a":
            lbl_val.setStyleSheet(f"color: {color};")

        lbl_title = QLabel(label)
        lbl_title.setObjectName("statLabel")

        vl.addWidget(lbl_title)
        vl.addWidget(lbl_val)
        return card, lbl_val

    def _build_table_tab(self) -> QWidget:
        pane = QWidget()
        v = QVBoxLayout(pane)
        v.setContentsMargins(10, 10, 10, 10)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "Thời gian", "Video ID", "Tiêu đề", "Loại", "Tải về", "Đăng TikTok", "Thao tác"
        ])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.table.setAlternatingRowColors(True)

        v.addWidget(self.table)
        return pane

    def _build_tiktok_tab(self) -> QWidget:
        pane = QWidget()
        v = QVBoxLayout(pane)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(12)

        # Login box
        box_auth = QGroupBox("1. Xác thực tài khoản TikTok")
        b_lay = QHBoxLayout(box_auth)
        self.btn_tiktok_login = QPushButton("🔑 Mở trình duyệt đăng nhập TikTok (Lưu phiên)")
        self.btn_tiktok_login.setObjectName("btnTikTok")
        b_lay.addWidget(self.btn_tiktok_login)

        self.lbl_tiktok_acc_status = QLabel("Trạng thái: Đang kiểm tra...")
        self.lbl_tiktok_acc_status.setStyleSheet("font-weight: 700; color: #1e293b;")
        b_lay.addWidget(self.lbl_tiktok_acc_status)
        b_lay.addStretch()
        v.addWidget(box_auth)

        # Upload parameters
        box_settings = QGroupBox("2. Cấu hình tự động đăng")
        s_lay = QVBoxLayout(box_settings)
        s_lay.setSpacing(10)

        self.chk_auto_upload = QCheckBox("Bật tự động đăng lên TikTok ngay khi tải xong video mới")
        self.chk_auto_upload.setChecked(True)
        s_lay.addWidget(self.chk_auto_upload)

        # Privacy
        p_row = QHBoxLayout()
        p_row.addWidget(QLabel("<b>Quyền riêng tư khi đăng:</b>"))
        self.rb_priv_private = QRadioButton("Riêng tư (Chỉ mình tôi - Khuyên dùng để test)")
        self.rb_priv_public = QRadioButton("Công khai (Public)")
        self.rb_priv_friends = QRadioButton("Bạn bè (Friends)")
        self.priv_group = QButtonGroup()
        self.priv_group.addButton(self.rb_priv_private, 1)
        self.priv_group.addButton(self.rb_priv_public, 2)
        self.priv_group.addButton(self.rb_priv_friends, 3)
        self.rb_priv_private.setChecked(True)
        p_row.addWidget(self.rb_priv_private)
        p_row.addWidget(self.rb_priv_public)
        p_row.addWidget(self.rb_priv_friends)
        p_row.addStretch()
        s_lay.addLayout(p_row)

        # Caption template
        s_lay.addWidget(QLabel("<b>Mẫu Tiêu đề / Caption đăng TikTok:</b> (Hỗ trợ <code>{title}</code>, <code>{channel}</code>)"))
        self.txt_caption_template = QPlainTextEdit()
        self.txt_caption_template.setMaximumHeight(80)
        self.txt_caption_template.setPlainText("{title}\n\n#fyp #viral #trending #shorts")
        s_lay.addWidget(self.txt_caption_template)

        # Hashtags
        h_row = QHBoxLayout()
        h_row.addWidget(QLabel("<b>Hashtags bổ sung:</b>"))
        self.txt_hashtags = QLineEdit("#fyp #viral #trending")
        h_row.addWidget(self.txt_hashtags)
        s_lay.addLayout(h_row)

        v.addWidget(box_settings)
        v.addStretch()
        return pane

    def _build_settings_tab(self) -> QWidget:
        pane = QWidget()
        v = QVBoxLayout(pane)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        # API Key input
        self.txt_api_key = QLineEdit()
        self.txt_api_key.setPlaceholderText("Dán YouTube Data API v3 Key vào đây (nếu chọn Cách 2)")
        form.addRow("<b>YouTube Data API Key:</b>", self.txt_api_key)

        # Scan Interval
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 120)
        self.spin_interval.setValue(2)
        self.spin_interval.setSuffix(" phút")
        form.addRow("<b>Tần suất quét kênh:</b>", self.spin_interval)

        # Duration Filter
        self.combo_filter = QComboBox()
        self.combo_filter.addItems([
            "Cả video ngắn (Shorts) và video dài",
            "Chỉ video ngắn (Shorts <= 60 giây)",
            "Chỉ video dài (> 60 giây)",
        ])
        form.addRow("<b>Bộ lọc loại video:</b>", self.combo_filter)

        # Download Directory
        d_row = QHBoxLayout()
        self.txt_down_dir = QLineEdit()
        self.btn_browse_dir = QPushButton("Chọn thư mục...")
        d_row.addWidget(self.txt_down_dir, stretch=1)
        d_row.addWidget(self.btn_browse_dir)
        form.addRow("<b>Thư mục lưu video:</b>", d_row)

        v.addLayout(form)

        # Save config button
        self.btn_save_config = QPushButton("💾 Lưu cấu hình")
        self.btn_save_config.setObjectName("btnPrimary")
        v.addWidget(self.btn_save_config)
        v.addStretch()
        return pane

    def _build_logs_tab(self) -> QWidget:
        pane = QWidget()
        v = QVBoxLayout(pane)
        v.setContentsMargins(10, 10, 10, 10)

        t_row = QHBoxLayout()
        t_row.addWidget(QLabel("<b>Nhật ký hoạt động thời gian thực:</b>"))
        t_row.addStretch()
        self.btn_clear_log = QPushButton("Xóa nhật ký")
        t_row.addWidget(self.btn_clear_log)
        v.addLayout(t_row)

        self.txt_logs = QPlainTextEdit()
        self.txt_logs.setReadOnly(True)
        self.txt_logs.setStyleSheet(
            "background: #ffffff; color: #0f172a; font-family: 'JetBrains Mono', Consolas, monospace; "
            "font-size: 12.5px; border: 1.5px solid #cbd5e1; border-radius: 6px; padding: 8px;"
        )
        v.addWidget(self.txt_logs)
        return pane

    def _wire_signals(self):
        self.btn_resolve.clicked.connect(self._on_resolve_channel)
        self.btn_start.clicked.connect(self._on_start_worker)
        self.btn_stop.clicked.connect(self._on_stop_worker)
        self.btn_scan_now.clicked.connect(self._on_scan_now)
        self.btn_open_folder.clicked.connect(self._on_open_folder)
        self.btn_save_config.clicked.connect(self._on_save_config)
        self.btn_browse_dir.clicked.connect(self._on_browse_dir)
        self.btn_tiktok_login.clicked.connect(self._on_tiktok_login)
        self.btn_clear_log.clicked.connect(self.txt_logs.clear)

        # Worker signals
        self.worker.log_signal.connect(self._append_log)
        self.worker.status_changed.connect(self._on_worker_status)
        self.worker.countdown_signal.connect(self._on_worker_countdown)
        self.worker.video_detected.connect(self._on_video_detected)
        self.worker.video_updated.connect(self._on_video_updated)

    def _load_saved_data(self):
        cfg = self.cfg_mgr.config
        self.txt_channel.setText(cfg.youtube_channel)
        if cfg.monitor_method == "api":
            self.rb_api.setChecked(True)
        else:
            self.rb_rss.setChecked(True)

        if cfg.youtube_api_keys:
            self.txt_api_key.setText(cfg.youtube_api_keys[0])

        self.spin_interval.setValue(cfg.scan_interval_min)
        if cfg.duration_filter == "shorts_only":
            self.combo_filter.setCurrentIndex(1)
        elif cfg.duration_filter == "long_only":
            self.combo_filter.setCurrentIndex(2)
        else:
            self.combo_filter.setCurrentIndex(0)

        self.txt_down_dir.setText(cfg.download_dir)
        self.chk_auto_upload.setChecked(cfg.auto_upload_tiktok)

        if cfg.tiktok_privacy == "public":
            self.rb_priv_public.setChecked(True)
        elif cfg.tiktok_privacy == "friends":
            self.rb_priv_friends.setChecked(True)
        else:
            self.rb_priv_private.setChecked(True)

        self.txt_caption_template.setPlainText(cfg.caption_template)
        self.txt_hashtags.setText(cfg.custom_hashtags)

        # Check TikTok login status
        self._check_tiktok_session()

        # Populate history table
        self._populate_table()

    def _check_tiktok_session(self):
        uploader = TikTokUploader()
        logged_in = uploader.is_logged_in()
        if logged_in:
            self.lbl_tiktok_acc_status.setText("Trạng thái: 🟢 Đã lưu phiên đăng nhập TikTok")
            self.lbl_tiktok_acc_status.setStyleSheet("font-weight: 800; color: #15803d;")
            self.lbl_stat_tiktok.setText("Đã sẵn sàng")
            self.lbl_stat_tiktok.setStyleSheet("color: #15803d;")
        else:
            self.lbl_tiktok_acc_status.setText("Trạng thái: ⚪ Chưa đăng nhập (Bấm nút bên cạnh để đăng nhập)")
            self.lbl_tiktok_acc_status.setStyleSheet("font-weight: 700; color: #dc2626;")
            self.lbl_stat_tiktok.setText("Chưa kết nối")
            self.lbl_stat_tiktok.setStyleSheet("color: #dc2626;")

    def _populate_table(self):
        self.table.setRowCount(0)
        history = self.cfg_mgr.history
        detected_count = len(history)
        downloaded_count = sum(1 for v in history.values() if v.download_status == "DOWNLOADED")
        uploaded_count = sum(1 for v in history.values() if v.upload_status == "UPLOADED")

        self.lbl_stat_detected.setText(str(detected_count))
        self.lbl_stat_downloaded.setText(str(downloaded_count))
        self.lbl_stat_uploaded.setText(str(uploaded_count))

        for rec in reversed(list(history.values())):
            self._add_or_update_table_row(rec)

    def _add_or_update_table_row(self, rec: VideoRecord):
        # Check if already in table
        for r in range(self.table.rowCount()):
            if self.table.item(r, 1) and self.table.item(r, 1).text() == rec.video_id:
                self._fill_row(r, rec)
                return

        row = self.table.rowCount()
        self.table.insertRow(row)
        self._fill_row(row, rec)

    def _fill_row(self, row: int, rec: VideoRecord):
        self.table.setItem(row, 0, QTableWidgetItem(rec.timestamp or rec.published_at[:10]))
        self.table.setItem(row, 1, QTableWidgetItem(rec.video_id))
        self.table.setItem(row, 2, QTableWidgetItem(rec.title))

        kind = "Shorts" if rec.is_short else "Video dài"
        self.table.setItem(row, 3, QTableWidgetItem(kind))

        # Download status
        dl_item = QTableWidgetItem(rec.download_status)
        if rec.download_status == "DOWNLOADED":
            dl_item.setForeground(QColor("#15803d"))
        elif rec.download_status == "FAILED":
            dl_item.setForeground(QColor("#dc2626"))
        self.table.setItem(row, 4, dl_item)

        # Upload status
        up_item = QTableWidgetItem(rec.upload_status)
        if rec.upload_status == "UPLOADED":
            up_item.setForeground(QColor("#2563eb"))
        elif rec.upload_status == "FAILED":
            up_item.setForeground(QColor("#dc2626"))
        self.table.setItem(row, 5, up_item)

        # Action: Open file
        btn_open = QPushButton("Xem file")
        btn_open.setFixedHeight(26)
        if rec.download_path and os.path.exists(rec.download_path):
            btn_open.clicked.connect(lambda _, p=rec.download_path: self._open_file(p))
        else:
            btn_open.setEnabled(False)
        self.table.setCellWidget(row, 6, btn_open)

    def _open_file(self, path: str):
        if os.path.exists(path):
            os.startfile(path)

    # ── Actions ──────────────────────────────────────────────────
    def _on_resolve_channel(self):
        val = self.txt_channel.text().strip()
        if not val:
            QMessageBox.warning(self, "Chưa nhập kênh", "Vui lòng nhập Channel ID, @handle hoặc link kênh YouTube.")
            return

        self.btn_resolve.setEnabled(False)
        self.btn_resolve.setText("Đang tìm...")
        self.status_bar.showMessage("Đang nhận diện Channel ID từ YouTube...")

        self.resolve_worker = ResolveWorker(val)
        self.resolve_worker.resolved.connect(self._on_channel_resolved)
        self.resolve_worker.failed.connect(self._on_channel_resolve_failed)
        self.resolve_worker.start()

    def _on_channel_resolved(self, ch_id: str, title: str):
        self.btn_resolve.setEnabled(True)
        self.btn_resolve.setText("🔍 Kiểm tra kênh")
        self.cfg_mgr.config.youtube_channel = self.txt_channel.text().strip()
        self.cfg_mgr.config.resolved_channel_id = ch_id
        self.cfg_mgr.config.channel_title = title
        self.cfg_mgr.save_config()

        self._append_log(f"✅ Đã tìm thấy kênh: '{title}' (Channel ID: {ch_id})", "success")
        QMessageBox.information(
            self,
            "Thành công",
            f"Đã tìm thấy kênh YouTube:\n\n• Tên kênh: {title}\n• Channel ID: {ch_id}"
        )
        self.status_bar.showMessage(f"Kênh mục tiêu: {title}")

    def _on_channel_resolve_failed(self, err_msg: str):
        self.btn_resolve.setEnabled(True)
        self.btn_resolve.setText("🔍 Kiểm tra kênh")
        self._append_log(f"❌ Không tìm thấy kênh: {err_msg}", "error")
        QMessageBox.critical(self, "Lỗi kiểm tra kênh", f"Không thể lấy thông tin kênh:\n{err_msg}")

    def _on_start_worker(self):
        self._apply_inputs_to_config()
        self.cfg_mgr.save_config()

        if not self.cfg_mgr.config.resolved_channel_id and not self.cfg_mgr.config.youtube_channel:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập kênh YouTube cần theo dõi.")
            return

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.status_pill.setText("🟢 Đang theo dõi")
        self.status_pill.setStyleSheet(
            "background: #f0fdf4; color: #15803d; font-weight: 800; font-size: 13px; "
            "padding: 6px 14px; border-radius: 8px; border: 1.5px solid #16a34a;"
        )

        if not self.worker.isRunning():
            self.worker.start()

    def _on_stop_worker(self):
        self.worker.request_stop()
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.status_pill.setText("⏹ Đã dừng")
        self.status_pill.setStyleSheet(
            "background: #f1f5f9; color: #475569; font-weight: 800; font-size: 13px; "
            "padding: 6px 14px; border-radius: 8px; border: 1.5px solid #cbd5e1;"
        )

    def _on_scan_now(self):
        self._apply_inputs_to_config()
        self.cfg_mgr.save_config()

        if not self.worker.isRunning():
            self._append_log("⚡ Đang quét thử kênh ngay lập tức...", "info")
            # Run one-shot scan in thread
            self.worker.start()
        else:
            self.worker.trigger_scan_now()

    def _on_open_folder(self):
        d = self.cfg_mgr.config.download_dir
        if not os.path.exists(d):
            os.makedirs(d, exist_ok=True)
        os.startfile(d)

    def _on_save_config(self):
        self._apply_inputs_to_config()
        self.cfg_mgr.save_config()
        self._append_log("💾 Đã lưu cấu hình thành công.", "success")
        QMessageBox.information(self, "Đã lưu", "Cấu hình đã được lưu thành công.")

    def _on_browse_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu video", self.txt_down_dir.text())
        if folder:
            self.txt_down_dir.setText(folder)

    def _on_tiktok_login(self):
        self.btn_tiktok_login.setEnabled(False)
        self.btn_tiktok_login.setText("Đang mở trình duyệt đăng nhập...")
        self.login_worker = LoginWorker()
        self.login_worker.log_signal.connect(lambda msg: self._append_log(msg, "info"))
        self.login_worker.done_signal.connect(self._on_login_finished)
        self.login_worker.start()

    def _on_login_finished(self, success: bool):
        self.btn_tiktok_login.setEnabled(True)
        self.btn_tiktok_login.setText("🔑 Mở trình duyệt đăng nhập TikTok (Lưu phiên)")
        self._check_tiktok_session()
        if success:
            QMessageBox.information(self, "Đăng nhập thành công", "Đã lưu phiên đăng nhập TikTok thành công!")
        else:
            QMessageBox.warning(self, "Chưa hoàn tất", "Chưa phát hiện phiên đăng nhập. Bạn có thể bấm thử lại bất cứ lúc nào.")

    def _apply_inputs_to_config(self):
        cfg = self.cfg_mgr.config
        cfg.youtube_channel = self.txt_channel.text().strip()
        cfg.monitor_method = "api" if self.rb_api.isChecked() else "rss"
        api_k = self.txt_api_key.text().strip()
        cfg.youtube_api_keys = [api_k] if api_k else []
        cfg.scan_interval_min = self.spin_interval.value()

        idx = self.combo_filter.currentIndex()
        if idx == 1:
            cfg.duration_filter = "shorts_only"
        elif idx == 2:
            cfg.duration_filter = "long_only"
        else:
            cfg.duration_filter = "all"

        cfg.download_dir = self.txt_down_dir.text().strip() or str(self.cfg_mgr.base_dir / "downloads")
        cfg.auto_upload_tiktok = self.chk_auto_upload.isChecked()

        if self.rb_priv_public.isChecked():
            cfg.tiktok_privacy = "public"
        elif self.rb_priv_friends.isChecked():
            cfg.tiktok_privacy = "friends"
        else:
            cfg.tiktok_privacy = "private"

        cfg.caption_template = self.txt_caption_template.toPlainText().strip()
        cfg.custom_hashtags = self.txt_hashtags.text().strip()

    def _append_log(self, text: str, level: str = "info"):
        now = datetime.datetime.now().strftime("%H:%M:%S")
        prefix = f"[{now}] "
        self.txt_logs.appendPlainText(prefix + text)
        self.status_bar.showMessage(text[:100])

    def _on_worker_status(self, text: str):
        self.status_bar.showMessage(text)

    def _on_worker_countdown(self, sec_left: int):
        m, s = divmod(sec_left, 60)
        self.lbl_countdown.setText(f"Lần quét kế: {m:02d}:{s:02d}")

    def _on_video_detected(self, rec: VideoRecord):
        self._add_or_update_table_row(rec)
        self.lbl_stat_detected.setText(str(len(self.cfg_mgr.history)))

    def _on_video_updated(self, rec: VideoRecord):
        self._add_or_update_table_row(rec)
        history = self.cfg_mgr.history
        self.lbl_stat_downloaded.setText(str(sum(1 for v in history.values() if v.download_status == "DOWNLOADED")))
        self.lbl_stat_uploaded.setText(str(sum(1 for v in history.values() if v.upload_status == "UPLOADED")))

    def closeEvent(self, event):
        if self.worker.isRunning():
            self.worker.request_stop()
            self.worker.wait(2000)
        event.accept()

