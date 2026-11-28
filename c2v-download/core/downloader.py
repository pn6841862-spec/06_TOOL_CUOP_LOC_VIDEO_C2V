"""4-platform yt-dlp command builder, channel scraper, and batch downloader."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional


@dataclass
class DownloadOptions:
    platform: str = "YouTube"
    output_dir: str = str(Path.cwd() / "downloads")
    quality: str = "720p"
    fmt: str = "MP4"
    threads: int = 3
    folder_by_channel: bool = True
    download_subs: bool = False
    sub_format: str = "SRT"
    channel_mode: str = "Mới nhất"  # Tất cả | Mới nhất | Cũ nhất
    channel_limit: int = 4
    cookies_path: str = ""
    cookies_text: str = ""
    proxies: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.proxies is None:
            self.proxies = []


def _ytdlp_bin() -> str:
    return shutil.which("yt-dlp") or "yt-dlp"


def _flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def build_ytdlp_command(
    url: str,
    opts: DownloadOptions,
    cookies_file: Optional[Path] = None,
    proxy: str = "",
) -> list[str]:
    """Build yt-dlp CLI arguments honoring quality, format, folder, subs, cookies, and proxy."""
    out_root = Path(opts.output_dir)
    if opts.folder_by_channel:
        out_tmpl = str(out_root / "%(uploader|channel|Unknown)s" / "%(title).120B [%(id)s].%(ext)s")
    else:
        out_tmpl = str(out_root / "%(title).120B [%(id)s].%(ext)s")

    cmd = [_ytdlp_bin(), "--no-warnings", "--newline"]

    # Auto-detect JS runtime to enable full YouTube JS extraction without deprecation warnings
    if shutil.which("node"):
        cmd += ["--js-runtimes", "node"]
    elif shutil.which("deno"):
        cmd += ["--js-runtimes", "deno"]
    elif shutil.which("bun"):
        cmd += ["--js-runtimes", "bun"]

    cmd += ["-o", out_tmpl]

    if opts.fmt.upper() == "MP3" or opts.quality == "Audio":
        cmd += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:
        height_map = {"1080p": 1080, "720p": 720, "480p": 480, "360p": 360}
        ext = opts.fmt.lower()
        if opts.quality in height_map:
            h = height_map[opts.quality]
            cmd += ["-f", f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best"]
        else:
            cmd += ["-f", "bestvideo+bestaudio/best"]
        cmd += ["--merge-output-format", ext]

    if opts.download_subs:
        sub_fmt = opts.sub_format.lower()
        cmd += ["--write-subs", "--write-auto-subs", "--sub-langs", "vi,en.*", "--convert-subs", sub_fmt]

    # Channel / playlist sorting & limit heuristics
    if any(tok in url.lower() for tok in ("/@", "/channel/", "/c/", "/user/", "playlist", "/videos", "/reels")):
        if opts.channel_mode == "Mới nhất":
            cmd += ["--playlist-end", str(max(1, opts.channel_limit))]
        elif opts.channel_mode == "Cũ nhất":
            cmd += ["--playlist-reverse", "--playlist-end", str(max(1, opts.channel_limit))]

    if cookies_file and cookies_file.is_file():
        cmd += ["--cookies", str(cookies_file)]
    elif opts.cookies_path and Path(opts.cookies_path).is_file():
        cmd += ["--cookies", opts.cookies_path]

    if proxy.strip():
        cmd += ["--proxy", proxy.strip()]

    cmd.append(url.strip())
    return cmd


def scrape_channel_videos(
    channel_url: str,
    limit: int = 50,
    min_views: int = 0,
) -> list[dict]:
    """Fetch video metadata list from a channel/profile URL using yt-dlp flat-playlist."""
    cmd = [
        _ytdlp_bin(),
        "--dump-json",
        "--flat-playlist",
    ]
    if shutil.which("node"):
        cmd += ["--js-runtimes", "node"]
    elif shutil.which("deno"):
        cmd += ["--js-runtimes", "deno"]
    elif shutil.which("bun"):
        cmd += ["--js-runtimes", "bun"]

    cmd += [
        "--playlist-end",
        str(max(1, limit)),
        channel_url.strip(),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_flags(),
        timeout=90,
    )
    items: list[dict] = []
    for line in (res.stdout or "").splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        views = int(obj.get("view_count") or 0)
        if views < min_views:
            continue
        vid_url = obj.get("webpage_url") or obj.get("url") or ""
        if vid_url and not vid_url.startswith("http") and obj.get("id"):
            vid_url = f"https://www.youtube.com/watch?v={obj['id']}"
        items.append(
            {
                "title": obj.get("title") or obj.get("id") or "Video",
                "views": views,
                "duration": int(obj.get("duration") or 0),
                "url": vid_url,
            }
        )
    return items


def run_download_batch(
    urls: list[str],
    opts: DownloadOptions,
    log: Callable[[str], None],
    on_item_status: Callable[[str, str], None],
    on_counts: Callable[[int, int], None],
    cancel_check: Callable[[], bool],
) -> tuple[int, int, list[str]]:
    """Download URLs concurrently with yt-dlp."""
    Path(opts.output_dir).mkdir(parents=True, exist_ok=True)
    tmp_cookie: Optional[Path] = None
    if opts.cookies_text.strip() and not (opts.cookies_path and Path(opts.cookies_path).is_file()):
        tmp_cookie = Path(opts.output_dir) / ".c2v_dl_cookies.txt"
        tmp_cookie.write_text(opts.cookies_text, encoding="utf-8")

    ok_count = 0
    err_count = 0
    failed_urls: list[str] = []
    pct_re = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")

    def _run_one(idx: int, u: str) -> None:
        proxy = opts.proxies[idx % len(opts.proxies)] if opts.proxies else ""
        cmd = build_ytdlp_command(u, opts, tmp_cookie, proxy=proxy)
        on_item_status(u, "Đang khởi chạy yt-dlp...")
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_flags(),
        )
        assert proc.stdout is not None
        tail: list[str] = []
        for line in proc.stdout:
            s = line.strip()
            if s:
                tail.append(s)
                if len(tail) > 15:
                    tail.pop(0)
            if cancel_check():
                proc.terminate()
                raise InterruptedError("Đã dừng tải.")
            m = pct_re.search(s)
            if m:
                on_item_status(u, f"Đang tải: {m.group(1)}%")
            elif "[ExtractAudio]" in s or "[Merger]" in s:
                on_item_status(u, "Đang ghép video/audio...")
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(" | ".join(tail[-3:]) or f"yt-dlp exited {rc}")

    try:
        with ThreadPoolExecutor(max_workers=max(1, opts.threads)) as pool:
            futs = {pool.submit(_run_one, i, u): u for i, u in enumerate(urls)}
            for fut in as_completed(futs):
                u = futs[fut]
                try:
                    fut.result()
                    ok_count += 1
                    on_item_status(u, "✅ Hoàn tất")
                    log(f"[OK] {u}")
                except InterruptedError:
                    on_item_status(u, "⏹ Đã dừng")
                except Exception as exc:
                    err_count += 1
                    failed_urls.append(u)
                    raw_err = str(exc)
                    if "Sign in to confirm you’re not a bot" in raw_err or "confirm you're not a bot" in raw_err:
                        friendly = "YouTube yêu cầu Cookies (bot check). Vui lòng nạp file cookies.txt qua nút 'Cookies...'"
                    elif "Video unavailable" in raw_err:
                        friendly = "Video không khả dụng hoặc bị xóa/giới hạn vùng."
                    elif "Private video" in raw_err:
                        friendly = "Video này ở chế độ riêng tư."
                    else:
                        friendly = raw_err[:120]
                    on_item_status(u, f"❌ Lỗi: {friendly}")
                    log(f"[ERR] {u} -> {exc}")
                on_counts(ok_count, err_count)
    finally:
        if tmp_cookie and tmp_cookie.exists():
            tmp_cookie.unlink(missing_ok=True)
    return ok_count, err_count, failed_urls

