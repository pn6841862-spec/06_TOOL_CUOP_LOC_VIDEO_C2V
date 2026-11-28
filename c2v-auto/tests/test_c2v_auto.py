"""Tests for C2V AUTO."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from core.monitor import AutoConfig, MonitoredChannel, matches_duration_filter, parse_iso_duration
from main import C2VAutoWindow


def test_duration_and_filters() -> None:
    assert parse_iso_duration("PT1H2M30S") == 3750
    assert parse_iso_duration("PT45S") == 45
    assert matches_duration_filter(45, True, "Chỉ short (<= 60s)")
    assert not matches_duration_filter(120, False, "Chỉ short (<= 60s)")
    assert matches_duration_filter(200, False, "Chỉ video dài (> 3 phút)")


def test_config_roundtrip(tmp_path: Path) -> None:
    p = tmp_path / "cfg.json"
    cfg = AutoConfig(channels=[MonitoredChannel(channel_id="UC1234567890123456789012", display_name="Demo")])
    cfg.save(p)
    loaded = AutoConfig.load(p)
    assert len(loaded.channels) == 1
    assert loaded.channels[0].display_name == "Demo"


def test_auto_window_instantiates() -> None:
    app = QApplication.instance() or QApplication([])
    win = C2VAutoWindow()
    assert win.tbl.columnCount() == 4
    win.close()
    assert app is not None

