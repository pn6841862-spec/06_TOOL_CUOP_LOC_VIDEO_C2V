"""Video downloader using yt-dlp with metadata extraction and progress tracking."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable, Optional

import yt_dlp


class VideoDownloader:
    """Downloads YouTube video using yt-dlp and returns file details."""

    def __init__(self, download_dir: Path):
        self.download_dir = download_dir
        self.download_dir.mkdir(parents=True, exist_ok=True)

    def download_video(
        self,
        video_url: str,
        video_id: str,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> dict[str, any]:
        """
        Downloads the video and returns a dict:
        {
            "file_path": str,
            "title": str,
            "duration": int,
            "is_short": bool,
            "description": str,
            "tags": list[str],
            "file_size": int,
        }
        """
        out_template = str(self.download_dir / f"{video_id}.%(ext)s")

        def _hook(d: dict):
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                percent = (downloaded / total * 100) if total > 0 else 0
                speed_str = d.get("_speed_str", "").strip()
                if progress_callback:
                    progress_callback(percent, f"Đang tải {percent:.1f}% ({speed_str})")
            elif d.get("status") == "finished":
                if progress_callback:
                    progress_callback(100.0, "Đang xử lý & hoàn tất file...")

        ydl_opts = {
            "outtmpl": out_template,
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "merge_output_format": "mp4",
            "progress_hooks": [_hook],
            "quiet": True,
            "no_warnings": True,
            "nocheckcertificate": True,
            "noplaylist": True,
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=True)
            if not info:
                raise RuntimeError("Không thể trích xuất thông tin video từ YouTube")

            # Determine resulting file path
            file_path = ydl.prepare_filename(info)
            # Ensure .mp4 extension if merged
            if not os.path.exists(file_path):
                mp4_path = os.path.splitext(file_path)[0] + ".mp4"
                if os.path.exists(mp4_path):
                    file_path = mp4_path

            duration = int(info.get("duration") or 0)
            title = info.get("title", "")
            description = info.get("description", "")
            tags = info.get("tags", []) or []

            # Check if short: <= 60s or #shorts in title/desc
            is_short = (0 < duration <= 60) or bool(
                re.search(r"#shorts?\b", f"{title} {description}", re.IGNORECASE)
            )

            file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0

            return {
                "file_path": str(file_path),
                "title": title,
                "duration": duration,
                "is_short": is_short,
                "description": description,
                "tags": tags,
                "file_size": file_size,
            }

