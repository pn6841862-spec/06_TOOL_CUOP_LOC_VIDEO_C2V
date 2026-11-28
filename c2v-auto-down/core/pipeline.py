"""YouTube monitor + yt-dlp download + FFmpeg auto-part render + Telegram alert."""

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
class ChannelEntry:
    channel_id: str
    display_name: str = ""
    proxy: str = ""
    paused: bool = False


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
class AutoDownConfig:
    youtube_api_keys: list[str] = field(default_factory=list)
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    cookies_path: str = ""
    cookies_text: str = ""
    global_proxies: list[str] = field(default_factory=list)
    download_dir: str = str(Path.cwd() / "downloads")
    render_dir: str = str(Path.cwd() / "rendered")
    scan_interval_sec: int = 10
    lookback_minutes: int = 1440
    worker_threads: int = 4
    duration_filter: str = "Chỉ video dài (> 3 phút)"
    cooldown_minutes: int = 60
    part_duration_sec: int = 120
    output_format: str = "9:16"
    speed: float = 1.0
    delete_raw_after_render: bool = False
    channels: list[ChannelEntry] = field(default_factory=list)
    seen_videos: dict[str, str] = field(default_factory=dict)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "AutoDownConfig":
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            chans = [ChannelEntry(**c) for c in raw.pop("channels", [])]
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
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def resolve_channel(raw_line: str) -> tuple[str, str]:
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
        raise ValueError(f"Không tìm thấy Channel ID: {target}")
    return m_id.group(1), alias


def _find_bin(name: str) -> str:
    return shutil.which(name) or name


def _flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def probe_duration(path: Path) -> float:
    res = subprocess.run(
        [_find_bin("ffprobe"), "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_flags(),
        timeout=20,
    )
    if res.returncode != 0:
        return 0.0
    data = json.loads(res.stdout or "{}")
    return float(data.get("format", {}).get("duration") or 0.0)


def fetch_channel_uploads(ch: ChannelEntry, api_key: str) -> list[dict]:
    """Fetch recent videos via YouTube API v3 or zero-quota Atom RSS."""
    if api_key:
        pl_id = "UU" + ch.channel_id[2:] if ch.channel_id.startswith("UC") else ch.channel_id
        r1 = httpx.get(
            "https://www.googleapis.com/youtube/v3/playlistItems",
            params={"part": "contentDetails", "playlistId": pl_id, "maxResults": 10, "key": api_key},
            timeout=15.0,
        )
        r1.raise_for_status()
        vids = [x["contentDetails"]["videoId"] for x in r1.json().get("items", []) if "contentDetails" in x]
        if not vids:
            return []
        r2 = httpx.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,contentDetails", "id": ",".join(vids), "key": api_key},
            timeout=15.0,
        )
        r2.raise_for_status()
        out = []
        for v in r2.json().get("items", []):
            sn = v.get("snippet", {})
            dur = parse_iso_duration(v.get("contentDetails", {}).get("duration", ""))
            out.append(
                {
                    "video_id": v["id"],
                    "title": sn.get("title", ""),
                    "published_at": sn.get("publishedAt", ""),
                    "duration": dur,
                    "channel_name": ch.display_name or sn.get("channelTitle", ch.channel_id),
                }
            )
        return out

    try:
        resp = httpx.get(
            f"https://www.youtube.com/feeds/videos.xml?channel_id={ch.channel_id}",
            timeout=15.0,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        if resp.status_code == 200:
            ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
            root = ET.fromstring(resp.text)
            cname = ch.display_name or root.findtext("atom:title", default=ch.channel_id, namespaces=ns)
            out = []
            for entry in root.findall("atom:entry", ns):
                vid_id = entry.findtext("yt:videoId", default="", namespaces=ns)
                link_el = entry.find("atom:link", ns)
                href = link_el.attrib.get("href", "") if link_el is not None else ""
                if vid_id:
                    out.append(
                        {
                            "video_id": vid_id,
                            "title": entry.findtext("atom:title", default="", namespaces=ns),
                            "published_at": entry.findtext("atom:published", default="", namespaces=ns),
                            "duration": 30 if "/shorts/" in href else 0,
                            "channel_name": cname,
                        }
                    )
            return out
    except Exception:
        pass

    res = subprocess.run(
        [
            _find_bin("yt-dlp"),
            "--dump-json",
            "--flat-playlist",
            "--playlist-end",
            "5",
            f"https://www.youtube.com/channel/{ch.channel_id}/videos",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_flags(),
        timeout=45,
    )
    out = []
    for line in (res.stdout or "").splitlines():
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        vid_id = o.get("id") or ""
        if vid_id:
            out.append(
                {
                    "video_id": vid_id,
                    "title": o.get("title") or vid_id,
                    "published_at": "",
                    "duration": int(o.get("duration") or 0),
                    "channel_name": ch.display_name or o.get("channel") or ch.channel_id,
                }
            )
    return out


def download_and_render_video(
    video_info: dict,
    channel: ChannelEntry,
    cfg: AutoDownConfig,
    log: Callable[[str], None],
    on_progress: Callable[[int, str], None],
    cancel_check: Callable[[], bool],
) -> list[Path]:
    """Download a video using yt-dlp and auto-render parts via FFmpeg."""
    vid_id = video_info["video_id"]
    url = f"https://www.youtube.com/watch?v={vid_id}"
    dl_dir = Path(cfg.download_dir)
    rn_dir = Path(cfg.render_dir)
    dl_dir.mkdir(parents=True, exist_ok=True)
    rn_dir.mkdir(parents=True, exist_ok=True)

    safe_title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", video_info["title"])[:80].strip(" .") or vid_id
    raw_out = dl_dir / f"{safe_title}.mp4"
    proxy = channel.proxy or (cfg.global_proxies[0] if cfg.global_proxies else "")

    cmd = [
        _find_bin("yt-dlp"),
        "-f",
        "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format",
        "mp4",
        "-o",
        str(raw_out),
    ]
    if proxy:
        cmd += ["--proxy", proxy]
    cookie_file: Optional[Path] = None
    if cfg.cookies_path and Path(cfg.cookies_path).is_file():
        cmd += ["--cookies", cfg.cookies_path]
    elif cfg.cookies_text.strip():
        cookie_file = dl_dir / ".tmp_cookies.txt"
        cookie_file.write_text(cfg.cookies_text, encoding="utf-8")
        cmd += ["--cookies", str(cookie_file)]

    cmd.append(url)
    on_progress(10, f"Đang tải: {safe_title}")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=_flags())
    if cookie_file and cookie_file.exists():
        cookie_file.unlink(missing_ok=True)
    if res.returncode != 0:
        raise RuntimeError(f"yt-dlp lỗi: {res.stderr.strip()[-300:]}")

    dur = probe_duration(raw_out)
    part_len = max(10, cfg.part_duration_sec)
    n_parts = max(1, int((dur + part_len - 1) // part_len)) if dur > 0 else 1
    rendered: list[Path] = []
    ffmpeg = _find_bin("ffmpeg")

    for p_idx in range(n_parts):
        if cancel_check():
            break
        ss = p_idx * part_len
        t = min(part_len, max(1.0, dur - ss)) if dur > 0 else part_len
        out_part = rn_dir / f"{safe_title}_Part{p_idx + 1}.mp4"
        log(f"🎬 [Render] Part {p_idx + 1}/{n_parts}: ss={ss:.1f}s, t={t:.1f}s -> {out_part.name}")
        vf_parts = []
        if cfg.output_format == "9:16":
            vf_parts.append("scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2:black")
        elif cfg.output_format == "16:9":
            vf_parts.append("scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:black")
        if abs(cfg.speed - 1.0) > 0.01:
            vf_parts.append(f"setpts=PTS/{cfg.speed:.3f}")
        vf_parts.append("setsar=1")
        f_cmd = [ffmpeg, "-y", "-ss", f"{ss:.2f}", "-t", f"{t:.2f}", "-i", str(raw_out), "-vf", ",".join(vf_parts)]
        f_cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-movflags", "+faststart", str(out_part)]
        f_res = subprocess.run(f_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=_flags())
        if f_res.returncode != 0:
            raise RuntimeError(f"FFmpeg lỗi: {f_res.stderr[-250:]}")
        rendered.append(out_part)
        on_progress(25 + int(75 * (p_idx + 1) / n_parts), f"Đã render Part {p_idx + 1}/{n_parts}")

    if cfg.delete_raw_after_render:
        raw_out.unlink(missing_ok=True)
    return rendered


def send_telegram_alert(cfg: AutoDownConfig, channel_name: str, video_url: str, title: str, parts_count: int) -> None:
    if not cfg.telegram_bot_token.strip() or not cfg.telegram_chat_id.strip():
        return
    msg = (
        f"✅ <b>C2V AUTO DOWN</b>\n"
        f"📺 Kênh: {channel_name}\n"
        f"🎬 {title}\n"
        f"📦 Đã tải & render {parts_count} part\n"
        f"🔗 {video_url}"
    )
    httpx.post(
        f"https://api.telegram.org/bot{cfg.telegram_bot_token.strip()}/sendMessage",
        json={"chat_id": cfg.telegram_chat_id.strip(), "text": msg, "parse_mode": "HTML"},
        timeout=15.0,
    ).raise_for_status()

