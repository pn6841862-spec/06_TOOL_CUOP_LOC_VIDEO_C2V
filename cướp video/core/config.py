"""Configuration and history management for BETA TOOL - Auto YouTube to TikTok Reup."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class VideoRecord:
    video_id: str
    channel_id: str
    channel_name: str
    title: str
    url: str
    published_at: str
    duration_sec: int = 0
    is_short: bool = False
    download_status: str = "PENDING"  # PENDING, DOWNLOADING, DOWNLOADED, FAILED, SKIPPED
    download_path: str = ""
    upload_status: str = "WAITING"   # WAITING, UPLOADING, UPLOADED, FAILED, SKIPPED
    error_message: str = ""
    timestamp: str = ""


@dataclass
class ReupConfig:
    # Monitoring method: "rss" (khuyên dùng - miễn phí) hoặc "api" (YouTube Data API v3)
    monitor_method: str = "rss"
    youtube_channel: str = ""           # User input: @handle, URL, or UC...
    resolved_channel_id: str = ""       # UC... canonical ID
    channel_title: str = ""             # Channel display name
    youtube_api_keys: list[str] = field(default_factory=list)
    scan_interval_min: int = 2          # Scan every 2 minutes by default
    duration_filter: str = "all"        # "all", "shorts_only", "long_only"
    
    # Download settings
    download_dir: str = ""
    max_resolution: str = "1080"        # 720, 1080, best
    
    # TikTok upload settings
    auto_upload_tiktok: bool = True     # Tự động đăng sau khi tải
    tiktok_privacy: str = "private"     # "public", "friends", "private"
    caption_template: str = "{title}\n\n#fyp #viral #trending #shorts"
    custom_hashtags: str = "#fyp #viral #trending"
    allow_duet: bool = True
    allow_stitch: bool = True
    allow_comments: bool = True
    headless_browser: bool = False      # False = hiện browser cho dễ quan sát, True = chạy ngầm
    
    def __post_init__(self):
        if not self.download_dir:
            self.download_dir = str(Path(__file__).resolve().parent.parent / "downloads")


class ConfigManager:
    """Handles persistent storage of config and video history."""
    
    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = base_dir or Path(__file__).resolve().parent.parent
        self.data_dir = self.base_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "config.json"
        self.history_path = self.data_dir / "history.json"
        
        self.config = self.load_config()
        self.history: dict[str, VideoRecord] = self.load_history()
        
    def load_config(self) -> ReupConfig:
        if self.config_path.exists():
            try:
                data = json.loads(self.config_path.read_text(encoding="utf-8"))
                valid_fields = {k: v for k, v in data.items() if k in ReupConfig.__dataclass_fields__}
                return ReupConfig(**valid_fields)
            except Exception:
                pass
        cfg = ReupConfig()
        cfg.download_dir = str(self.base_dir / "downloads")
        return cfg

    def save_config(self) -> None:
        self.config_path.write_text(
            json.dumps(asdict(self.config), indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

    def load_history(self) -> dict[str, VideoRecord]:
        if self.history_path.exists():
            try:
                data = json.loads(self.history_path.read_text(encoding="utf-8"))
                res = {}
                for vid, item in data.items():
                    res[vid] = VideoRecord(**item)
                return res
            except Exception:
                pass
        return {}

    def save_history(self) -> None:
        raw = {vid: asdict(rec) for vid, rec in self.history.items()}
        self.history_path.write_text(
            json.dumps(raw, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

    def is_video_processed(self, video_id: str) -> bool:
        """Check if video was already detected and handled."""
        return video_id in self.history

    def record_video(self, rec: VideoRecord) -> None:
        self.history[rec.video_id] = rec
        self.save_history()

    def update_record(self, video_id: str, **kwargs: Any) -> None:
        if video_id in self.history:
            for k, v in kwargs.items():
                if hasattr(self.history[video_id], k):
                    setattr(self.history[video_id], k, v)
            self.save_history()

