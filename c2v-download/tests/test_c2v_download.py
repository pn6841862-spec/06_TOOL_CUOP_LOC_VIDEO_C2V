"""Tests for C2V DOWNLOAD."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from core.downloader import DownloadOptions, build_ytdlp_command
from main import C2VDownloadWindow, CookiesDialog


def test_build_ytdlp_command() -> None:
    opts = DownloadOptions(
        output_dir="C:/tmp/dl",
        quality="720p",
        fmt="MP4",
        folder_by_channel=True,
        download_subs=True,
        sub_format="SRT",
    )
    cmd = build_ytdlp_command("https://www.youtube.com/watch?v=dQw4w9WgXcQ", opts, proxy="http://127.0.0.1:8080")
    joined = " ".join(cmd)
    assert "height<=720" in joined
    assert "--convert-subs srt" in joined
    assert "--proxy http://127.0.0.1:8080" in joined
    assert "--js-runtimes" in joined


def test_cookies_dialog_instantiates() -> None:
    app = QApplication.instance() or QApplication([])
    dlg = CookiesDialog("c:/path/to/cookies.txt", "# cookies")
    assert dlg.ed_path.text() == "c:/path/to/cookies.txt"
    assert dlg.ed_txt.toPlainText() == "# cookies"
    dlg.close()


def test_download_window_instantiates() -> None:
    app = QApplication.instance() or QApplication([])
    win = C2VDownloadWindow()
    assert win.tabs.count() == 3
    win.close()
    assert app is not None


