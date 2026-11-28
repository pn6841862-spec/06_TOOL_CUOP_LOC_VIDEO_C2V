"""Tests for C2V TOOL core logic and headless Qt window."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from core.ffmpeg_utils import build_atempo_chain, resolution_for_format, sanitize_filename, strip_vietnamese_accents
from core.main_processor import MainToolConfig, build_main_ffmpeg_command, compute_segments
from main import C2VToolWindow


def test_strip_accents_and_sanitize() -> None:
    assert strip_vietnamese_accents("Đây là video thử nghiệm") == "Day la video thu nghiem"
    assert sanitize_filename('Clip: "Test"/1', remove_accents=True) == "Clip_ _Test__1"


def test_compute_segments_modes() -> None:
    cfg = MainToolConfig(range_mode="Toàn bộ video", parts_count=3, part_duration=10.0)
    assert compute_segments(35.0, cfg) == [(0.0, 10.0), (10.0, 10.0), (20.0, 10.0)]

    cfg_auto = MainToolConfig(range_mode="Toàn bộ video", auto_split_part=True, auto_parts_count=4)
    segs = compute_segments(40.0, cfg_auto)
    assert len(segs) == 4 and all(abs(d - 10.0) < 1e-6 for _, d in segs)

    cfg_mid = MainToolConfig(range_mode="Chỉ phần giữa", part_duration=10.0)
    assert compute_segments(50.0, cfg_mid) == [(20.0, 10.0)]


def test_atempo_and_ffmpeg_cmd() -> None:
    assert build_atempo_chain(1.0) == ""
    assert "atempo=2.0" in build_atempo_chain(2.5)
    assert resolution_for_format("9:16", "720p HD") == (720, 1280)

    cfg = MainToolConfig(output_format="9:16", quality="720p HD", add_title=True, add_part=True)
    cmd = build_main_ffmpeg_command(
        Path("demo_video.mp4"),
        Path("out_part1.mp4"),
        cfg,
        start_sec=0.0,
        clip_duration=10.0,
        part_index=1,
        src_has_audio=True,
    )
    joined = " ".join(cmd)
    assert "-filter_complex" in joined
    assert "PART 1" in joined
    assert "demo video" in joined


def test_window_instantiates_all_7_tabs() -> None:
    app = QApplication.instance() or QApplication([])
    win = C2VToolWindow()
    assert win.tabs.count() == 7
    win.close()
    assert app is not None

