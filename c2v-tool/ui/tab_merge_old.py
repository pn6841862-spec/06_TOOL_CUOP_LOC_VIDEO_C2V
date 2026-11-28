"""Tab 7 (GHÉP VIDEO VER OLD) matching ghepvideoverold.png."""

from __future__ import annotations

import os
import random
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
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

from core.batch_tools import generate_thumbnail, random_rename_files, run_smart_merge
from core.ffmpeg_utils import VIDEO_EXTENSIONS, list_media_files, probe_video
from ui.workers import TaskWorker

OLD_RES = {
    "576x1024 (dọc nhẹ)": (576, 1024),
    "720x1280 (HD dọc)": (720, 1280),
    "1080x1920 (Full HD dọc)": (1080, 1920),
    "1920x1080 (Full HD ngang)": (1920, 1080),
}


class TabMergeOld(QWidget):
    """Checkbox + thumbnail picker video merger matching C2V GHÉP VIDEO VER OLD."""

    log_signal = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.worker: Optional[TaskWorker] = None
        self.thumb_dir = Path(tempfile.gettempdir()) / "c2v_thumb_cache"
        self.durations: dict[str, float] = {}

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Chọn các video để ghép, xem trước, và tính tổng thời lượng."))

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Folder nguồn:"))
        self.ed_in = QLineEdit("input")
        r1.addWidget(self.ed_in, 1)
        b_in = QPushButton("Chọn")
        b_in.clicked.connect(self._pick_in)
        r1.addWidget(b_in)
        r1.addWidget(QLabel("Đầu ra:"))
        self.ed_out = QLineEdit("output")
        r1.addWidget(self.ed_out, 1)
        b_out = QPushButton("Chọn")
        b_out.clicked.connect(self._pick_out)
        r1.addWidget(b_out)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Độ phân giải đầu ra:"))
        self.cb_res = QComboBox()
        self.cb_res.addItems(list(OLD_RES.keys()))
        self.cb_res.currentTextChanged.connect(self._apply_res)
        r2.addWidget(self.cb_res)
        r2.addWidget(QLabel("Rộng:"))
        self.sp_w = QSpinBox()
        self.sp_w.setRange(128, 3840)
        self.sp_w.setValue(576)
        r2.addWidget(self.sp_w)
        r2.addWidget(QLabel("Cao:"))
        self.sp_h = QSpinBox()
        self.sp_h.setRange(128, 3840)
        self.sp_h.setValue(1024)
        r2.addWidget(self.sp_h)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        self.lbl_total = QLabel("Tổng thời lượng: 0 giây")
        r3.addWidget(self.lbl_total)
        for text, cb in (
            ("Làm mới danh sách", self._reload),
            ("Bỏ chọn tất cả", self._uncheck_all),
            ("Xóa cache thumbnail", self._clear_cache),
            ("Ghép video đã chọn", self._merge_selected),
        ):
            b = QPushButton(text)
            b.clicked.connect(cb)
            r3.addWidget(b)
        r3.addWidget(QLabel("Codec:"))
        self.cb_codec = QComboBox()
        self.cb_codec.addItems(["Tự động", "CPU (libx264)", "NVIDIA (h264_nvenc)"])
        r3.addWidget(self.cb_codec)
        self.chk_del = QCheckBox("Xóa video sau khi render")
        r3.addWidget(self.chk_del)
        lay.addLayout(r3)

        r4 = QHBoxLayout()
        r4.addWidget(QLabel("Số video:"))
        self.sp_cnt = QSpinBox()
        self.sp_cnt.setRange(1, 50)
        self.sp_cnt.setValue(3)
        r4.addWidget(self.sp_cnt)
        r4.addWidget(QLabel("Thời lượng mỗi video (giây):"))
        self.sp_dur = QDoubleSpinBox()
        self.sp_dur.setRange(1.0, 3600.0)
        self.sp_dur.setValue(70.0)
        r4.addWidget(self.sp_dur)
        b_rand = QPushButton("Random Ghép")
        b_rand.setProperty("variant", "primary")
        b_rand.clicked.connect(self._random_merge)
        r4.addWidget(b_rand)
        b_ren = QPushButton("Đổi tên ngẫu nhiên")
        b_ren.clicked.connect(self._random_rename)
        r4.addWidget(b_ren)
        b_prev = QPushButton("Xem trước video đang chọn")
        b_prev.clicked.connect(self._preview_selected)
        r4.addWidget(b_prev)
        r4.addStretch(1)
        lay.addLayout(r4)

        self.list_items = QListWidget()
        self.list_items.setViewMode(QListWidget.ViewMode.IconMode)
        self.list_items.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list_items.setIconSize(self.list_items.sizeHint() / 2)
        self.list_items.itemChanged.connect(self._update_total_duration)
        lay.addWidget(self.list_items, 1)

        self.prog = QProgressBar()
        lay.addWidget(self.prog)

    def _pick_in(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn Folder nguồn")
        if d:
            self.ed_in.setText(d)
            if self.ed_out.text().strip() == "output":
                self.ed_out.setText(str(Path(d) / "output_old"))
            self._reload()

    def _pick_out(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Chọn Đầu ra")
        if d:
            self.ed_out.setText(d)

    def _apply_res(self, txt: str) -> None:
        w, h = OLD_RES.get(txt, (576, 1024))
        self.sp_w.setValue(w)
        self.sp_h.setValue(h)

    def _reload(self) -> None:
        self.list_items.clear()
        self.durations.clear()
        for p in list_media_files(self.ed_in.text().strip(), VIDEO_EXTENSIONS):
            dur = 0.0
            try:
                dur = probe_video(p).duration
            except Exception:
                pass
            self.durations[str(p)] = dur
            it = QListWidgetItem(f"{p.name}\n({dur:.1f}s)")
            it.setData(256, str(p))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Unchecked)
            try:
                thumb = generate_thumbnail(p, self.thumb_dir / f"{p.stem}_{p.stat().st_size}.jpg")
                it.setIcon(QIcon(str(thumb)))
            except Exception:
                pass
            self.list_items.addItem(it)
        self._update_total_duration()

    def _uncheck_all(self) -> None:
        for i in range(self.list_items.count()):
            self.list_items.item(i).setCheckState(Qt.CheckState.Unchecked)

    def _clear_cache(self) -> None:
        shutil.rmtree(self.thumb_dir, ignore_errors=True)
        self.log_signal.emit("Đã xóa cache thumbnail.")

    def _update_total_duration(self) -> None:
        total = 0.0
        for i in range(self.list_items.count()):
            it = self.list_items.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                total += self.durations.get(it.data(256), 0.0)
        self.lbl_total.setText(f"Tổng thời lượng: {total:.1f} giây")

    def _checked_paths(self) -> list[Path]:
        res: list[Path] = []
        for i in range(self.list_items.count()):
            it = self.list_items.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                res.append(Path(it.data(256)))
        return res

    def _preview_selected(self) -> None:
        cur = self.list_items.currentItem()
        if cur and os.name == "nt":
            os.startfile(cur.data(256))  # type: ignore[attr-defined]

    def _random_rename(self) -> None:
        all_p = [Path(self.list_items.item(i).data(256)) for i in range(self.list_items.count())]
        if all_p:
            random_rename_files(all_p)
            self._reload()

    def _merge_selected(self) -> None:
        paths = self._checked_paths()
        if not paths:
            QMessageBox.warning(self, "Chưa chọn video", "Tick chọn ít nhất 1 video để ghép.")
            return
        self._run_merge(paths, len(paths))

    def _random_merge(self) -> None:
        all_p = [Path(self.list_items.item(i).data(256)) for i in range(self.list_items.count())]
        if not all_p:
            return
        k = min(len(all_p), self.sp_cnt.value())
        picked = random.sample(all_p, k)
        self._run_merge(picked, k)

    def _run_merge(self, paths: list[Path], group_size: int) -> None:
        out_d = Path(self.ed_out.text().strip())
        self.prog.setValue(0)
        self.worker = TaskWorker(
            lambda log, prog, cancel: run_smart_merge(
                paths,
                out_d,
                group_size,
                self.sp_w.value(),
                self.sp_h.value(),
                self.cb_codec.currentText(),
                None,
                False,
                log,
                prog,
                cancel,
            )
        )
        self.worker.log_signal.connect(self.log_signal)
        self.worker.progress_signal.connect(self.prog.setValue)
        self.worker.done_signal.connect(lambda _: self._after_merge(paths))
        self.worker.error_signal.connect(lambda e: QMessageBox.critical(self, "Lỗi", e))
        self.worker.start()

    def _after_merge(self, paths: list[Path]) -> None:
        if self.chk_del.isChecked():
            for p in paths:
                try:
                    os.remove(p)
                except OSError:
                    pass
            self._reload()

