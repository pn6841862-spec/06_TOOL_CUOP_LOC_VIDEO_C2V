"""YouTube Data API v3 client with key rotation + yt-dlp fallback for C2V KEY."""

from __future__ import annotations

import csv
import datetime
import json
import os
import re
import subprocess
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

import httpx

YT_API_BASE = "https://www.googleapis.com/youtube/v3"


@dataclass
class ChannelRecord:
    channel_id: str
    title: str
    custom_url: str = ""
    country: str = ""
    published_at: str = ""
    age_days: float = 0.0
    subscribers: int = 0
    total_views: int = 0
    total_videos: int = 0
    thumbnail_url: str = ""
    score: int = 0

    @property
    def url(self) -> str:
        if self.custom_url and self.custom_url.startswith("@"):
            return f"https://www.youtube.com/{self.custom_url}"
        return f"https://www.youtube.com/channel/{self.channel_id}"


@dataclass
class VideoStat:
    video_id: str
    title: str
    published_at: str
    views: int
    likes: int
    duration_sec: int
    tags: list[str]

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"

    @property
    def views_per_day(self) -> float:
        dt = _parse_iso_dt(self.published_at)
        if not dt:
            return float(self.views)
        days = max(0.05, (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds() / 86400.0)
        return self.views / days


@dataclass
class ChannelAnalysis:
    channel: ChannelRecord
    recent_videos: list[VideoStat]
    avg_views_per_day: float
    max_views_per_day: float
    top_video: Optional[VideoStat]
    top_tags: list[tuple[str, int]]
    similar_channels: list[ChannelRecord]


def _parse_iso_dt(val: str) -> Optional[datetime.datetime]:
    if not val:
        return None
    try:
        return datetime.datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


def compute_age_days(published_at: str) -> float:
    dt = _parse_iso_dt(published_at)
    if not dt:
        return 0.0
    return round(max(0.0, (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds() / 86400.0), 1)


def parse_channel_identifier(raw: str) -> tuple[str, str]:
    """Return ('id', UC...) or ('handle', @...) or ('query', raw) from user input."""
    s = raw.strip()
    m_uc = re.search(r"(UC[A-Za-z0-9_-]{20,})", s)
    if m_uc:
        return ("id", m_uc.group(1))
    m_handle = re.search(r"(@[A-Za-z0-9._-]+)", s)
    if m_handle:
        return ("handle", m_handle.group(1))
    return ("query", s)


def extract_top_keywords(videos: list[VideoStat], limit: int = 20) -> list[tuple[str, int]]:
    """Extract top tags or title words from recent videos."""
    counts: Counter[str] = Counter()
    stopwords = {"the", "and", "for", "with", "this", "that", "from", "you", "your", "video", "shorts", "của", "và", "cho", "với"}
    for v in videos:
        for t in v.tags:
            tt = t.strip().lower()
            if len(tt) >= 2:
                counts[tt] += 2
        for w in re.findall(r"[\w\u3040-\u30ff\u4e00-\u9fff]{3,}", v.title.lower()):
            if w not in stopwords:
                counts[w] += 1
    return counts.most_common(limit)


class YouTubeKeyRotator:
    """Manage and auto-rotate multiple YouTube Data API v3 keys."""

    def __init__(self, keys: list[str]) -> None:
        self.keys = [k.strip() for k in keys if k.strip()]
        self.idx = 0

    def has_keys(self) -> bool:
        return len(self.keys) > 0

    def get(self, endpoint: str, params: dict[str, str | int]) -> dict:
        if not self.keys:
            raise RuntimeError("Chưa có YouTube API Key.")
        last_err = ""
        for _ in range(len(self.keys)):
            key = self.keys[self.idx % len(self.keys)]
            q = dict(params)
            q["key"] = key
            resp = httpx.get(f"{YT_API_BASE}/{endpoint}", params=q, timeout=20.0)
            if resp.status_code == 200:
                return resp.json()
            data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            reason = ""
            for err in data.get("error", {}).get("errors", []):
                reason = err.get("reason", "")
            last_err = f"HTTP {resp.status_code} ({reason or resp.text[:120]})"
            if resp.status_code in (403, 429) and ("quota" in last_err.lower() or "limit" in last_err.lower()):
                self.idx = (self.idx + 1) % len(self.keys)
                continue
            raise RuntimeError(last_err)
        raise RuntimeError(f"Tất cả YouTube API Key đều hết quota: {last_err}")


def _ytdlp_search_channels(
    keyword: str,
    max_results: int,
    log: Callable[[str], None],
    cancel_check: Callable[[], bool],
) -> list[ChannelRecord]:
    """Fallback channel discovery via yt-dlp when no YouTube API key is supplied."""
    limit = min(max(5, max_results), 50)
    cmd = ["yt-dlp", "--dump-json", "--flat-playlist", f"ytsearch{limit}:{keyword}"]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        timeout=90,
    )
    seen: dict[str, ChannelRecord] = {}
    for line in (res.stdout or "").splitlines():
        if cancel_check():
            break
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        cid = obj.get("channel_id") or ""
        cname = obj.get("channel") or obj.get("uploader") or ""
        if cid and cid not in seen:
            seen[cid] = ChannelRecord(
                channel_id=cid,
                title=cname or cid,
                custom_url=obj.get("uploader_id") or "",
                total_views=int(obj.get("view_count") or 0),
                subscribers=int(obj.get("channel_follower_count") or 0),
            )
    log(f"[Fallback yt-dlp] Từ khóa '{keyword}': tìm thấy {len(seen)} kênh.")
    return list(seen.values())


def search_channels_by_keywords(
    keys: list[str],
    keywords: list[str],
    region_code: str,
    recent_days: int,
    max_per_keyword: int,
    min_subs: int,
    max_subs: int,
    min_age_days: float,
    max_age_days: float,
    log: Callable[[str], None],
    on_batch: Callable[[list[ChannelRecord]], None],
    cancel_check: Callable[[], bool],
) -> list[ChannelRecord]:
    """Search YouTube channels by keywords and hydrate full channel stats."""
    rotator = YouTubeKeyRotator(keys)
    all_channels: dict[str, ChannelRecord] = {}
    published_after = (
        datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=max(1, recent_days))
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    if not rotator.has_keys():
        log("Chưa nhập YouTube API Key — chuyển sang chế độ fallback yt-dlp (giới hạn thông tin).")
        for kw in keywords:
            if cancel_check():
                break
            batch = _ytdlp_search_channels(kw, max_per_keyword, log, cancel_check)
            fresh = [c for c in batch if c.channel_id not in all_channels]
            for c in fresh:
                all_channels[c.channel_id] = c
            if fresh:
                on_batch(fresh)
        return list(all_channels.values())

    for kw in keywords:
        if cancel_check():
            break
        log(f"Đang quét từ khóa: {kw} (region={region_code or 'GLOBAL'})...")
        found_cids: list[str] = []
        page_token = ""
        fetched = 0
        while fetched < max_per_keyword and not cancel_check():
            params: dict[str, str | int] = {
                "part": "snippet",
                "type": "video",
                "q": kw,
                "maxResults": min(50, max_per_keyword - fetched),
                "publishedAfter": published_after,
                "order": "viewCount",
            }
            if region_code.strip():
                params["regionCode"] = region_code.strip().upper()
            if page_token:
                params["pageToken"] = page_token
            data = rotator.get("search", params)
            items = data.get("items", [])
            if not items:
                break
            for item in items:
                cid = item.get("snippet", {}).get("channelId")
                if cid and cid not in all_channels and cid not in found_cids:
                    found_cids.append(cid)
            fetched += len(items)
            page_token = data.get("nextPageToken", "")
            if not page_token:
                break

        # Hydrate in chunks of 50
        for i in range(0, len(found_cids), 50):
            if cancel_check():
                break
            chunk = found_cids[i : i + 50]
            cdata = rotator.get("channels", {"part": "snippet,statistics", "id": ",".join(chunk)})
            hydrated: list[ChannelRecord] = []
            for ch in cdata.get("items", []):
                sn = ch.get("snippet", {})
                st = ch.get("statistics", {})
                pub = sn.get("publishedAt", "")
                age = compute_age_days(pub)
                subs = int(st.get("subscriberCount") or 0)
                if subs < min_subs or (max_subs > 0 and subs > max_subs):
                    continue
                if age < min_age_days or (max_age_days > 0 and age > max_age_days):
                    continue
                thumbs = sn.get("thumbnails", {})
                turl = (thumbs.get("default") or thumbs.get("medium") or {}).get("url", "")
                rec = ChannelRecord(
                    channel_id=ch["id"],
                    title=sn.get("title", ch["id"]),
                    custom_url=sn.get("customUrl", ""),
                    country=sn.get("country", ""),
                    published_at=pub,
                    age_days=age,
                    subscribers=subs,
                    total_views=int(st.get("viewCount") or 0),
                    total_videos=int(st.get("videoCount") or 0),
                    thumbnail_url=turl,
                )
                all_channels[rec.channel_id] = rec
                hydrated.append(rec)
            log(f"Đã phân tích {min(i + len(chunk), len(found_cids))}/{len(found_cids)} kênh cho '{kw}'...")
            if hydrated:
                on_batch(hydrated)

    log("Hoàn tất.")
    return list(all_channels.values())


def analyze_channel(keys: list[str], raw_input: str, recent_count: int = 8) -> ChannelAnalysis:
    """Analyze a single YouTube channel and discover similar channels by tags/keywords."""
    rotator = YouTubeKeyRotator(keys)
    kind, val = parse_channel_identifier(raw_input)
    if not rotator.has_keys():
        raise RuntimeError("Tab Phân tích kênh yêu cầu ít nhất 1 YouTube Data API v3 key.")

    ch_params: dict[str, str | int] = {"part": "snippet,statistics,contentDetails"}
    if kind == "id":
        ch_params["id"] = val
    elif kind == "handle":
        ch_params["forHandle"] = val
    else:
        sdata = rotator.get("search", {"part": "snippet", "type": "channel", "q": val, "maxResults": 1})
        items = sdata.get("items", [])
        if not items:
            raise ValueError(f"Không tìm thấy kênh cho: {raw_input}")
        ch_params["id"] = items[0]["snippet"]["channelId"]

    cdata = rotator.get("channels", ch_params)
    items = cdata.get("items", [])
    if not items:
        raise ValueError(f"Không tìm thấy kênh: {raw_input}")
    ch = items[0]
    sn, st = ch.get("snippet", {}), ch.get("statistics", {})
    pub = sn.get("publishedAt", "")
    uploads_pl = ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")

    rec = ChannelRecord(
        channel_id=ch["id"],
        title=sn.get("title", ch["id"]),
        custom_url=sn.get("customUrl", ""),
        country=sn.get("country", ""),
        published_at=pub,
        age_days=compute_age_days(pub),
        subscribers=int(st.get("subscriberCount") or 0),
        total_views=int(st.get("viewCount") or 0),
        total_videos=int(st.get("videoCount") or 0),
        thumbnail_url=(sn.get("thumbnails", {}).get("default") or {}).get("url", ""),
    )

    video_ids: list[str] = []
    if uploads_pl:
        pl_data = rotator.get(
            "playlistItems",
            {"part": "contentDetails", "playlistId": uploads_pl, "maxResults": min(50, max(1, recent_count))},
        )
        video_ids = [it["contentDetails"]["videoId"] for it in pl_data.get("items", []) if "contentDetails" in it]

    videos: list[VideoStat] = []
    if video_ids:
        vdata = rotator.get("videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(video_ids)})
        for v in vdata.get("items", []):
            vsn = v.get("snippet", {})
            vst = v.get("statistics", {})
            videos.append(
                VideoStat(
                    video_id=v["id"],
                    title=vsn.get("title", ""),
                    published_at=vsn.get("publishedAt", ""),
                    views=int(vst.get("viewCount") or 0),
                    likes=int(vst.get("likeCount") or 0),
                    duration_sec=0,
                    tags=list(vsn.get("tags") or []),
                )
            )

    vpds = [v.views_per_day for v in videos]
    avg_vpd = sum(vpds) / len(vpds) if vpds else 0.0
    max_vpd = max(vpds) if vpds else 0.0
    top_vid = max(videos, key=lambda v: v.views) if videos else None
    top_tags = extract_top_keywords(videos, limit=20)

    # Similar channels by top tags/keywords
    sim_scores: Counter[str] = Counter()
    queries = [tag for tag, _ in top_tags[:3]] or [rec.title]
    for q in queries:
        sdata = rotator.get("search", {"part": "snippet", "type": "video", "q": q, "maxResults": 15})
        for it in sdata.get("items", []):
            cid = it.get("snippet", {}).get("channelId")
            if cid and cid != rec.channel_id:
                sim_scores[cid] += 1

    similar: list[ChannelRecord] = []
    if sim_scores:
        top_cids = [cid for cid, _ in sim_scores.most_common(25)]
        scdata = rotator.get("channels", {"part": "snippet,statistics", "id": ",".join(top_cids)})
        for item in scdata.get("items", []):
            ssn, sst = item.get("snippet", {}), item.get("statistics", {})
            cid = item["id"]
            similar.append(
                ChannelRecord(
                    channel_id=cid,
                    title=ssn.get("title", cid),
                    custom_url=ssn.get("customUrl", ""),
                    country=ssn.get("country", ""),
                    published_at=ssn.get("publishedAt", ""),
                    age_days=compute_age_days(ssn.get("publishedAt", "")),
                    subscribers=int(sst.get("subscriberCount") or 0),
                    total_views=int(sst.get("viewCount") or 0),
                    total_videos=int(sst.get("videoCount") or 0),
                    thumbnail_url=(ssn.get("thumbnails", {}).get("default") or {}).get("url", ""),
                    score=sim_scores[cid],
                )
            )
        similar.sort(key=lambda c: (c.score, c.total_views), reverse=True)

    return ChannelAnalysis(
        channel=rec,
        recent_videos=videos,
        avg_views_per_day=avg_vpd,
        max_views_per_day=max_vpd,
        top_video=top_vid,
        top_tags=top_tags,
        similar_channels=similar,
    )


def export_channels_csv(channels: list[ChannelRecord], path: str | Path) -> None:
    """Export channel list to UTF-8-SIG CSV compatible with Excel and Google Sheets."""
    p = Path(path)
    fields = [
        "channel_id",
        "title",
        "url",
        "country",
        "published_at",
        "age_days",
        "subscribers",
        "total_views",
        "total_videos",
    ]
    with p.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for ch in channels:
            row = asdict(ch)
            writer.writerow({
                "channel_id": row["channel_id"],
                "title": row["title"],
                "url": ch.url,
                "country": row["country"],
                "published_at": row["published_at"],
                "age_days": row["age_days"],
                "subscribers": row["subscribers"],
                "total_views": row["total_views"],
                "total_videos": row["total_videos"],
            })


def import_channels_csv(path: str | Path) -> list[ChannelRecord]:
    """Import previously exported CSV channels."""
    p = Path(path)
    records: list[ChannelRecord] = []
    with p.open("r", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            records.append(
                ChannelRecord(
                    channel_id=row.get("channel_id", ""),
                    title=row.get("title", ""),
                    country=row.get("country", ""),
                    published_at=row.get("published_at", ""),
                    age_days=float(row.get("age_days") or 0.0),
                    subscribers=int(float(row.get("subscribers") or 0)),
                    total_views=int(float(row.get("total_views") or 0)),
                    total_videos=int(float(row.get("total_videos") or 0)),
                )
            )
    return records

