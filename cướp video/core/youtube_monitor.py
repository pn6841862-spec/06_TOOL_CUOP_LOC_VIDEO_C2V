"""YouTube Channel Monitor supporting both RSS Feed (free, no quota) and Data API v3."""

from __future__ import annotations

import datetime
import html
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional

import httpx

ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)


@dataclass
class YouTubeVideo:
    video_id: str
    channel_id: str
    channel_name: str
    title: str
    url: str
    published_at: str
    description: str = ""
    thumbnail_url: str = ""
    duration_sec: int = 0
    is_short: bool = False


class YouTubeChannelResolver:
    """Resolves channel ID (UC...) and channel title from @handle, custom URL, or channel URL."""

    @staticmethod
    def clean_input(input_val: str) -> str:
        s = input_val.strip()
        # Remove trailing slash
        return s.rstrip("/")

    @classmethod
    def resolve_channel(cls, raw_input: str) -> tuple[str, str]:
        """Returns (channel_id, channel_title). Raises ValueError if not found."""
        s = cls.clean_input(raw_input)
        if not s:
            raise ValueError("Vui lòng nhập Channel ID, @handle hoặc đường dẫn kênh YouTube")

        # Direct UC... ID check
        if re.match(r"^UC[a-zA-Z0-9_-]{22}$", s):
            # Fetch channel title from RSS feed
            title = cls._get_title_from_rss(s) or s
            return s, title

        # Extract handle or URL
        url = s
        if not url.startswith("http://") and not url.startswith("https://"):
            if s.startswith("@"):
                url = f"https://www.youtube.com/{s}"
            elif "/" not in s:
                url = f"https://www.youtube.com/@{s}"
            else:
                url = f"https://www.youtube.com/{s}"

        headers = {
            "User-Agent": USER_AGENT,
            "Accept-Language": "vi,en-US;q=0.9,en;q=0.8",
        }
        try:
            with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    raise ValueError(f"Không thể truy cập kênh (HTTP {resp.status_code})")
                text = resp.text
        except Exception as e:
            if isinstance(e, ValueError):
                raise
            raise ValueError(f"Lỗi khi kết nối YouTube: {e}")

        # Regex patterns to extract UC... ID
        patterns = [
            r'<meta itemprop="identifier" content="(UC[a-zA-Z0-9_-]{22})"',
            r'"channelId":"(UC[a-zA-Z0-9_-]{22})"',
            r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[a-zA-Z0-9_-]{22})"',
            r'<meta property="og:url" content="https://www\.youtube\.com/channel/(UC[a-zA-Z0-9_-]{22})"',
        ]
        channel_id = ""
        for p in patterns:
            m = re.search(p, text)
            if m:
                channel_id = m.group(1)
                break

        if not channel_id:
            raise ValueError("Không tìm thấy Channel ID từ đường dẫn này. Hãy kiểm tra lại tên kênh.")

        # Extract channel title
        title_match = re.search(r'<meta property="og:title" content="([^"]+)"', text)
        title = html.unescape(title_match.group(1)) if title_match else channel_id
        return channel_id, title

    @classmethod
    def _get_title_from_rss(cls, channel_id: str) -> str:
        rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        try:
            with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                r = client.get(rss_url)
                if r.status_code == 200:
                    root = ET.fromstring(r.content)
                    title_elem = root.find("atom:title", ATOM_NS)
                    if title_elem is not None and title_elem.text:
                        return title_elem.text.strip()
        except Exception:
            pass
        return ""


def parse_iso8601_duration(iso_str: str) -> int:
    """Parses ISO-8601 duration (e.g. PT1M30S or PT55S) into total seconds."""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_str or "")
    if not m:
        return 0
    h = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return h * 3600 + minutes * 60 + s


class YouTubeMonitor:
    """Fetches latest videos using either RSS Feed or YouTube Data API v3."""

    def __init__(self, channel_id: str, channel_name: str = "", api_key: str = ""):
        self.channel_id = channel_id.strip()
        self.channel_name = channel_name.strip()
        self.api_key = api_key.strip()

    def fetch_videos_rss(self, limit: int = 15) -> list[YouTubeVideo]:
        """Method 1: Fetch via YouTube Atom RSS Feed (Free, 0 Quota, no API key)."""
        if not self.channel_id:
            raise ValueError("Thiếu Channel ID để quét RSS")

        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={self.channel_id}"
        headers = {"User-Agent": USER_AGENT}

        with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                raise RuntimeError(f"Lỗi tải RSS Feed: HTTP {resp.status_code}")
            content = resp.content

        root = ET.fromstring(content)
        ch_title_elem = root.find("atom:title", ATOM_NS)
        ch_title = ch_title_elem.text.strip() if ch_title_elem is not None and ch_title_elem.text else self.channel_name

        videos: list[YouTubeVideo] = []
        entries = root.findall("atom:entry", ATOM_NS)

        for entry in entries[:limit]:
            vid_elem = entry.find("yt:videoId", ATOM_NS)
            if vid_elem is None or not vid_elem.text:
                continue
            vid_id = vid_elem.text.strip()

            title_elem = entry.find("atom:title", ATOM_NS)
            title = title_elem.text.strip() if title_elem is not None and title_elem.text else ""

            pub_elem = entry.find("atom:published", ATOM_NS)
            published = pub_elem.text.strip() if pub_elem is not None and pub_elem.text else ""

            # Media description and thumbnail
            desc = ""
            thumb = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
            mg = entry.find("media:group", ATOM_NS)
            if mg is not None:
                d_elem = mg.find("media:description", ATOM_NS)
                if d_elem is not None and d_elem.text:
                    desc = d_elem.text.strip()
                t_elem = mg.find("media:thumbnail", ATOM_NS)
                if t_elem is not None and "url" in t_elem.attrib:
                    thumb = t_elem.attrib["url"]

            # Quick heuristic check for Shorts via title/desc hashtags
            is_short = bool(re.search(r"#shorts?\b", f"{title} {desc}", re.IGNORECASE))

            videos.append(YouTubeVideo(
                video_id=vid_id,
                channel_id=self.channel_id,
                channel_name=ch_title,
                title=title,
                url=f"https://www.youtube.com/watch?v={vid_id}",
                published_at=published,
                description=desc,
                thumbnail_url=thumb,
                is_short=is_short,
            ))

        return videos

    def fetch_videos_api(self, limit: int = 15) -> list[YouTubeVideo]:
        """Method 2: Fetch via YouTube Data API v3 (PlaylistItems - 1 unit quota)."""
        if not self.channel_id:
            raise ValueError("Thiếu Channel ID")
        if not self.api_key:
            raise ValueError("Cần có YouTube API Key để dùng chế độ Data API v3")

        # Convert UC... to Uploads playlist UU...
        uploads_playlist = "UU" + self.channel_id[2:] if self.channel_id.startswith("UC") else self.channel_id

        api_url = "https://www.googleapis.com/youtube/v3/playlistItems"
        params = {
            "part": "snippet,contentDetails",
            "playlistId": uploads_playlist,
            "maxResults": min(limit, 50),
            "key": self.api_key,
        }

        with httpx.Client(timeout=15.0) as client:
            resp = client.get(api_url, params=params)
            if resp.status_code != 200:
                err_data = resp.json().get("error", {})
                msg = err_data.get("message", f"HTTP {resp.status_code}")
                raise RuntimeError(f"Lỗi YouTube API: {msg}")
            data = resp.json()

        items = data.get("items", [])
        if not items:
            return []

        # Collect video IDs to batch-fetch exact duration & is_short
        vid_ids = [it["contentDetails"]["videoId"] for it in items if "contentDetails" in it]
        durations = self._fetch_video_durations(vid_ids)

        videos: list[YouTubeVideo] = []
        for it in items:
            snippet = it.get("snippet", {})
            vid_id = it.get("contentDetails", {}).get("videoId")
            if not vid_id:
                continue

            title = snippet.get("title", "")
            desc = snippet.get("description", "")
            ch_name = snippet.get("channelTitle", self.channel_name)
            published = snippet.get("publishedAt", "")
            thumb = snippet.get("thumbnails", {}).get("high", {}).get("url", f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg")

            dur_sec = durations.get(vid_id, 0)
            # Standard shorts definition: <= 60s or hashtag
            is_short = (0 < dur_sec <= 60) or bool(re.search(r"#shorts?\b", f"{title} {desc}", re.IGNORECASE))

            videos.append(YouTubeVideo(
                video_id=vid_id,
                channel_id=self.channel_id,
                channel_name=ch_name,
                title=title,
                url=f"https://www.youtube.com/watch?v={vid_id}",
                published_at=published,
                description=desc,
                thumbnail_url=thumb,
                duration_sec=dur_sec,
                is_short=is_short,
            ))

        return videos

    def _fetch_video_durations(self, video_ids: list[str]) -> dict[str, int]:
        """Fetch video duration in seconds via videos.list endpoint."""
        if not video_ids or not self.api_key:
            return {}
        api_url = "https://www.googleapis.com/youtube/v3/videos"
        params = {
            "part": "contentDetails",
            "id": ",".join(video_ids[:50]),
            "key": self.api_key,
        }
        dur_map: dict[str, int] = {}
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(api_url, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    for it in data.get("items", []):
                        vid_id = it.get("id")
                        dur_iso = it.get("contentDetails", {}).get("duration", "")
                        dur_map[vid_id] = parse_iso8601_duration(dur_iso)
        except Exception:
            pass
        return dur_map

    def fetch_latest_videos(self, method: str = "rss", limit: int = 15) -> list[YouTubeVideo]:
        """Unified method dispatcher."""
        if method.lower() == "api":
            return self.fetch_videos_api(limit=limit)
        return self.fetch_videos_rss(limit=limit)

