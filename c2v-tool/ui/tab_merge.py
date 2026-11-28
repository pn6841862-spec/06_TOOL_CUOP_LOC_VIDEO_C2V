"""Tab 2 (C2V GHÉP VIDEO) matching ghepvideo.png."""

from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.batch_tools import random_rename_files, run_smart_merge
from core.ffmpeg_utils import VIDEO_EXTENSIONS, list_media_files, probe_video
from ui.workers import TaskWorker

PRESETS = {
    "16:9 (1920×1080)": (1920, 1080),
    "9:16 (1080×1920)": (1080, 1920),
    "9:16 (720×1280)": (720, 1280),
    "1:1 (1080×1080)": (1080, 1080),
}


class TabMerge(QWidget):
    """Smart batch group video merger with hook video support."""

    log_signal = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.worker: Optional[TaskWorker] = None
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)

        src_box = QGroupBox("Thư mục nguồn & Danh sách")
        s_lay = QVBoxLayout(src_box)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Thư mục nguồn:"))
        self.ed_src = QLineEdit()
        r1.addWidget(self.ed_src, 1)
        btn_src = QPushButton("Chọn thư mục nguồn...")
        btn_src.clicked.connect(self._pick_src)
        r1.addWidget(btn_src)
        btn_reload = QPushButton("Tải lại")
        btn_reload.clicked.connect(self._reload)
        r1.addWidget(btn_reload)
        s_lay.addLayout(r1)

        r2 = QHBoxLayout()
        for label, cb in (
            ("↑ Lên", lambda: self._move(-1)),
            ("↓ Xuống", lambda: self._move(1)),
            ("Xóa mục", self._remove_sel),
            ("Xóa hết", lambda: self.list_videos.clear()),
            ("Xáo vị trí", self._shuffle),
            ("Random đổi tên", self._random_rename),
        ):
            b = QPushButton(label)
            b.clicked.connect(cb)
            r2.addWidget(b)
        r2.addStretch(1)
        s_lay.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("Chọn video > (giây):"))
        self.sp_min_sec = QSpinBox()
        self.sp_min_sec.setRange(0, 36000)
        self.sp_min_sec.setValue(10)
        r3.addWidget(self.sp_min_sec)
        btn_filter = QPushButton("Chọn")
        btn_filter.clicked.connect(self._filter_by_sec)
        r3.addWidget(btn_filter)
        r3.addStretch(1)
        s_lay.addLayout(r3)

        self.list_videos = QListWidget()
        s_lay.addWidget(self.list_videos, 1)
        lay.addWidget(src_box, 1)

        cfg_box = QGroupBox("Thiết lập ghép thông minh")
        c_lay = QVBoxLayout(cfg_box)
        c1 = QHBoxLayout()
        c1.addWidget(QLabel("Preset kích thước:"))
        self.cb_preset = QComboBox()
        self.cb_preset.addItems(list(PRESETS.keys()))
        self.cb_preset.currentTextChanged.connect(self._apply_preset)
        c1.addWidget(self.cb_preset)
        c1.addWidget(QLabel("Rộng:"))
        self.sp_w = QSpinBox()
        self.sp_w.setRange(128, 3840)
        self.sp_w.setValue(1920)
        c1.addWidget(self.sp_w)
        c1.addWidget(QLabel("Cao:"))
        self.sp_h = QSpinBox()
        self.sp_h.setRange(128, 3840)
        self.sp_h.setValue(1080)
        c1.addWidget(self.sp_h)
        c1.addWidget(QLabel("Codec:"))
        self.cb_codec = QComboBox()
        self.cb_codec.addItems(["Tự động", "CPU (libx264)", "NVIDIA (h264_nvenc)"])
        c1.addWidget(self.cb_codec)
        c_lay.addLayout(c1)

        c2 = QHBoxLayout()
        c2.addWidget(QLabel("Ghép mỗi (N video):"))
        self.sp_group = QSpinBox()
        self.sp_group.setRange(1, 50)
        self.sp_group.setValue(3)
        c2.addWidget(self.sp_group)
        c2.addWidget(QLabel("Thư mục xuất:"))
        self.ed_out = QLineEdit()
        c2.addWidget(self.ed_out, 1)
        btn_out = QPushButton("Chọn...")
        btn_out.clicked.connect(self._pick_out)
        c2.addWidget(btn_out)
        c_lay.addLayout(c2)

        c3 = QHBoxLayout()
        self.chk_hook = QCheckBox("GHÉP VIDEO HOOK")
        c3.addWidget(self.chk_hook)
        c3.addWidget(QLabel("Thư mục video hook:"))
        self.ed_hook = QLineEdit()
        c3.addWidget(self.ed_hook, 1)
        btn_hook = QPushButton("Chọn folder hook...")
        btn_hook.clicked.connect(self._pick_hook)
        c3.addWidget(btn_hook)
        self.chk_hook_each = QCheckBox("Ghép hook với từng video")
        c3.addWidget(self.chk_hook_each)
        c_lay.addLayout(c3)

        c4 = QHBoxLayout()
        self.btn_run = QPushButton("GHÉP THEO NHÓM")
        self.btn_run.setProperty("variant", "primary")
        self.btn_run.clicked.connect(self._start)
        c4.addWidget(self.btn_run)
        self.btn_stop = QPushButton("DỪNG")
        self.btn_stop.setProperty("variant", "danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda: self.worker and self.worker.cancel())
        c4.addWidget(self.btn_stop)
        self.prog = QProgressBar()
        c4.addWidget(self.prog, 1)
        btn_open = QPushButton("Mở thư mục xuất")
        btn_open.clicked.connect(self._open_out)
        c4.addWidget(btn_open)
        c_lay.addLayout(c4)

        lay.addWidget(cfg_box)

    def _pick_src(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục nguồn")
        if d:
            self.ed_src.setText(d)
            if not self.ed_out.text().strip():
                self.ed_out.setText(str(Path(d) / "merged_output"))
            self._reload()

    def _pick_out(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục xuất")
        if d:
            self.ed_out.setText(d)

    def _pick_hook(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục hook")
        if d:
            self.ed_hook.setText(d)
            self.chk_hook.setChecked(True)

    def _reload(self) -> None:
        self.list_videos.clear()
        for p in list_media_files(self.ed_src.text().strip(), VIDEO_EXTENSIONS):
            item = QListWidgetItem(p.name)
            item.setData(256, str(p))
            self.list_videos.addItem(item)

    def _move(self, delta: int) -> None:
        row = self.list_videos.currentRow()
        if row < 0:
            return
        nxt = row + delta
        if 0 <= nxt < self.list_videos.count():
            item = self.list_videos.takeItem(row)
            self.list_videos.insertItem(nxt, item)
            self.list_videos.setCurrentRow(nxt)

    def _remove_sel(self) -> None:
        for item in self.list_videos.selectedItems():
            self.list_videos.takeItem(self.list_videos.row(item))

    def _shuffle(self) -> None:
        items = [self.list_videos.takeItem(0) for _ in range(self.list_videos.count())]
        random.shuffle(items)
        for it in items:
            self.list_videos.addItem(it)

    def _random_rename(self) -> None:
        paths = [Path(self.list_videos.item(i).data(256)) for i in range(self.list_videos.count())]
        if not paths:
            return
        random_rename_files(paths)
        self._reload()
        self.log_signal.emit("Đã random đổi tên các video nguồn.")

    def _filter_by_sec(self) -> None:
        min_s = float(self.sp_min_sec.value())
        kept: list[Path] = []
        for i in range(self.list_videos.count()):
            p = Path(self.list_videos.item(i).data(256))
            try:
                if probe_video(p).duration > min_s:
                    kept.append(p)
            except Exception:
                pass
        self.list_videos.clear()
        for p in kept:
            it = QListWidgetItem(p.name)
            it.setData(256, str(p))
            self.list_videos.addItem(it)

    def _apply_preset(self, txt: str) -> None:
        w, h = PRESETS.get(txt, (1920, 1080))
        self.sp_w.setValue(w)
        self.sp_h.setValue(h)

    def _open_out(self) -> None:
        d = self.ed_out.text().strip()
        if d and Path(d).is_dir() and os.name == "nt":
            os.startfile(d)  # type: ignore[attr-defined]

    def _start(self) -> None:
        paths = [Path(self.list_videos.item(i).data(256)) for i in range(self.list_videos.count())]
        out_d = self.ed_out.text().strip()
        if not paths or not out_d:
            QMessageBox.warning(self, "Thiếu thông tin", "Cần danh sách video và thư mục xuất.")
            return
        hook_dir = Path(self.ed_hook.text().strip()) if self.chk_hook.isChecked() else None
        self.btn_run.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.prog.setValue(0)
        self.worker = TaskWorker(
            lambda log, prog, cancel: run_smart_merge(
                paths,
                Path(out_d),
                self.sp_group.value(),
                self.sp_w.value(),
                self.sp_h.value(),
                self.cb_codec.currentText(),
                hook_dir,
                self.chk_hook_each.isChecked(),
                log,
                prog,
                cancel,
            )
        )
        self.worker.log_signal.connect(self.log_signal)
        self.worker.progress_signal.connect(self.prog.setValue)
        self.worker.done_signal.connect(lambda _: self._reset_btns())
        self.worker.error_signal.connect(lambda e: (self._reset_btns(), QMessageBox.critical(self, "Lỗi", e)))
        self.worker.start()

    def _reset_btns(self) -> None:
        self.btn_run.setEnabled(True)
        self.btn_stop.setEnabled(False)

