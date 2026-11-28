"""Tab 6 (CẮT CHUYỂN CẢNH) automatic FFmpeg scene-cut splitter."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.batch_tools import run_scene_cut_batch
from ui.workers import TaskWorker


class TabSceneCut(QWidget):
    """Detect scene changes with FFmpeg scdet and split clips automatically."""

    log_signal = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.worker: Optional[TaskWorker] = None
        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.ed_in = QLineEdit()
        btn_in = QPushButton("Chọn")
        btn_in.clicked.connect(lambda: self._pick(self.ed_in))
        form.addRow("Thư mục video nguồn:", self._row(self.ed_in, btn_in))

        self.ed_out = QLineEdit()
        btn_out = QPushButton("Chọn")
        btn_out.clicked.connect(lambda: self._pick(self.ed_out))
        form.addRow("Thư mục lưu:", self._row(self.ed_out, btn_out))

        self.sp_thr = QDoubleSpinBox()
        self.sp_thr.setRange(0.05, 0.90)
        self.sp_thr.setSingleStep(0.05)
        self.sp_thr.setValue(0.35)
        form.addRow("Ngưỡng chuyển cảnh (0.05 - 0.90):", self.sp_thr)

        self.sp_min = QDoubleSpinBox()
        self.sp_min.setRange(0.5, 60.0)
        self.sp_min.setValue(2.0)
        form.addRow("Thời lượng tối thiểu mỗi cảnh (s):", self.sp_min)

        self.sp_max = QDoubleSpinBox()
        self.sp_max.setRange(0.0, 600.0)
        self.sp_max.setValue(0.0)
        form.addRow("Giới hạn tối đa mỗi cảnh (0 = giữ nguyên):", self.sp_max)

        self.cb_codec = QComboBox()
        self.cb_codec.addItems(["Tự động", "CPU (libx264)", "NVIDIA (h264_nvenc)"])
        form.addRow("Codec:", self.cb_codec)

        self.chk_916 = QCheckBox("Chuyển sang khung dọc 9:16")
        form.addRow(self.chk_916)
        lay.addLayout(form)

        act = QHBoxLayout()
        self.btn_start = QPushButton("Bắt đầu cắt chuyển cảnh")
        self.btn_start.setProperty("variant", "primary")
        self.btn_start.clicked.connect(self._start)
        act.addWidget(self.btn_start, 1)
        self.btn_stop = QPushButton("Dừng")
        self.btn_stop.setProperty("variant", "danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda: self.worker and self.worker.cancel())
        act.addWidget(self.btn_stop)
        lay.addLayout(act)

        self.prog = QProgressBar()
        lay.addWidget(self.prog)
        lay.addStretch(1)

    def _row(self, ed: QLineEdit, btn: QPushButton) -> QWidget:
        w = QWidget()
        r = QHBoxLayout(w)
        r.setContentsMargins(0, 0, 0, 0)
        r.addWidget(ed, 1)
        r.addWidget(btn)
        return w

    def _pick(self, ed: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục")
        if d:
            ed.setText(d)

    def _start(self) -> None:
        in_d, out_d = self.ed_in.text().strip(), self.ed_out.text().strip()
        if not in_d or not out_d:
            QMessageBox.warning(self, "Thiếu thư mục", "Chọn đủ thư mục nguồn và lưu.")
            return
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.prog.setValue(0)
        self.worker = TaskWorker(
            lambda log, prog, cancel: run_scene_cut_batch(
                Path(in_d),
                Path(out_d),
                self.sp_thr.value(),
                self.sp_min.value(),
                self.sp_max.value(),
                self.chk_916.isChecked(),
                self.cb_codec.currentText(),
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
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

