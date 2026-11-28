"""Background worker coordinating YouTube detection, downloading, and TikTok reup."""

from __future__ import annotations

import datetime
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QThread, Signal

from core.config import ConfigManager, ReupConfig, VideoRecord
from core.tiktok_uploader import TikTokUploader
from core.video_downloader import VideoDownloader
from core.youtube_monitor import YouTubeMonitor, YouTubeVideo


class ReupWorker(QThread):
    """Monitors YouTube channel periodically and processes new videos."""

    log_signal = Signal(str, str)            # (text, level: info/success/warn/error)
    video_detected = Signal(object)         # (VideoRecord)
    video_updated = Signal(object)          # (VideoRecord)
    status_changed = Signal(str)            # status text
    countdown_signal = Signal(int)          # seconds remaining to next scan

    def __init__(self, config_manager: ConfigManager):
        super().__init__()
        self.cfg_mgr = config_manager
        self.is_running = False
        self._stop_requested = False
        self._manual_scan_requested = False

    def request_stop(self) -> None:
        self._stop_requested = True
        self.is_running = False

    def trigger_scan_now(self) -> None:
        self._manual_scan_requested = True

    def run(self) -> None:
        self.is_running = True
        self._stop_requested = False
        self.status_changed.emit("Đang chạy")
        self.log_signal.emit("🚀 Hệ thống bắt đầu theo dõi kênh YouTube...", "info")

        while not self._stop_requested:
            cfg = self.cfg_mgr.config
            ch_id = cfg.resolved_channel_id or cfg.youtube_channel

            if not ch_id:
                self.log_signal.emit("⚠️ Chưa cấu hình Channel ID hoặc kênh YouTube cần theo dõi.", "warn")
                self.status_changed.emit("Chờ cấu hình kênh")
                # Sleep and wait
                for _ in range(10):
                    if self._stop_requested:
                        break
                    time.sleep(1)
                continue

            # Perform scan
            self._do_scan_cycle(cfg)

            # Wait for next interval or manual trigger
            interval_sec = max(cfg.scan_interval_min * 60, 30)
            for sec_left in range(interval_sec, 0, -1):
                if self._stop_requested:
                    break
                if self._manual_scan_requested:
                    self._manual_scan_requested = False
                    break
                self.countdown_signal.emit(sec_left)
                time.sleep(1)

        self.status_changed.emit("Đã dừng")
        self.log_signal.emit("⏹ Hệ thống tự động đã dừng.", "info")

    def _do_scan_cycle(self, cfg: ReupConfig) -> None:
        ch_id = cfg.resolved_channel_id or cfg.youtube_channel
        method = cfg.monitor_method.lower()
        method_name = "YouTube RSS Feed (Miễn phí)" if method == "rss" else "YouTube Data API v3"
        api_key = cfg.youtube_api_keys[0] if cfg.youtube_api_keys else ""

        self.status_changed.emit("Đang quét kênh...")
        self.log_signal.emit(f"🔍 Đang kiểm tra video mới qua {method_name} (Kênh: {cfg.channel_title or ch_id})...", "info")

        monitor = YouTubeMonitor(channel_id=ch_id, channel_name=cfg.channel_title, api_key=api_key)

        try:
            videos = monitor.fetch_latest_videos(method=method, limit=10)
        except Exception as e:
            self.log_signal.emit(f"❌ Lỗi khi quét kênh ({method_name}): {e}", "error")
            self.status_changed.emit("Lỗi quét kênh")
            return

        if not videos:
            self.log_signal.emit("ℹ️ Không tìm thấy video nào trên kênh.", "info")
            return

        # Check for new unseen videos
        new_videos = [v for v in videos if not self.cfg_mgr.is_video_processed(v.video_id)]
        
        if not new_videos:
            self.log_signal.emit(f"✅ Đã quét xong: Chưa có video mới. (Video mới nhất: '{videos[0].title[:40]}...')", "info")
            self.status_changed.emit("Đang đợi video mới")
            return

        self.log_signal.emit(f"🎉 PHÁT HIỆN {len(new_videos)} VIDEO MỚI VỪA ĐĂNG!", "success")

        # Process new videos (from oldest to newest)
        for v in reversed(new_videos):
            if self._stop_requested:
                break
            self._process_single_video(v, cfg)

    def _process_single_video(self, v: YouTubeVideo, cfg: ReupConfig) -> None:
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        rec = VideoRecord(
            video_id=v.video_id,
            channel_id=v.channel_id,
            channel_name=v.channel_name,
            title=v.title,
            url=v.url,
            published_at=v.published_at,
            duration_sec=v.duration_sec,
            is_short=v.is_short,
            download_status="DOWNLOADING",
            upload_status="WAITING" if cfg.auto_upload_tiktok else "SKIPPED",
            timestamp=now_str,
        )
        self.cfg_mgr.record_video(rec)
        self.video_detected.emit(rec)

        self.log_signal.emit(f"📥 Bắt đầu tải video mới: '{v.title}'", "info")
        self.status_changed.emit(f"Đang tải: {v.video_id}")

        # 1. Download Video
        downloader = VideoDownloader(Path(cfg.download_dir))
        try:
            dl_res = downloader.download_video(
                video_url=v.url,
                video_id=v.video_id,
                progress_callback=lambda p, msg: self.log_signal.emit(f"  [{v.video_id}] {msg}", "info") if p % 25 == 0 else None,
            )
            file_path = dl_res["file_path"]
            duration = dl_res["duration"]
            is_short = dl_res["is_short"]

            rec.download_status = "DOWNLOADED"
            rec.download_path = file_path
            rec.duration_sec = duration
            rec.is_short = is_short
            self.cfg_mgr.update_record(
                v.video_id,
                download_status="DOWNLOADED",
                download_path=file_path,
                duration_sec=duration,
                is_short=is_short,
            )
            self.video_updated.emit(rec)
            self.log_signal.emit(f"✅ Tải thành công ({duration}s): {Path(file_path).name}", "success")

        except Exception as dl_err:
            rec.download_status = "FAILED"
            rec.error_message = f"Download error: {dl_err}"
            self.cfg_mgr.update_record(v.video_id, download_status="FAILED", error_message=str(dl_err))
            self.video_updated.emit(rec)
            self.log_signal.emit(f"❌ Lỗi tải video {v.video_id}: {dl_err}", "error")
            return

        # 2. Check Duration Filter
        if cfg.duration_filter == "shorts_only" and not rec.is_short:
            self.log_signal.emit(f"⏩ Bỏ qua video dài {duration}s vì đang bật chế độ 'Chỉ Shorts'", "info")
            rec.upload_status = "SKIPPED"
            self.cfg_mgr.update_record(v.video_id, upload_status="SKIPPED")
            self.video_updated.emit(rec)
            return
        elif cfg.duration_filter == "long_only" and rec.is_short:
            self.log_signal.emit(f"⏩ Bỏ qua video ngắn {duration}s vì đang bật chế độ 'Chỉ video dài'", "info")
            rec.upload_status = "SKIPPED"
            self.cfg_mgr.update_record(v.video_id, upload_status="SKIPPED")
            self.video_updated.emit(rec)
            return

        # 3. Create metadata file beside video for reference
        meta_txt_path = Path(file_path).with_suffix(".txt")
        caption_text = self._build_caption(v.title, cfg)
        try:
            meta_txt_path.write_text(
                f"TITLE: {v.title}\nURL: {v.url}\nPUBLISHED: {v.published_at}\n\nCAPTION:\n{caption_text}\n",
                encoding="utf-8"
            )
        except Exception:
            pass

        # 4. Upload to TikTok (if enabled)
        if not cfg.auto_upload_tiktok:
            self.log_signal.emit(f"💾 Đã lưu video và file mô tả tại: {file_path}", "success")
            return

        self.log_signal.emit(f"📤 Đang chuẩn bị đăng video lên TikTok...", "info")
        self.status_changed.emit(f"Đang đăng TikTok: {v.video_id}")
        rec.upload_status = "UPLOADING"
        self.cfg_mgr.update_record(v.video_id, upload_status="UPLOADING")
        self.video_updated.emit(rec)

        uploader = TikTokUploader()
        try:
            uploader.upload_video(
                video_path=file_path,
                caption=caption_text,
                privacy=cfg.tiktok_privacy,
                headless=cfg.headless_browser,
                callback=lambda msg: self.log_signal.emit(f"  [TikTok] {msg}", "info"),
            )
            rec.upload_status = "UPLOADED"
            self.cfg_mgr.update_record(v.video_id, upload_status="UPLOADED")
            self.video_updated.emit(rec)
            self.log_signal.emit(f"🎉 ĐÃ ĐĂNG LÊN TIKTOK THÀNH CÔNG: '{v.title}'", "success")

        except Exception as up_err:
            rec.upload_status = "FAILED"
            rec.error_message = f"Upload error: {up_err}"
            self.cfg_mgr.update_record(v.video_id, upload_status="FAILED", error_message=str(up_err))
            self.video_updated.emit(rec)
            self.log_signal.emit(f"❌ Lỗi khi đăng TikTok ({v.video_id}): {up_err}", "error")

    def _build_caption(self, title: str, cfg: ReupConfig) -> str:
        text = cfg.caption_template.replace("{title}", title).replace("{channel}", cfg.channel_title)
        if "{tags}" in text:
            text = text.replace("{tags}", cfg.custom_hashtags)
        elif cfg.custom_hashtags and cfg.custom_hashtags not in text:
            text = f"{text}\n\n{cfg.custom_hashtags}"
        return text.strip()

