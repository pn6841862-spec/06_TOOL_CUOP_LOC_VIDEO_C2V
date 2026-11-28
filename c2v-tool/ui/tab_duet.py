"""Tab 4 (DUET) matching duet.png."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.batch_tools import run_duet_batch
from core.ffmpeg_utils import VIDEO_EXTENSIONS, list_media_files
from ui.workers import TaskWorker


class TabDuet(QWidget):
    """Side-by-side or stacked two-folder video duet composer."""

    log_signal = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.worker: Optional[TaskWorker] = None
        self.main_dir = ""
        self.sub_dir = ""
        self.out_dir = ""

        lay = QVBoxLayout(self)

        cols = QHBoxLayout()
        # Left: Video Chính
        l_col = QVBoxLayout()
        l_head = QHBoxLayout()
        l_head.addWidget(QLabel("Video Chính"))
        btn_m = QPushButton("Chọn thư mục Video Chính")
        btn_m.clicked.connect(self._pick_main)
        l_head.addWidget(btn_m)
        l_col.addLayout(l_head)
        self.ed_main = QLineEdit()
        l_col.addWidget(self.ed_main)
        self.list_main = QListWidget()
        l_col.addWidget(self.list_main, 1)
        cols.addLayout(l_col)

        # Right: Video Phụ
        r_col = QVBoxLayout()
        r_head = QHBoxLayout()
        r_head.addWidget(QLabel("Video Phụ"))
        btn_s = QPushButton("Chọn thư mục Video Phụ")
        btn_s.clicked.connect(self._pick_sub)
        r_head.addWidget(btn_s)
        r_col.addLayout(r_head)
        self.ed_sub = QLineEdit()
        r_col.addWidget(self.ed_sub)
        self.list_sub = QListWidget()
        r_col.addWidget(self.list_sub, 1)
        cols.addLayout(r_col)

        lay.addLayout(cols, 1)

        ctrl = QHBoxLayout()
        self.chk_auto = QCheckBox("Tự động ghép")
        self.chk_auto.setChecked(True)
        ctrl.addWidget(self.chk_auto)
        ctrl.addWidget(QLabel("Tăng tốc:"))
        self.sp_speed = QDoubleSpinBox()
        self.sp_speed.setRange(0.5, 3.0)
        self.sp_speed.setValue(1.0)
        ctrl.addWidget(self.sp_speed)
        ctrl.addWidget(QLabel("Codec:"))
        self.cb_codec = QComboBox()
        self.cb_codec.addItems(["Tự động", "CPU (libx264)", "NVIDIA (h264_nvenc)"])
        ctrl.addWidget(self.cb_codec)
        ctrl.addWidget(QLabel("Luồng render:"))
        self.sp_threads = QSpinBox()
        self.sp_threads.setRange(1, 16)
        self.sp_threads.setValue(4)
        ctrl.addWidget(self.sp_threads)
        self.chk_del = QCheckBox("Xoá video chính sau khi ghép")
        ctrl.addWidget(self.chk_del)
        ctrl.addWidget(QLabel("Kiểu ghép:"))
        self.cb_layout = QComboBox()
        self.cb_layout.addItems(["Ngang", "Trên - Dưới"])
        ctrl.addWidget(self.cb_layout)
        btn_ref = QPushButton("Làm mới")
        btn_ref.clicked.connect(self._reload)
        ctrl.addWidget(btn_ref)
        btn_out = QPushButton("Chọn thư mục Output")
        btn_out.clicked.connect(self._pick_out)
        ctrl.addWidget(btn_out)
        lay.addLayout(ctrl)

        vols = QHBoxLayout()
        vols.addWidget(QLabel("Âm lượng Video Chính:"))
        self.sl_v1 = QSlider(Qt.Orientation.Horizontal)
        self.sl_v1.setRange(0, 200)
        self.sl_v1.setValue(100)
        vols.addWidget(self.sl_v1, 1)
        vols.addWidget(QLabel("Âm lượng Video Phụ:"))
        self.sl_v2 = QSlider(Qt.Orientation.Horizontal)
        self.sl_v2.setRange(0, 200)
        self.sl_v2.setValue(100)
        vols.addWidget(self.sl_v2, 1)
        lay.addLayout(vols)

        act = QHBoxLayout()
        self.btn_render = QPushButton("Render")
        self.btn_render.setProperty("variant", "primary")
        self.btn_render.clicked.connect(self._start)
        act.addWidget(self.btn_render, 1)
        self.btn_stop = QPushButton("Dừng")
        self.btn_stop.setProperty("variant", "danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda: self.worker and self.worker.cancel())
        act.addWidget(self.btn_stop)
        lay.addLayout(act)

        self.prog = QProgressBar()
        lay.addWidget(self.prog)

    def _pick_main(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục Video Chính")
        if d:
            self.ed_main.setText(d)
            if not self.out_dir:
                self.out_dir = str(Path(d) / "duet_output")
            self._reload()

    def _pick_sub(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục Video Phụ")
        if d:
            self.ed_sub.setText(d)
            self._reload()

    def _pick_out(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục Output")
        if d:
            self.out_dir = d

    def _reload(self) -> None:
        self.list_main.clear()
        for p in list_media_files(self.ed_main.text().strip(), VIDEO_EXTENSIONS):
            self.list_main.addItem(str(p))
        self.list_sub.clear()
        for p in list_media_files(self.ed_sub.text().strip(), VIDEO_EXTENSIONS):
            self.list_sub.addItem(str(p))

    def _start(self) -> None:
        mains = [Path(self.list_main.item(i).text()) for i in range(self.list_main.count())]
        subs = [Path(self.list_sub.item(i).text()) for i in range(self.list_sub.count())]
        if not mains or not subs or not self.out_dir:
            QMessageBox.warning(self, "Thiếu dữ liệu", "Chọn đủ Video Chính, Video Phụ và Output.")
            return
        self.btn_render.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.prog.setValue(0)
        self.worker = TaskWorker(
            lambda log, prog, cancel: run_duet_batch(
                mains,
                subs,
                Path(self.out_dir),
                self.cb_layout.currentText(),
                self.sp_speed.value(),
                self.sl_v1.value() / 100.0,
                self.sl_v2.value() / 100.0,
                self.cb_codec.currentText(),
                self.sp_threads.value(),
                self.chk_del.isChecked(),
                log,
                prog,
                cancel,
            )
        )
        self.worker.log_signal.connect(self.log_signal)
        self.worker.progress_signal.connect(self.prog.setValue)
        self.worker.done_signal.connect(lambda _: self._reset())
        self.worker.error_signal.connect(lambda e: (self._reset(), QMessageBox.critical(self, "Lỗi", e)))
        self.worker.start()

    def _reset(self) -> None:
        self.btn_render.setEnabled(True)
        self.btn_stop.setEnabled(False)

