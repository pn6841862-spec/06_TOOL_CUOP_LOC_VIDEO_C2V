"""Tests for C2V KEY."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from core.youtube_client import (
    ChannelRecord,
    VideoStat,
    export_channels_csv,
    extract_top_keywords,
    import_channels_csv,
    parse_channel_identifier,
)
from main import C2VKeyWindow


def test_parse_channel_identifier() -> None:
    assert parse_channel_identifier("https://www.youtube.com/channel/UCuIwmzkeJfDS7l1hCQft3Zg") == (
        "id",
        "UCuIwmzkeJfDS7l1hCQft3Zg",
    )
    assert parse_channel_identifier("https://www.youtube.com/@c2v_tool04") == ("handle", "@c2v_tool04")


def test_keywords_and_csv_roundtrip(tmp_path: Path) -> None:
    vids = [
        VideoStat("1", "Amazing Fishing Trip in Japan", "2026-11-10T00:00:00Z", 5000, 100, 300, ["fishing", "japan"]),
        VideoStat("2", "Night Fishing Adventure", "2026-11-11T00:00:00Z", 2000, 50, 200, ["fishing"]),
    ]
    kws = dict(extract_top_keywords(vids))
    assert kws["fishing"] >= 4

    csv_file = tmp_path / "channels.csv"
    recs = [ChannelRecord(channel_id="UC1234567890123456789012", title="Test Ch", country="JP", subscribers=1200)]
    export_channels_csv(recs, csv_file)
    loaded = import_channels_csv(csv_file)
    assert len(loaded) == 1
    assert loaded[0].title == "Test Ch"
    assert loaded[0].subscribers == 1200


def test_key_window_instantiates() -> None:
    app = QApplication.instance() or QApplication([])
    win = C2VKeyWindow()
    assert win.tabs.count() == 2
    win.close()
    assert app is not None

