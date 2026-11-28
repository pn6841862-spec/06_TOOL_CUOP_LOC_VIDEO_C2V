"""Tests for C2V SHORTS."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from core.shorts_engine import ShortsConfig, build_ass_subtitles, parse_duration_range, select_highlight_segments
from main import C2VShortsWindow


def test_ass_generation_and_highlights() -> None:
    assert parse_duration_range("30s~50s") == (30.0, 50.0)
    cfg = ShortsConfig(title_text="Test Title", show_title=True, show_subs=True)
    transcript = [
        {"start": 0.5, "end": 4.0, "text": "Hello world", "words": [{"word": "Hello", "start": 0.5, "end": 1.5}, {"word": "world", "start": 1.6, "end": 2.5}]}
    ]
    segs = select_highlight_segments(80.0, transcript, cfg, "Fallback", lambda _: None)
    assert len(segs) >= 1
    ass = build_ass_subtitles(transcript, 0.0, 35.0, cfg, "Demo Title", 720, 1280)
    assert "[Events]" in ass
    assert "Demo Title" in ass
    assert "\\kf" in ass


def test_shorts_window_instantiates() -> None:
    app = QApplication.instance() or QApplication([])
    win = C2VShortsWindow()
    assert win.tabs.count() == 3
    win.close()
    assert app is not None

