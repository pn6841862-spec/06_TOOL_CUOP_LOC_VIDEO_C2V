"""Tests for C2V AUTO DOWN."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from core.pipeline import AutoDownConfig, ChannelEntry, parse_iso_duration
from main import C2VAutoDownWindow


def test_parse_and_config(tmp_path: Path) -> None:
    assert parse_iso_duration("PT5M12S") == 312
    p = tmp_path / "cfg.json"
    cfg = AutoDownConfig(channels=[ChannelEntry("UC1234567890123456789012", "Cops", "http://127.0.0.1:8080")])
    cfg.save(p)
    loaded = AutoDownConfig.load(p)
    assert loaded.channels[0].proxy == "http://127.0.0.1:8080"


def test_auto_down_window() -> None:
    app = QApplication.instance() or QApplication([])
    win = C2VAutoDownWindow()
    assert win.tbl.columnCount() == 5
    win.close()
    assert app is not None

