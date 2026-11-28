"""Tab 3 (FAST CUT) matching fastcut.png."""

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
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.batch_tools import run_fast_cut
from ui.workers import TaskWorker


class TabFastCut(QWidget):
    """Fast batch video clipper matching C2V_CUT UI."""

    log_signal = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.worker: Optional[TaskWorker] = None
        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.ed_in = QLineEdit()
        btn_in = QPushButton("Chọn")
        btn_in.setProperty("variant", "primary")
        btn_in.clicked.connect(lambda: self._pick(self.ed_in))
        form.addRow("Thư mục video gốc:", self._row(self.ed_in, btn_in))

        self.ed_out = QLineEdit()
        btn_out = QPushButton("Chọn")
        btn_out.setProperty("variant", "primary")
        btn_out.clicked.connect(lambda: self._pick(self.ed_out))
        form.addRow("Thư mục lưu video:", self._row(self.ed_out, btn_out))

        self.cb_mode = QComboBox()
        self.cb_mode.addItems(["Mặc định", "Giữ 1 bỏ 1 xen kẽ", "Ngẫu nhiên"])
        form.addRow("Chọn chế độ cắt:", self.cb_mode)

        self.sp_dur = QDoubleSpinBox()
        self.sp_dur.setRange(1.0, 600.0)
        self.sp_dur.setValue(30.0)
        form.addRow("Thời lượng mỗi đoạn (giây):", self.sp_dur)

        self.sp_count = QSpinBox()
        self.sp_count.setRange(1, 100)
        self.sp_count.setValue(3)
        form.addRow("Số đoạn lấy từ mỗi video:", self.sp_count)

        self.sp_threads = QSpinBox()
        self.sp_threads.setRange(1, 16)
        self.sp_threads.setValue(2)
        form.addRow("Số luồng render đồng thời:", self.sp_threads)

        self.cb_codec = QComboBox()
        self.cb_codec.addItems(["Tự động", "CPU (libx264)", "NVIDIA (h264_nvenc)"])
        form.addRow("Chọn codec:", self.cb_codec)

        self.chk_folder = QCheckBox("Mỗi folder chứa 1 video")
        self.chk_folder.setChecked(True)
        self.chk_skip_scale = QCheckBox("Bỏ qua scale nếu video đã đúng 9:16")
        form.addRow(self.chk_folder)
        form.addRow(self.chk_skip_scale)

        self.sp_speed = QDoubleSpinBox()
        self.sp_speed.setRange(0.5, 3.0)
        self.sp_speed.setSingleStep(0.02)
        self.sp_speed.setValue(1.06)
        form.addRow("Tốc độ phát (ví dụ: 1.0, 2.0):", self.sp_speed)

        self.chk_del = QCheckBox("Xóa video đầu vào sau khi render xong")
        form.addRow(self.chk_del)

        lay.addLayout(form)

        act = QHBoxLayout()
        self.btn_start = QPushButton("Bắt đầu")
        self.btn_start.setProperty("variant", "primary")
        self.btn_start.clicked.connect(self._start)
        act.addWidget(self.btn_start, 1)
        self.btn_stop = QPushButton("Dừng")
        self.btn_stop.setProperty("variant", "danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda: self.worker and self.worker.cancel())
        act.addWidget(self.btn_stop)
        lay.addLayout(act)

        lay.addWidget(QLabel("Tiến trình:"))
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

    def _pick(self, target: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục")
        if d:
            target.setText(d)

    def _start(self) -> None:
        in_d, out_d = self.ed_in.text().strip(), self.ed_out.text().strip()
        if not in_d or not out_d:
            QMessageBox.warning(self, "Thiếu thư mục", "Chọn đủ thư mục nguồn và lưu video.")
            return
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.prog.setValue(0)
        self.worker = TaskWorker(
            lambda log, prog, cancel: run_fast_cut(
                Path(in_d),
                Path(out_d),
                self.cb_mode.currentText(),
                self.sp_dur.value(),
                self.sp_count.value(),
                self.sp_threads.value(),
                self.cb_codec.currentText(),
                self.chk_folder.isChecked(),
                self.chk_skip_scale.isChecked(),
                self.sp_speed.value(),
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
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

