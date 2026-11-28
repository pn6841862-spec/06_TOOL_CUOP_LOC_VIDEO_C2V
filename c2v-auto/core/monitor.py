"""YouTube channel monitor (API + RSS fallback) and Telegram Bot notifier."""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Optional

import httpx


@dataclass
class MonitoredChannel:
    channel_id: str
    display_name: str = ""
    paused: bool = False
    proxy: str = ""


@dataclass
class DetectedVideo:
    video_id: str
    channel_id: str
    channel_name: str
    title: str
    published_at: str
    duration_sec: int = 0
    is_short: bool = False

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"

    @property
    def kind_label(self) -> str:
        return "Short" if self.is_short else "Video dài"


def _read_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return str(winreg.QueryValueEx(k, name)[0]).strip()
        except OSError:
            return ""
    return ""


@dataclass
class AutoConfig:
    youtube_api_keys: list[str] = field(default_factory=list)
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    scan_interval_sec: int = 10
    lookback_minutes: int = 60
    duration_filter: str = "Cả short và dài"
    cooldown_minutes: int = 90
    channels: list[MonitoredChannel] = field(default_factory=list)
    seen_videos: dict[str, str] = field(default_factory=dict)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "AutoConfig":
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            chans = [MonitoredChannel(**c) for c in raw.pop("channels", [])]
            valid = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
            cfg = cls(**valid, channels=chans)
        else:
            cfg = cls()
        if not cfg.youtube_api_keys:
            yt = _read_env("YOUTUBE_API_KEY")
            if yt:
                cfg.youtube_api_keys = [k.strip() for k in yt.split(",") if k.strip()]
        if not cfg.telegram_bot_token:
            cfg.telegram_bot_token = _read_env("TELEGRAM_BOT_TOKEN")
        if not cfg.telegram_chat_id:
            cfg.telegram_chat_id = _read_env("TELEGRAM_CHAT_ID")
        return cfg


def parse_iso_duration(iso: str) -> int:
    """Convert ISO-8601 duration (PT1H2M30S) to total seconds."""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return h * 3600 + mi * 60 + s


def resolve_channel_id(raw_line: str) -> tuple[str, str]:
    """Parse 'URL_or_ID | Optional Name' and resolve UC... channel ID if needed."""
    parts = [p.strip() for p in raw_line.split("|", 1)]
    target = parts[0]
    alias = parts[1] if len(parts) > 1 else ""
    m_uc = re.search(r"(UC[A-Za-z0-9_-]{20,})", target)
    if m_uc:
        return m_uc.group(1), alias
    url = target if target.startswith("http") else f"https://www.youtube.com/{target.lstrip('/')}"
    resp = httpx.get(url, follow_redirects=True, timeout=15.0, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    m_id = re.search(r'"externalId":"(UC[A-Za-z0-9_-]{20,})"', resp.text) or re.search(
        r"channel_id=(UC[A-Za-z0-9_-]{20,})", resp.text
    )
    if not m_id:
        raise ValueError(f"Không tìm thấy Channel ID từ: {target}")
    return m_id.group(1), alias


def matches_duration_filter(duration_sec: int, is_short: bool, filter_label: str) -> bool:
    """Apply duration filter selection."""
    if filter_label == "Cả short và dài":
        return True
    if "Chỉ short" in filter_label:
        return is_short or (0 < duration_sec <= 60)
    if "> 3 phút" in filter_label:
        return duration_sec > 180
    if "Chỉ video dài" in filter_label:
        return (not is_short) and duration_sec > 60
    return True


def fetch_latest_via_rss(channel: MonitoredChannel) -> list[DetectedVideo]:
    """Fetch recent uploads from YouTube Atom RSS feed, falling back to yt-dlp when RSS returns 404."""
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel.channel_id}"
    try:
        resp = httpx.get(url, timeout=15.0, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code == 200:
            ns = {
                "atom": "http://www.w3.org/2005/Atom",
                "yt": "http://www.youtube.com/xml/schemas/2015",
            }
            root = ET.fromstring(resp.text)
            ch_name = channel.display_name or (root.findtext("atom:title", default=channel.channel_id, namespaces=ns))
            videos: list[DetectedVideo] = []
            for entry in root.findall("atom:entry", ns):
                vid_id = entry.findtext("yt:videoId", default="", namespaces=ns)
                title = entry.findtext("atom:title", default="", namespaces=ns)
                pub = entry.findtext("atom:published", default="", namespaces=ns)
                link_el = entry.find("atom:link", ns)
                href = link_el.attrib.get("href", "") if link_el is not None else ""
                if vid_id:
                    videos.append(
                        DetectedVideo(
                            video_id=vid_id,
                            channel_id=channel.channel_id,
                            channel_name=ch_name,
                            title=title,
                            published_at=pub,
                            duration_sec=0,
                            is_short="/shorts/" in href,
                        )
                    )
            return videos
    except Exception:
        pass

    ytdlp = shutil.which("yt-dlp") or "yt-dlp"
    ch_url = f"https://www.youtube.com/channel/{channel.channel_id}/videos"
    res = subprocess.run(
        [ytdlp, "--dump-json", "--flat-playlist", "--playlist-end", "5", ch_url],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        timeout=45,
    )
    videos = []
    for line in (res.stdout or "").splitlines():
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        vid_id = o.get("id") or ""
        if vid_id:
            dur = int(o.get("duration") or 0)
            videos.append(
                DetectedVideo(
                    video_id=vid_id,
                    channel_id=channel.channel_id,
                    channel_name=channel.display_name or o.get("channel") or channel.channel_id,
                    title=o.get("title") or vid_id,
                    published_at="",
                    duration_sec=dur,
                    is_short=0 < dur <= 60,
                )
            )
    return videos


def fetch_latest_via_api(channel: MonitoredChannel, api_key: str) -> list[DetectedVideo]:
    """Fetch recent uploads using YouTube Data API v3 (includes exact duration)."""
    uploads_pl = "UU" + channel.channel_id[2:] if channel.channel_id.startswith("UC") else channel.channel_id
    r1 = httpx.get(
        "https://www.googleapis.com/youtube/v3/playlistItems",
        params={"part": "contentDetails", "playlistId": uploads_pl, "maxResults": 10, "key": api_key},
        timeout=15.0,
    )
    r1.raise_for_status()
    vids = [it["contentDetails"]["videoId"] for it in r1.json().get("items", []) if "contentDetails" in it]
    if not vids:
        return []
    r2 = httpx.get(
        "https://www.googleapis.com/youtube/v3/videos",
        params={"part": "snippet,contentDetails", "id": ",".join(vids), "key": api_key},
        timeout=15.0,
    )
    r2.raise_for_status()
    out: list[DetectedVideo] = []
    for v in r2.json().get("items", []):
        sn = v.get("snippet", {})
        dur = parse_iso_duration(v.get("contentDetails", {}).get("duration", ""))
        ch_name = channel.display_name or sn.get("channelTitle", channel.channel_id)
        out.append(
            DetectedVideo(
                video_id=v["id"],
                channel_id=channel.channel_id,
                channel_name=ch_name,
                title=sn.get("title", ""),
                published_at=sn.get("publishedAt", ""),
                duration_sec=dur,
                is_short=0 < dur <= 60,
            )
        )
    return out


def send_telegram_notification(bot_token: str, chat_id: str, video: DetectedVideo) -> None:
    """Send new video alert via Telegram Bot API."""
    if not bot_token.strip() or not chat_id.strip():
        return
    msg = (
        f"🔔 <b>Video mới ({video.kind_label})</b>\n"
        f"📺 Kênh: {video.channel_name}\n"
        f"🎬 Tiêu đề: {video.title}\n"
        f"🕒 Đăng lúc: {video.published_at}\n"
        f"🔗 {video.url}"
    )
    resp = httpx.post(
        f"https://api.telegram.org/bot{bot_token.strip()}/sendMessage",
        json={"chat_id": chat_id.strip(), "text": msg, "parse_mode": "HTML"},
        timeout=15.0,
    )
    resp.raise_for_status()


def is_within_lookback(published_at: str, lookback_minutes: int) -> bool:
    """Check if ISO timestamp is within lookback_minutes from now."""
    if not published_at:
        return True
    try:
        dt = datetime.datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    except ValueError:
        return True
    age_min = (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds() / 60.0
    return age_min <= max(1, lookback_minutes)


def scan_once(
    cfg: AutoConfig,
    log: Callable[[str], None],
    on_detected: Callable[[DetectedVideo], None],
    cancel_check: Callable[[], bool],
) -> list[DetectedVideo]:
    """Scan all active monitored channels once and notify on new matches."""
    detected: list[DetectedVideo] = []
    active = [c for c in cfg.channels if not c.paused]
    api_key = cfg.youtube_api_keys[0] if cfg.youtube_api_keys else ""

    for idx, ch in enumerate(active, start=1):
        if cancel_check():
            break
        try:
            items = fetch_latest_via_api(ch, api_key) if api_key else fetch_latest_via_rss(ch)
            for vid in items:
                if vid.video_id in cfg.seen_videos:
                    continue
                if not is_within_lookback(vid.published_at, cfg.lookback_minutes):
                    continue
                if not matches_duration_filter(vid.duration_sec, vid.is_short, cfg.duration_filter):
                    continue
                cfg.seen_videos[vid.video_id] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                detected.append(vid)
                on_detected(vid)
                log(f"🆕 [{vid.channel_name}] {vid.title} ({vid.url})")
                if cfg.telegram_bot_token and cfg.telegram_chat_id:
                    try:
                        send_telegram_notification(cfg.telegram_bot_token, cfg.telegram_chat_id, vid)
                        log(f"📨 Đã gửi Telegram: {vid.video_id}")
                    except Exception as t_err:
                        log(f"⚠️ Lỗi Telegram: {t_err}")
        except Exception as exc:
            log(f"⚠️ [{idx}/{len(active)}] {ch.channel_id}: {exc}")
    return detected

