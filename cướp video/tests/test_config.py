"""Tests for ConfigManager and history tracking."""

import tempfile
from pathlib import Path

from core.config import ConfigManager, ReupConfig, VideoRecord


def test_config_save_and_load():
    with tempfile.TemporaryDirectory() as tmpdir:
        base_path = Path(tmpdir)
        mgr = ConfigManager(base_dir=base_path)

        # Set custom config
        mgr.config.youtube_channel = "@MrBeast"
        mgr.config.monitor_method = "rss"
        mgr.config.scan_interval_min = 5
        mgr.config.duration_filter = "shorts_only"
        mgr.config.tiktok_privacy = "public"
        mgr.save_config()

        # Reload from disk
        mgr2 = ConfigManager(base_dir=base_path)
        assert mgr2.config.youtube_channel == "@MrBeast"
        assert mgr2.config.monitor_method == "rss"
        assert mgr2.config.scan_interval_min == 5
        assert mgr2.config.duration_filter == "shorts_only"
        assert mgr2.config.tiktok_privacy == "public"


def test_history_deduplication():
    with tempfile.TemporaryDirectory() as tmpdir:
        base_path = Path(tmpdir)
        mgr = ConfigManager(base_dir=base_path)

        rec = VideoRecord(
            video_id="vid_12345",
            channel_id="UC123",
            channel_name="Test Ch",
            title="Cool Video",
            url="https://youtube.com/watch?v=vid_12345",
            published_at="2026-11-13T00:00:00Z",
            download_status="DOWNLOADED",
        )
        assert not mgr.is_video_processed("vid_12345")

        mgr.record_video(rec)
        assert mgr.is_video_processed("vid_12345")

        # Update record
        mgr.update_record("vid_12345", upload_status="UPLOADED")
        mgr_reloaded = ConfigManager(base_dir=base_path)
        assert mgr_reloaded.history["vid_12345"].upload_status == "UPLOADED"

