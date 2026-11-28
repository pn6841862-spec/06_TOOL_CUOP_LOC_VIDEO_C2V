"""Tab 1 (Chức năng chính) matching C2V TOOL main interface."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.ffmpeg_utils import VIDEO_EXTENSIONS, list_media_files, probe_video, run_ffmpeg
from core.main_processor import (
    CustomTextItem,
    MainToolConfig,
    build_main_ffmpeg_command,
    classify_videos_by_aspect,
    process_main_batch,
    split_videos_into_folders,
)
from ui.preview_canvas import PreviewCanvas
from ui.workers import TaskWorker


class CropDialog(QDialog):
    """Dialog to adjust crop percentages (left/right/top/bottom)."""

    def __init__(self, cfg: MainToolConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cắt xén khung hình (Crop %)")
        form = QFormLayout(self)
        self.sp_left = QDoubleSpinBox()
        self.sp_right = QDoubleSpinBox()
        self.sp_top = QDoubleSpinBox()
        self.sp_bot = QDoubleSpinBox()
        for sp, val in (
            (self.sp_left, cfg.crop_left * 100),
            (self.sp_right, cfg.crop_right * 100),
            (self.sp_top, cfg.crop_top * 100),
            (self.sp_bot, cfg.crop_bottom * 100),
        ):
            sp.setRange(0.0, 45.0)
            sp.setSuffix(" %")
            sp.setValue(val)
        form.addRow("Cắt trái:", self.sp_left)
        form.addRow("Cắt phải:", self.sp_right)
        form.addRow("Cắt trên:", self.sp_top)
        form.addRow("Cắt dưới:", self.sp_bot)
        btn = QPushButton("Áp dụng")
        btn.setProperty("variant", "primary")
        btn.clicked.connect(self.accept)
        form.addRow(btn)

    def values(self) -> tuple[float, float, float, float]:
        return (
            self.sp_left.value() / 100.0,
            self.sp_right.value() / 100.0,
            self.sp_top.value() / 100.0,
            self.sp_bot.value() / 100.0,
        )


class TabMain(QWidget):
    """Batch video editor / splitter / watermarker / subtitle tab."""

    log_signal = Signal(str)
    progress_signal = Signal(int)
    status_signal = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cfg = MainToolConfig()
        self.worker: Optional[TaskWorker] = None
        self._syncing = False
        self._build_ui()
        self._sync_ui_from_cfg()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # --- Files & Basic Settings ---
        top_box = QGroupBox("Files & Basic Settings")
        top_lay = QVBoxLayout(top_box)
        top_lay.setSpacing(5)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Input:"))
        self.ed_input = QLineEdit()
        row1.addWidget(self.ed_input, 2)
        btn_in = QPushButton("Chọn")
        btn_in.setProperty("variant", "primary")
        btn_in.clicked.connect(self._pick_input)
        row1.addWidget(btn_in)

        row1.addWidget(QLabel("Output:"))
        self.ed_output = QLineEdit()
        row1.addWidget(self.ed_output, 2)
        btn_out = QPushButton("Chọn")
        btn_out.setProperty("variant", "primary")
        btn_out.clicked.connect(self._pick_output)
        row1.addWidget(btn_out)

        self.btn_start = QPushButton("▶ BẮT ĐẦU")
        self.btn_start.setProperty("variant", "primary")
        self.btn_start.clicked.connect(self._start_batch)
        row1.addWidget(self.btn_start)

        self.btn_stop = QPushButton("■ DỪNG")
        self.btn_stop.setProperty("variant", "danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_batch)
        row1.addWidget(self.btn_stop)

        btn_save = QPushButton("Lưu cấu hình")
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(self._save_preset)
        row1.addWidget(btn_save)

        btn_load = QPushButton("Tải cấu hình")
        btn_load.setProperty("variant", "primary")
        btn_load.clicked.connect(self._load_preset)
        row1.addWidget(btn_load)

        self.chk_strip_accents = QCheckBox("XÓA DẤU")
        row1.addWidget(self.chk_strip_accents)
        top_lay.addLayout(row1)

        # Row 2: Parts / duration / range mode / threads
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Số phần:"))
        self.sp_parts = QSpinBox()
        self.sp_parts.setRange(1, 200)
        row2.addWidget(self.sp_parts)

        row2.addWidget(QLabel("Thời lượng(s):"))
        self.sp_dur = QDoubleSpinBox()
        self.sp_dur.setRange(1.0, 3600.0)
        row2.addWidget(self.sp_dur)

        row2.addWidget(QLabel("Từ giây:"))
        self.sp_from = QDoubleSpinBox()
        self.sp_from.setRange(0.0, 36000.0)
        row2.addWidget(self.sp_from)

        row2.addWidget(QLabel("đến:"))
        self.sp_to = QDoubleSpinBox()
        self.sp_to.setRange(0.0, 36000.0)
        row2.addWidget(self.sp_to)

        self.mode_group = QButtonGroup(self)
        self.rb_range = QRadioButton("Chọn khoảng giây")
        self.rb_full = QRadioButton("Toàn bộ video")
        self.rb_head = QRadioButton("Chỉ phần đầu")
        self.rb_mid = QRadioButton("Chỉ phần giữa")
        self.rb_tail = QRadioButton("Chỉ phần cuối")
        for rb in (self.rb_range, self.rb_full, self.rb_head, self.rb_mid, self.rb_tail):
            self.mode_group.addButton(rb)
            row2.addWidget(rb)

        row2.addWidget(QLabel("Render đa luồng:"))
        self.sp_threads = QSpinBox()
        self.sp_threads.setRange(1, 16)
        row2.addWidget(self.sp_threads)
        top_lay.addLayout(row2)

        # Row 3: Trim edges + Custom Text Overlay + Auto Split
        row3 = QHBoxLayout()
        self.chk_trim = QCheckBox("Cắt vét đầu/đuôi")
        row3.addWidget(self.chk_trim)
        row3.addWidget(QLabel("Cắt đầu(s):"))
        self.sp_trim_s = QDoubleSpinBox()
        self.sp_trim_s.setRange(0.0, 600.0)
        row3.addWidget(self.sp_trim_s)
        row3.addWidget(QLabel("Cắt đuôi(s):"))
        self.sp_trim_e = QDoubleSpinBox()
        self.sp_trim_e.setRange(0.0, 600.0)
        row3.addWidget(self.sp_trim_e)

        self.chk_auto_part = QCheckBox("Tự Chia PART")
        row3.addWidget(self.chk_auto_part)
        row3.addWidget(QLabel("Số phần:"))
        self.sp_auto_parts = QSpinBox()
        self.sp_auto_parts.setRange(1, 50)
        row3.addWidget(self.sp_auto_parts)

        row3.addWidget(QLabel("Custom Text:"))
        self.ed_custom_text = QLineEdit()
        self.ed_custom_text.setPlaceholderText("Nhập chữ overlay thêm...")
        row3.addWidget(self.ed_custom_text, 1)
        self.sp_custom_size = QSpinBox()
        self.sp_custom_size.setRange(10, 120)
        self.sp_custom_size.setValue(28)
        row3.addWidget(self.sp_custom_size)
        btn_add_ct = QPushButton("+")
        btn_add_ct.clicked.connect(self._add_custom_text)
        row3.addWidget(btn_add_ct)
        btn_clr_ct = QPushButton("-")
        btn_clr_ct.clicked.connect(self._clear_custom_text)
        row3.addWidget(btn_clr_ct)
        top_lay.addLayout(row3)

        # Row 4: Options
        row4 = QHBoxLayout()
        self.chk_add_part = QCheckBox("Thêm PART")
        self.chk_add_title = QCheckBox("THÊM TIÊU ĐỀ")
        self.chk_one_folder = QCheckBox("Mỗi video 1 folder")
        self.chk_short_render = QCheckBox("Short Render")
        row4.addWidget(self.chk_add_part)
        row4.addWidget(self.chk_add_title)
        row4.addWidget(self.chk_one_folder)
        row4.addWidget(self.chk_short_render)
        row4.addWidget(QLabel("Phương pháp:"))
        self.cb_method = QComboBox()
        self.cb_method.addItems(["drawtext"])
        row4.addWidget(self.cb_method)
        row4.addWidget(QLabel("Định dạng:"))
        self.cb_format = QComboBox()
        self.cb_format.addItems(["9:16", "16:9", "1:1", "Gốc"])
        self.cb_format.currentTextChanged.connect(self._on_control_changed)
        row4.addWidget(self.cb_format)
        self.chk_del_src = QCheckBox("XÓA VIDEO SAU KHI CHẠY XONG")
        row4.addWidget(self.chk_del_src)
        row4.addStretch(1)
        top_lay.addLayout(row4)

        root.addWidget(top_box)

        # --- Middle Scrollable Preview + Controls ---
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        mid_container = QWidget()
        mid_grid = QGridLayout(mid_container)
        mid_grid.setSpacing(8)

        # Column 0: Nền Video + Position Controls
        left_col = QVBoxLayout()
        bg_box = QGroupBox("Nền Video")
        bg_form = QFormLayout(bg_box)
        self.cb_bg_style = QComboBox()
        self.cb_bg_style.addItems(["solid", "blur", "image"])
        self.cb_bg_style.currentTextChanged.connect(self._on_control_changed)
        bg_form.addRow("Kiểu:", self.cb_bg_style)

        bg_c_row = QHBoxLayout()
        self.btn_bg_color = QPushButton("#000000")
        self.btn_bg_color.clicked.connect(lambda: self._pick_color("bg_color", self.btn_bg_color))
        bg_c_row.addWidget(self.btn_bg_color)
        for preset_hex in ("#000000", "#FFFFFF", "#1E293B", "#7C3AED"):
            sw = QPushButton()
            sw.setFixedSize(20, 20)
            sw.setStyleSheet(f"background-color: {preset_hex}; border: 1px solid #64748b;")
            sw.clicked.connect(lambda _=False, h=preset_hex: self._set_bg_preset(h))
            bg_c_row.addWidget(sw)
        bg_form.addRow("Màu:", bg_c_row)

        bg_img_row = QHBoxLayout()
        self.ed_bg_img = QLineEdit()
        bg_img_row.addWidget(self.ed_bg_img)
        btn_bg_img = QPushButton("Ảnh")
        btn_bg_img.clicked.connect(self._pick_bg_image)
        bg_img_row.addWidget(btn_bg_img)
        bg_form.addRow("File nền:", bg_img_row)
        left_col.addWidget(bg_box)

        pos_box = QGroupBox("Position Controls & Actions")
        pos_grid = QGridLayout(pos_box)
        self.sp_sub_x = self._pct_spin(0.5)
        self.sp_sub_y = self._pct_spin(0.1)
        self.sp_main_x = self._pct_spin(0.5)
        self.sp_main_y = self._pct_spin(0.5)
        self.sp_main_w = self._pct_spin(1.0)
        self.sp_main_h = self._pct_spin(0.52)
        self.sp_part_x = self._pct_spin(0.5)
        self.sp_part_y = self._pct_spin(0.85)
        pos_grid.addWidget(QLabel("Subtitle X/Y:"), 0, 0)
        pos_grid.addWidget(self.sp_sub_x, 0, 1)
        pos_grid.addWidget(self.sp_sub_y, 0, 2)
        pos_grid.addWidget(QLabel("Main Pos X/Y:"), 1, 0)
        pos_grid.addWidget(self.sp_main_x, 1, 1)
        pos_grid.addWidget(self.sp_main_y, 1, 2)
        pos_grid.addWidget(QLabel("Main Size W/H:"), 2, 0)
        pos_grid.addWidget(self.sp_main_w, 2, 1)
        pos_grid.addWidget(self.sp_main_h, 2, 2)
        pos_grid.addWidget(QLabel("Part Text X/Y:"), 3, 0)
        pos_grid.addWidget(self.sp_part_x, 3, 1)
        pos_grid.addWidget(self.sp_part_y, 3, 2)

        btn_crop = QPushButton("✂ Cắt xén")
        btn_crop.setProperty("variant", "primary")
        btn_crop.clicked.connect(self._open_crop)
        pos_grid.addWidget(btn_crop, 4, 0)

        btn_classify = QPushButton("Phân loại định dạng Video")
        btn_classify.setProperty("variant", "primary")
        btn_classify.clicked.connect(self._classify_videos)
        pos_grid.addWidget(btn_classify, 4, 1, 1, 2)

        btn_split_fld = QPushButton("Tự chia video vào các folder")
        btn_split_fld.setProperty("variant", "primary")
        btn_split_fld.clicked.connect(self._split_folders)
        pos_grid.addWidget(btn_split_fld, 5, 0, 1, 3)

        logo_row = QHBoxLayout()
        self.chk_logo = QCheckBox("Logo")
        self.chk_logo.stateChanged.connect(self._on_control_changed)
        logo_row.addWidget(self.chk_logo)
        btn_logo = QPushButton("Chọn ảnh logo")
        btn_logo.setProperty("variant", "primary")
        btn_logo.clicked.connect(self._pick_logo)
        logo_row.addWidget(btn_logo)
        self.lbl_logo_name = QLabel("(chưa chọn)")
        logo_row.addWidget(self.lbl_logo_name)
        pos_grid.addLayout(logo_row, 6, 0, 1, 3)

        logo_sz_row = QHBoxLayout()
        logo_sz_row.addWidget(QLabel("Logo Size:"))
        self.sp_logo_size = self._pct_spin(0.18, 0.05, 0.8)
        logo_sz_row.addWidget(self.sp_logo_size)
        logo_sz_row.addWidget(QLabel("Opacity:"))
        self.sp_logo_op = self._pct_spin(1.0, 0.1, 1.0)
        logo_sz_row.addWidget(self.sp_logo_op)
        pos_grid.addLayout(logo_sz_row, 7, 0, 1, 3)

        left_col.addWidget(pos_box)
        mid_grid.addLayout(left_col, 0, 0)

        # Column 1: Live Preview Canvas
        prev_box = QGroupBox("Preview with Subtitle")
        prev_lay = QVBoxLayout(prev_box)
        self.canvas = PreviewCanvas(self.cfg)
        self.canvas.positions_changed.connect(self._sync_ui_from_cfg)
        prev_lay.addWidget(self.canvas, 1, Qt.AlignmentFlag.AlignCenter)
        mid_grid.addWidget(prev_box, 0, 1)

        # Column 2: Video Effects + Flip
        fx_box = QGroupBox("Video Effects & Transform")
        fx_lay = QFormLayout(fx_box)
        self.chk_keep_aspect = QCheckBox("Giữ tỉ lệ input")
        self.chk_keep_aspect.stateChanged.connect(self._on_control_changed)
        fx_lay.addRow(self.chk_keep_aspect)
        btn_reset = QPushButton("Reset All")
        btn_reset.setProperty("variant", "primary")
        btn_reset.clicked.connect(self._reset_all)
        fx_lay.addRow(btn_reset)
        self.chk_hflip = QCheckBox("Lật ngang")
        self.chk_vflip = QCheckBox("Lật dọc")
        fx_lay.addRow(self.chk_hflip, self.chk_vflip)

        self.sp_contrast = self._dbl_spin(1.0, 0.2, 3.0, 0.05)
        self.sp_sat = self._dbl_spin(1.0, 0.0, 3.0, 0.05)
        self.sp_bright = self._dbl_spin(0.0, -0.5, 0.5, 0.05)
        fx_lay.addRow("Tương phản:", self.sp_contrast)
        fx_lay.addRow("Độ bão hòa:", self.sp_sat)
        fx_lay.addRow("Độ sáng:", self.sp_bright)

        self.cb_effect = QComboBox()
        self.cb_effect.addItems(["None", "Zoom nhẹ", "Vignette", "Sharpen"])
        fx_lay.addRow("Hiệu ứng:", self.cb_effect)

        btn_preview_frame = QPushButton("Xem trước frame thật")
        btn_preview_frame.setProperty("variant", "primary")
        btn_preview_frame.clicked.connect(self._render_real_preview)
        fx_lay.addRow(btn_preview_frame)
        mid_grid.addWidget(fx_box, 0, 2)

        # Column 3: Quality, Audio, Text & Subtitle, Part Sizes
        right_col = QVBoxLayout()
        q_box = QGroupBox("Chất lượng & Audio")
        q_form = QFormLayout(q_box)
        self.cb_quality = QComboBox()
        self.cb_quality.addItems(["480p SD", "720p HD", "1080p Full HD"])
        self.cb_codec = QComboBox()
        self.cb_codec.addItems(["Tự động", "CPU (libx264)", "NVIDIA (h264_nvenc)", "Intel (h264_qsv)", "AMD (h264_amf)"])
        self.sp_speed = self._dbl_spin(1.0, 0.5, 3.0, 0.05)
        self.sp_vol = self._dbl_spin(1.0, 0.0, 3.0, 0.1)
        q_form.addRow("Quality:", self.cb_quality)
        q_form.addRow("Codec:", self.cb_codec)
        q_form.addRow("Tốc độ:", self.sp_speed)
        q_form.addRow("Âm lượng:", self.sp_vol)
        right_col.addWidget(q_box)

        txt_box = QGroupBox("Text & Subtitle / Part Sizes")
        txt_form = QFormLayout(txt_box)
        self.cb_font = QComboBox()
        self.cb_font.addItems(["Arial", "NotoSans", "Times", "Tahoma", "Calibri", "Segoe UI", "YuGothic"])
        self.chk_enable_sub = QCheckBox("Enable Subtitle")
        self.sp_sub_size = QSpinBox()
        self.sp_sub_size.setRange(12, 120)
        self.btn_sub_color = QPushButton("#000000")
        self.btn_sub_color.clicked.connect(lambda: self._pick_color("sub_color", self.btn_sub_color))
        self.chk_sub_bg = QCheckBox("BG Sub")
        self.btn_sub_bg_color = QPushButton("#FFFFFF")
        self.btn_sub_bg_color.clicked.connect(lambda: self._pick_color("sub_bg_color", self.btn_sub_bg_color))
        self.chk_sub_outline = QCheckBox("Viền Sub")

        self.sp_part_size = QSpinBox()
        self.sp_part_size.setRange(16, 150)
        self.btn_part_color = QPushButton("#000000")
        self.btn_part_color.clicked.connect(lambda: self._pick_color("part_color", self.btn_part_color))
        self.chk_part_bg = QCheckBox("BG Part")
        self.btn_part_bg_color = QPushButton("#FFFFFF")
        self.btn_part_bg_color.clicked.connect(lambda: self._pick_color("part_bg_color", self.btn_part_bg_color))
        self.chk_part_outline = QCheckBox("Viền Part")

        txt_form.addRow("Kiểu Chữ:", self.cb_font)
        txt_form.addRow(self.chk_enable_sub, self.sp_sub_size)
        txt_form.addRow("Sub Màu / BG:", self._hbox(self.btn_sub_color, self.chk_sub_bg, self.btn_sub_bg_color, self.chk_sub_outline))
        txt_form.addRow("Part Size:", self.sp_part_size)
        txt_form.addRow("Part Màu / BG:", self._hbox(self.btn_part_color, self.chk_part_bg, self.btn_part_bg_color, self.chk_part_outline))
        right_col.addWidget(txt_box)

        mid_grid.addLayout(right_col, 0, 3)
        scroll.setWidget(mid_container)
        root.addWidget(scroll, 1)

        # Wire live updates to canvas
        for w in (
            self.chk_add_part,
            self.chk_add_title,
            self.chk_enable_sub,
            self.chk_sub_bg,
            self.chk_part_bg,
            self.sp_sub_x,
            self.sp_sub_y,
            self.sp_main_x,
            self.sp_main_y,
            self.sp_main_w,
            self.sp_main_h,
            self.sp_part_x,
            self.sp_part_y,
            self.sp_logo_size,
            self.sp_logo_op,
        ):
            if isinstance(w, QCheckBox):
                w.stateChanged.connect(self._on_control_changed)
            else:
                w.valueChanged.connect(self._on_control_changed)

    def _hbox(self, *widgets: QWidget) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        for w in widgets:
            lay.addWidget(w)
        return box

    def _pct_spin(self, val: float, lo: float = 0.0, hi: float = 1.0) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setSingleStep(0.02)
        sp.setValue(val)
        return sp

    def _dbl_spin(self, val: float, lo: float, hi: float, step: float) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setSingleStep(step)
        sp.setValue(val)
        return sp

    def _sync_ui_from_cfg(self) -> None:
        self._syncing = True
        c = self.cfg
        self.ed_input.setText(c.input_dir)
        self.ed_output.setText(c.output_dir)
        self.sp_parts.setValue(c.parts_count)
        self.sp_dur.setValue(c.part_duration)
        self.sp_from.setValue(c.from_sec)
        self.sp_to.setValue(c.to_sec)
        self.sp_threads.setValue(c.threads)
        mode_map = {
            "Chọn khoảng giây": self.rb_range,
            "Toàn bộ video": self.rb_full,
            "Chỉ phần đầu": self.rb_head,
            "Chỉ phần giữa": self.rb_mid,
            "Chỉ phần cuối": self.rb_tail,
        }
        mode_map.get(c.range_mode, self.rb_full).setChecked(True)
        self.chk_trim.setChecked(c.trim_edges_enabled)
        self.sp_trim_s.setValue(c.trim_start_sec)
        self.sp_trim_e.setValue(c.trim_end_sec)
        self.chk_auto_part.setChecked(c.auto_split_part)
        self.sp_auto_parts.setValue(c.auto_parts_count)
        self.chk_add_part.setChecked(c.add_part)
        self.chk_add_title.setChecked(c.add_title)
        self.chk_one_folder.setChecked(c.one_folder_per_video)
        self.chk_short_render.setChecked(c.short_render)
        self.cb_format.setCurrentText(c.output_format)
        self.chk_del_src.setChecked(c.delete_source_after)
        self.chk_strip_accents.setChecked(c.remove_accents_in_name)
        self.cb_bg_style.setCurrentText(c.bg_style)
        self.btn_bg_color.setText(c.bg_color)
        self.ed_bg_img.setText(c.bg_image_path)
        self.chk_keep_aspect.setChecked(c.keep_input_aspect)
        self.chk_hflip.setChecked(c.flip_horizontal)
        self.chk_vflip.setChecked(c.flip_vertical)
        self.sp_contrast.setValue(c.contrast)
        self.sp_sat.setValue(c.saturation)
        self.sp_bright.setValue(c.brightness)
        self.cb_effect.setCurrentText(c.effect_preset)
        self.sp_sub_x.setValue(c.sub_x)
        self.sp_sub_y.setValue(c.sub_y)
        self.sp_main_x.setValue(c.main_pos_x)
        self.sp_main_y.setValue(c.main_pos_y)
        self.sp_main_w.setValue(c.main_size_w)
        self.sp_main_h.setValue(c.main_size_h)
        self.sp_part_x.setValue(c.part_x)
        self.sp_part_y.setValue(c.part_y)
        self.chk_logo.setChecked(c.logo_enabled)
        self.lbl_logo_name.setText(Path(c.logo_path).name if c.logo_path else "(chưa chọn)")
        self.sp_logo_size.setValue(c.logo_size)
        self.sp_logo_op.setValue(c.logo_opacity)
        self.cb_quality.setCurrentText(c.quality)
        self.cb_codec.setCurrentText(c.codec)
        self.sp_speed.setValue(c.speed)
        self.sp_vol.setValue(c.volume)
        self.cb_font.setCurrentText(c.font_name)
        self.chk_enable_sub.setChecked(c.enable_subtitle)
        self.sp_sub_size.setValue(c.sub_size)
        self.btn_sub_color.setText(c.sub_color)
        self.chk_sub_bg.setChecked(c.sub_bg_on)
        self.btn_sub_bg_color.setText(c.sub_bg_color)
        self.chk_sub_outline.setChecked(c.sub_outline_on)
        self.sp_part_size.setValue(c.part_size)
        self.btn_part_color.setText(c.part_color)
        self.chk_part_bg.setChecked(c.part_bg_on)
        self.btn_part_bg_color.setText(c.part_bg_color)
        self.chk_part_outline.setChecked(c.part_outline_on)
        self._syncing = False
        self.canvas.set_config(self.cfg)

    def _collect_cfg(self) -> MainToolConfig:
        c = self.cfg
        c.input_dir = self.ed_input.text().strip()
        c.output_dir = self.ed_output.text().strip()
        c.parts_count = self.sp_parts.value()
        c.part_duration = self.sp_dur.value()
        c.from_sec = self.sp_from.value()
        c.to_sec = self.sp_to.value()
        c.threads = self.sp_threads.value()
        for rb in self.mode_group.buttons():
            if rb.isChecked():
                c.range_mode = rb.text()
                break
        c.trim_edges_enabled = self.chk_trim.isChecked()
        c.trim_start_sec = self.sp_trim_s.value()
        c.trim_end_sec = self.sp_trim_e.value()
        c.auto_split_part = self.chk_auto_part.isChecked()
        c.auto_parts_count = self.sp_auto_parts.value()
        c.add_part = self.chk_add_part.isChecked()
        c.add_title = self.chk_add_title.isChecked()
        c.one_folder_per_video = self.chk_one_folder.isChecked()
        c.short_render = self.chk_short_render.isChecked()
        c.output_format = self.cb_format.currentText()
        c.delete_source_after = self.chk_del_src.isChecked()
        c.remove_accents_in_name = self.chk_strip_accents.isChecked()
        c.bg_style = self.cb_bg_style.currentText()
        c.bg_image_path = self.ed_bg_img.text().strip()
        c.keep_input_aspect = self.chk_keep_aspect.isChecked()
        c.flip_horizontal = self.chk_hflip.isChecked()
        c.flip_vertical = self.chk_vflip.isChecked()
        c.contrast = self.sp_contrast.value()
        c.saturation = self.sp_sat.value()
        c.brightness = self.sp_bright.value()
        c.effect_preset = self.cb_effect.currentText()
        c.sub_x = self.sp_sub_x.value()
        c.sub_y = self.sp_sub_y.value()
        c.main_pos_x = self.sp_main_x.value()
        c.main_pos_y = self.sp_main_y.value()
        c.main_size_w = self.sp_main_w.value()
        c.main_size_h = self.sp_main_h.value()
        c.part_x = self.sp_part_x.value()
        c.part_y = self.sp_part_y.value()
        c.logo_enabled = self.chk_logo.isChecked()
        c.logo_size = self.sp_logo_size.value()
        c.logo_opacity = self.sp_logo_op.value()
        c.quality = self.cb_quality.currentText()
        c.codec = self.cb_codec.currentText()
        c.speed = self.sp_speed.value()
        c.volume = self.sp_vol.value()
        c.font_name = self.cb_font.currentText()
        c.enable_subtitle = self.chk_enable_sub.isChecked()
        c.sub_size = self.sp_sub_size.value()
        c.sub_bg_on = self.chk_sub_bg.isChecked()
        c.sub_outline_on = self.chk_sub_outline.isChecked()
        c.part_size = self.sp_part_size.value()
        c.part_bg_on = self.chk_part_bg.isChecked()
        c.part_outline_on = self.chk_part_outline.isChecked()
        return c

    def _on_control_changed(self) -> None:
        if self._syncing:
            return
        self._collect_cfg()
        self.canvas.set_preview_image(None)
        self.canvas.update()

    def _pick_input(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục Input")
        if d:
            self.ed_input.setText(d)
            if not self.ed_output.text().strip():
                self.ed_output.setText(str(Path(d) / "output"))

    def _pick_output(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục Output")
        if d:
            self.ed_output.setText(d)

    def _pick_bg_image(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh nền", "", "Images (*.png *.jpg *.jpeg *.webp)")
        if f:
            self.ed_bg_img.setText(f)
            self.cb_bg_style.setCurrentText("image")

    def _pick_logo(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh logo", "", "Images (*.png *.jpg *.jpeg *.webp)")
        if f:
            self.cfg.logo_path = f
            self.chk_logo.setChecked(True)
            self.lbl_logo_name.setText(Path(f).name)
            self._on_control_changed()

    def _pick_color(self, attr: str, btn: QPushButton) -> None:
        col = QColorDialog.getColor(parent=self, title="Chọn màu")
        if col.isValid():
            setattr(self.cfg, attr, col.name())
            btn.setText(col.name())
            self._on_control_changed()

    def _set_bg_preset(self, hex_color: str) -> None:
        self.cfg.bg_color = hex_color
        self.btn_bg_color.setText(hex_color)
        self._on_control_changed()

    def _add_custom_text(self) -> None:
        txt = self.ed_custom_text.text().strip()
        if not txt:
            return
        self.cfg.custom_texts.append(CustomTextItem(text=txt, size=self.sp_custom_size.value()))
        self.ed_custom_text.clear()
        self.log_signal.emit(f"Đã thêm Custom Text: {txt} (tổng {len(self.cfg.custom_texts)})")

    def _clear_custom_text(self) -> None:
        self.cfg.custom_texts.clear()
        self.log_signal.emit("Đã xóa danh sách Custom Text.")

    def _open_crop(self) -> None:
        dlg = CropDialog(self.cfg, self)
        if dlg.exec():
            l, r, t, b = dlg.values()
            self.cfg.crop_left, self.cfg.crop_right, self.cfg.crop_top, self.cfg.crop_bottom = l, r, t, b
            self.log_signal.emit(f"Đã cập nhật crop: L={l:.0%} R={r:.0%} T={t:.0%} B={b:.0%}")

    def _reset_all(self) -> None:
        in_d, out_d = self.ed_input.text(), self.ed_output.text()
        self.cfg = MainToolConfig(input_dir=in_d, output_dir=out_d)
        self.canvas.set_preview_image(None)
        self._sync_ui_from_cfg()
        self.log_signal.emit("Đã đặt lại toàn bộ cấu hình mặc định.")

    def _save_preset(self) -> None:
        f, _ = QFileDialog.getSaveFileName(self, "Lưu cấu hình", "c2v_preset.json", "JSON (*.json)")
        if f:
            self._collect_cfg().to_json_file(f)
            self.log_signal.emit(f"Đã lưu cấu hình: {f}")

    def _load_preset(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Tải cấu hình", "", "JSON (*.json)")
        if f:
            self.cfg = MainToolConfig.from_json_file(f)
            self._sync_ui_from_cfg()
            self.log_signal.emit(f"Đã tải cấu hình: {f}")

    def _classify_videos(self) -> None:
        in_d = self.ed_input.text().strip()
        if not in_d:
            QMessageBox.warning(self, "Thiếu Input", "Vui lòng chọn thư mục Input trước.")
            return
        n916, n169 = classify_videos_by_aspect(in_d, self.ed_output.text().strip(), self.log_signal.emit)
        QMessageBox.information(self, "Hoàn tất", f"Đã phân loại: {n916} video 9:16, {n169} video 16:9.")

    def _split_folders(self) -> None:
        in_d = self.ed_input.text().strip()
        if not in_d:
            QMessageBox.warning(self, "Thiếu Input", "Vui lòng chọn thư mục Input trước.")
            return
        n, ok = QInputDialog.getInt(self, "Chia folder", "Số folder muốn chia đều:", 3, 1, 100)
        if ok:
            cnt = split_videos_into_folders(in_d, n, self.log_signal.emit)
            QMessageBox.information(self, "Hoàn tất", f"Đã chia {cnt} video vào {n} thư mục.")

    def _render_real_preview(self) -> None:
        cfg = self._collect_cfg()
        videos = list_media_files(cfg.input_dir, VIDEO_EXTENSIONS)
        if not videos:
            QMessageBox.information(self, "Xem trước", "Hãy chọn thư mục Input có video để render frame thật.")
            return
        try:
            info = probe_video(videos[0])
            tmp_png = Path(tempfile.gettempdir()) / "c2v_preview_frame.png"
            cmd = build_main_ffmpeg_command(
                videos[0],
                tmp_png,
                cfg,
                start_sec=min(1.0, info.duration / 2.0),
                clip_duration=1.0,
                part_index=1,
                src_has_audio=info.has_audio,
                single_frame_preview=True,
            )
            run_ffmpeg(cmd)
            self.canvas.set_preview_image(str(tmp_png))
            self.log_signal.emit(f"Đã render xem trước từ {videos[0].name}")
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi preview", str(exc))

    def _start_batch(self) -> None:
        cfg = self._collect_cfg()
        if not cfg.input_dir or not cfg.output_dir:
            QMessageBox.warning(self, "Thiếu thư mục", "Vui lòng chọn đầy đủ thư mục Input và Output.")
            return
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress_signal.emit(0)
        self.status_signal.emit("Đang render...")
        self.worker = TaskWorker(lambda log, prog, cancel: process_main_batch(cfg, log, prog, cancel))
        self.worker.log_signal.connect(self.log_signal)
        self.worker.progress_signal.connect(self.progress_signal)
        self.worker.done_signal.connect(self._on_done)
        self.worker.error_signal.connect(self._on_err)
        self.worker.start()

    def _stop_batch(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.status_signal.emit("Đang dừng...")

    def _on_done(self, res: object) -> None:
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.status_signal.emit("Sẵn sàng")
        if isinstance(res, tuple):
            ok, err = res
            self.log_signal.emit(f"Hoàn tất batch: {ok} thành công, {err} lỗi.")

    def _on_err(self, msg: str) -> None:
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.status_signal.emit("Lỗi")
        self.log_signal.emit(f"[ERROR] {msg}")
        QMessageBox.critical(self, "Lỗi render", msg)

