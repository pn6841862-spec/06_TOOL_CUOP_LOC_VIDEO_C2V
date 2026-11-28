"""C2V TOOL — Desktop Batch Video Suite (PySide6 + FFmpeg)."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.tab_audio import TabAudio
from ui.tab_duet import TabDuet
from ui.tab_fastcut import TabFastCut
from ui.tab_main import TabMain
from ui.tab_merge import TabMerge
from ui.tab_merge_old import TabMergeOld
from ui.tab_scene_cut import TabSceneCut
from ui.theme import STYLE_SHEET


class C2VToolWindow(QMainWindow):
    """Main window hosting all 7 C2V TOOL modules + Progress & Logs dock."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BETA TOOL — Bộ công cụ xử lý video hàng loạt (ver4.5)")
        self.resize(1380, 820)

        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(6, 6, 6, 6)

        # Header bar
        head = QHBoxLayout()
        title = QLabel("BETA TOOL")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #1d4ed8;")
        head.addWidget(title)
        btn_info = QPushButton("Thông tin")
        btn_info.clicked.connect(
            lambda: QMessageBox.information(
                self,
                "Thông tin",
                "BETA TOOL (Standalone)\n7 tab: Chức năng chính, Ghép Video, Fast Cut, Duet, Audio, Cắt chuyển cảnh, Ghép Video Ver Old.",
            )
        )
        head.addWidget(btn_info)
        head.addStretch(1)
        outer.addLayout(head)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.tabs = QTabWidget()
        self.tab_main = TabMain()
        self.tab_merge = TabMerge()
        self.tab_fastcut = TabFastCut()
        self.tab_duet = TabDuet()
        self.tab_audio = TabAudio()
        self.tab_scene = TabSceneCut()
        self.tab_merge_old = TabMergeOld()

        self.tabs.addTab(self.tab_main, "Chức năng chính")
        self.tabs.addTab(self.tab_merge, "GHÉP VIDEO")
        self.tabs.addTab(self.tab_fastcut, "FAST CUT")
        self.tabs.addTab(self.tab_duet, "DUET")
        self.tabs.addTab(self.tab_audio, "AUDIO")
        self.tabs.addTab(self.tab_scene, "CẮT CHUYỂN CẢNH")
        self.tabs.addTab(self.tab_merge_old, "GHÉP VIDEO VER OLD")
        splitter.addWidget(self.tabs)

        # Right sidebar: Progress & Logs + Important notes
        side = QFrame()
        side.setMinimumWidth(260)
        side.setMaximumWidth(340)
        s_lay = QVBoxLayout(side)
        s_lay.addWidget(QLabel("Progress & Logs"))
        self.global_prog = QProgressBar()
        s_lay.addWidget(self.global_prog)

        log_head = QHBoxLayout()
        log_head.addWidget(QLabel("Logs:"))
        btn_clear = QPushButton("Clear")
        btn_clear.setProperty("variant", "primary")
        log_head.addWidget(btn_clear)
        s_lay.addLayout(log_head)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        btn_clear.clicked.connect(self.log_view.clear)
        s_lay.addWidget(self.log_view, 1)

        notes = QLabel(
            "GHI CHÚ QUAN TRỌNG:\n"
            "• Cắt xén = Crop video\n"
            "• Phân loại định dạng = tách 9:16 / 16:9\n"
            "• Tự chia folder = chia đều video vào N folder\n"
            "• Giữ tỉ lệ input: bỏ tick → free size\n"
            "• Hạn chế blur nền nếu cần render nhanh\n"
            "• Lưu/Tải cấu hình để giữ thông số\n"
            "• Codec: để Tự động"
        )
        notes.setStyleSheet("border: 1px solid #ef4444; border-radius: 4px; padding: 8px; background: #161e29;")
        notes.setWordWrap(True)
        s_lay.addWidget(notes)

        splitter.addWidget(side)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        outer.addWidget(splitter, 1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Sẵn sàng | ver4.5")

        for t in (
            self.tab_main,
            self.tab_merge,
            self.tab_fastcut,
            self.tab_duet,
            self.tab_audio,
            self.tab_scene,
            self.tab_merge_old,
        ):
            t.log_signal.connect(self.append_log)
        self.tab_main.progress_signal.connect(self.global_prog.setValue)
        self.tab_main.status_signal.connect(lambda s: self.status_bar.showMessage(f"{s} | ver4.5"))

        self.append_log("C2V TOOL đã khởi động sẵn sàng.")

    def append_log(self, msg: str) -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{ts}] {msg}")


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE_SHEET)
    win = C2VToolWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

