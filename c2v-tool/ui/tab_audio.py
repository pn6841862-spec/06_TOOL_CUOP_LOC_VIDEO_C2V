"""Tab 5 (AUDIO) matching audio.png."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.batch_tools import extract_audio_batch, merge_audio_video_batch
from core.ffmpeg_utils import AUDIO_EXTENSIONS, VIDEO_EXTENSIONS, list_media_files
from ui.workers import TaskWorker


class TabAudio(QWidget):
    """Batch audio extractor and audio/video mixer matching C2V Audio."""

    log_signal = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.worker: Optional[TaskWorker] = None
        self.audio_dir = ""
        self.video_dir = ""
        self.out_dir = ""

        lay = QVBoxLayout(self)

        top_btns = QHBoxLayout()
        for label, cb in (
            ("Chọn thư mục audio", self._pick_audio),
            ("Chọn thư mục video", self._pick_video),
            ("Chọn thư mục đầu ra", self._pick_out),
            ("Làm mới", self._reload),
        ):
            b = QPushButton(label)
            b.clicked.connect(cb)
            top_btns.addWidget(b)
        lay.addLayout(top_btns)

        info_row = QHBoxLayout()
        self.lbl_a = QLabel("Audio: (chưa chọn)")
        self.lbl_v = QLabel("Video: (chưa chọn)")
        self.lbl_o = QLabel("Đầu ra: (chưa chọn)")
        info_row.addWidget(self.lbl_a)
        info_row.addWidget(self.lbl_v)
        info_row.addWidget(self.lbl_o)
        lay.addLayout(info_row)

        self.btn_extract = QPushButton("Tách âm thanh từ toàn bộ video trong thư mục")
        self.btn_extract.setProperty("variant", "primary")
        self.btn_extract.clicked.connect(self._extract_all)
        lay.addWidget(self.btn_extract)

        lay.addWidget(QLabel("Danh sách audio:"))
        self.list_audio = QListWidget()
        lay.addWidget(self.list_audio, 1)

        lay.addWidget(QLabel("Danh sách video:"))
        self.list_video = QListWidget()
        lay.addWidget(self.list_video, 1)

        merge_row = QHBoxLayout()
        self.btn_merge = QPushButton("Ghép audio vào video")
        self.btn_merge.setProperty("variant", "primary")
        self.btn_merge.clicked.connect(lambda: self._merge(False))
        merge_row.addWidget(self.btn_merge)
        self.btn_rand = QPushButton("Ghép ngẫu nhiên")
        self.btn_rand.setProperty("variant", "primary")
        self.btn_rand.clicked.connect(lambda: self._merge(True))
        merge_row.addWidget(self.btn_rand)
        self.btn_stop = QPushButton("Dừng")
        self.btn_stop.setProperty("variant", "danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda: self.worker and self.worker.cancel())
        merge_row.addWidget(self.btn_stop)
        lay.addLayout(merge_row)

        opts = QHBoxLayout()
        self.chk_del_a = QCheckBox("Xoá audio sau khi render")
        self.chk_del_v = QCheckBox("Xoá video sau khi render")
        self.chk_mute_orig = QCheckBox("Tắt âm thanh gốc video")
        self.chk_mute_orig.setChecked(True)
        opts.addWidget(self.chk_del_a)
        opts.addWidget(self.chk_del_v)
        opts.addWidget(self.chk_mute_orig)
        opts.addWidget(QLabel("Codec:"))
        self.cb_codec = QComboBox()
        self.cb_codec.addItems(["Tự động", "CPU (libx264)", "NVIDIA (h264_nvenc)"])
        opts.addWidget(self.cb_codec)
        opts.addWidget(QLabel("Số luồng:"))
        self.sp_threads = QSpinBox()
        self.sp_threads.setRange(1, 16)
        self.sp_threads.setValue(2)
        opts.addWidget(self.sp_threads)
        lay.addLayout(opts)

        self.sl_speed, self.lbl_spd = self._slider_row(lay, "Tốc độ audio:", 50, 200, 100, lambda v: f"{v/100:.2f}x")
        self.sl_avol, self.lbl_av = self._slider_row(lay, "Âm lượng audio:", 0, 200, 100, lambda v: f"{v}%")
        self.sl_vvol, self.lbl_vv = self._slider_row(lay, "Âm lượng video gốc:", 0, 200, 100, lambda v: f"{v}%")

        self.prog = QProgressBar()
        lay.addWidget(self.prog)

    def _slider_row(self, parent_lay: QVBoxLayout, title: str, lo: int, hi: int, val: int, fmt) -> tuple[QSlider, QLabel]:
        row = QHBoxLayout()
        row.addWidget(QLabel(title))
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(val)
        lbl = QLabel(fmt(val))
        sl.valueChanged.connect(lambda v: lbl.setText(fmt(v)))
        row.addWidget(sl, 1)
        row.addWidget(lbl)
        parent_lay.addLayout(row)
        return sl, lbl

    def _pick_audio(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục audio")
        if d:
            self.audio_dir = d
            self.lbl_a.setText(f"Audio: {d}")
            self._reload()

    def _pick_video(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục video")
        if d:
            self.video_dir = d
            self.lbl_v.setText(f"Video: {d}")
            if not self.out_dir:
                self.out_dir = str(Path(d) / "audio_output")
                self.lbl_o.setText(f"Đầu ra: {self.out_dir}")
            self._reload()

    def _pick_out(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục đầu ra")
        if d:
            self.out_dir = d
            self.lbl_o.setText(f"Đầu ra: {d}")

    def _reload(self) -> None:
        self.list_audio.clear()
        for p in list_media_files(self.audio_dir, AUDIO_EXTENSIONS):
            self.list_audio.addItem(str(p))
        self.list_video.clear()
        for p in list_media_files(self.video_dir, VIDEO_EXTENSIONS):
            self.list_video.addItem(str(p))

    def _set_busy(self, busy: bool) -> None:
        self.btn_extract.setEnabled(not busy)
        self.btn_merge.setEnabled(not busy)
        self.btn_rand.setEnabled(not busy)
        self.btn_stop.setEnabled(busy)

    def _extract_all(self) -> None:
        if not self.video_dir or not self.out_dir:
            QMessageBox.warning(self, "Thiếu thư mục", "Chọn thư mục video và đầu ra trước.")
            return
        self._set_busy(True)
        self.prog.setValue(0)
        self.worker = TaskWorker(lambda log, prog, cancel: extract_audio_batch(Path(self.video_dir), Path(self.out_dir), log, prog, cancel))
        self.worker.log_signal.connect(self.log_signal)
        self.worker.progress_signal.connect(self.prog.setValue)
        self.worker.done_signal.connect(lambda _: self._set_busy(False))
        self.worker.error_signal.connect(lambda e: (self._set_busy(False), QMessageBox.critical(self, "Lỗi", e)))
        self.worker.start()

    def _merge(self, randomize: bool) -> None:
        auds = [Path(self.list_audio.item(i).text()) for i in range(self.list_audio.count())]
        vids = [Path(self.list_video.item(i).text()) for i in range(self.list_video.count())]
        if not auds or not vids or not self.out_dir:
            QMessageBox.warning(self, "Thiếu dữ liệu", "Chọn đủ thư mục Audio, Video và Đầu ra.")
            return
        self._set_busy(True)
        self.prog.setValue(0)
        self.worker = TaskWorker(
            lambda log, prog, cancel: merge_audio_video_batch(
                auds,
                vids,
                Path(self.out_dir),
                randomize,
                self.chk_mute_orig.isChecked(),
                self.sl_speed.value() / 100.0,
                self.sl_avol.value() / 100.0,
                self.sl_vvol.value() / 100.0,
                self.cb_codec.currentText(),
                self.sp_threads.value(),
                self.chk_del_a.isChecked(),
                self.chk_del_v.isChecked(),
                log,
                prog,
                cancel,
            )
        )
        self.worker.log_signal.connect(self.log_signal)
        self.worker.progress_signal.connect(self.prog.setValue)
        self.worker.done_signal.connect(lambda _: self._set_busy(False))
        self.worker.error_signal.connect(lambda e: (self._set_busy(False), QMessageBox.critical(self, "Lỗi", e)))
        self.worker.start()

