"""Short video pipeline: Whisper transcription, AI/heuristic highlights, ASS burn-in, and FFmpeg 9:16 render."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import httpx

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def read_env_secret(name: str) -> str:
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
class ShortsConfig:
    source_path: str = ""
    output_dir: str = str(Path.cwd() / "shorts_output")
    duration_range: str = "30s~50s"
    language: str = "Tự động"
    max_parts: str = "Tự động"
    ai_provider: str = "Tự động (Không cần AI Key)"
    ai_model: str = "gemini-3.1-flash-lite-preview"
    ai_keys: list[str] = field(default_factory=list)
    youtube_api_keys: list[str] = field(default_factory=list)
    one_folder_per_video: bool = True

    def __post_init__(self) -> None:
        if not self.ai_keys:
            gk = read_env_secret("GEMINI_API_KEY")
            if gk:
                self.ai_keys = [gk]
                if self.ai_provider == "Tự động (Không cần AI Key)":
                    self.ai_provider = "Gemini"
        if not self.youtube_api_keys:
            yk = read_env_secret("YOUTUBE_API_KEY")
            if yk:
                self.youtube_api_keys = [k.strip() for k in yk.split(",") if k.strip()]

    layout_mode: str = "Bình thường"  # Bình thường | Giữ tỉ lệ gốc
    quality: str = "720p"
    bg_mode: str = "Màu nền"  # Màu nền | Blur nền
    bg_color: str = "#000000"

    show_title: bool = True
    title_text: str = "Tiêu đề sẽ nằm ở đây"
    ai_title: bool = True
    title_bg_on: bool = True
    title_bg_color: str = "#FFFFFF"
    title_text_color: str = "#000000"
    title_outline_on: bool = False
    title_outline_color: str = "#475569"

    show_hook: bool = False
    hook_text: str = ""
    hook_bg_on: bool = True
    hook_bg_color: str = "#9CA3AF"
    hook_text_color: str = "#111827"
    hook_outline_on: bool = False
    hook_outline_color: str = "#475569"

    show_subs: bool = True
    sub_style: str = "Tự Động"  # Tự Động | Highlight từng chữ | Đơn giản
    sub_bg_on: bool = False
    sub_bg_color: str = "#111827"
    sub_text_color: str = "#FFFFFF"
    sub_outline_on: bool = True
    sub_outline_color: str = "#000000"
    sub_size_pct: int = 50
    sub_pos_y: float = 0.72


@dataclass
class HighlightSegment:
    start: float
    end: float
    title: str


def _bin(name: str) -> str:
    return shutil.which(name) or name


def _flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def parse_duration_range(label: str) -> tuple[float, float]:
    nums = [float(x) for x in re.findall(r"\d+", label)]
    if len(nums) >= 2:
        return nums[0], nums[1]
    return 30.0, 50.0


def probe_video_info(path: Path) -> tuple[float, int, int, bool]:
    res = subprocess.run(
        [_bin("ffprobe"), "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_flags(),
        timeout=30,
    )
    data = json.loads(res.stdout or "{}")
    streams = data.get("streams", [])
    vs = next((s for s in streams if s.get("codec_type") == "video"), {})
    as_ = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float(data.get("format", {}).get("duration") or vs.get("duration") or 0.0)
    return dur, int(vs.get("width") or 1280), int(vs.get("height") or 720), as_ is not None


def _ass_color(hex_rgb: str, alpha_0_255: int = 0) -> str:
    h = hex_rgb.strip().lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha_0_255:02X}{b}{g}{r}"


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60.0
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass_subtitles(
    words_or_segs: list[dict],
    seg_start: float,
    seg_end: float,
    cfg: ShortsConfig,
    title_str: str,
    play_w: int,
    play_h: int,
) -> str:
    """Generate ASS subtitle file with styled Title, Hook, and word-highlighted or line captions."""
    sub_fs = max(24, int(36 * cfg.sub_size_pct / 50.0))
    sub_border = 3 if cfg.sub_bg_on else 1
    sub_outline = 3 if cfg.sub_outline_on else 0
    sub_back = _ass_color(cfg.sub_bg_color, 80) if cfg.sub_bg_on else "&H80000000"
    sub_margin_v = max(40, int(play_h * (1.0 - cfg.sub_pos_y)))

    title_back = _ass_color(cfg.title_bg_color, 0) if cfg.title_bg_on else "&HFF000000"
    title_bs = 3 if cfg.title_bg_on else 1
    hook_back = _ass_color(cfg.hook_bg_color, 0) if cfg.hook_bg_on else "&HFF000000"
    hook_bs = 3 if cfg.hook_bg_on else 1

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_w}
PlayResY: {play_h}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,Arial,44,{_ass_color(cfg.title_text_color)},&H000000FF,{_ass_color(cfg.title_outline_color)},{title_back},1,0,0,0,100,100,0,0,{title_bs},{2 if cfg.title_outline_on else 0},0,8,40,40,140,1
Style: Hook,Arial,36,{_ass_color(cfg.hook_text_color)},&H000000FF,{_ass_color(cfg.hook_outline_color)},{hook_back},1,0,0,0,100,100,0,0,{hook_bs},{2 if cfg.hook_outline_on else 0},0,8,40,40,220,1
Style: Sub,Arial,{sub_fs},{_ass_color(cfg.sub_text_color)},&H0000FFFF,{_ass_color(cfg.sub_outline_color)},{sub_back},1,0,0,0,100,100,0,0,{sub_border},{sub_outline},1,2,36,36,{sub_margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    dur = max(0.5, seg_end - seg_start)
    if cfg.show_title and title_str.strip():
        events.append(f"Dialogue: 1,0:00:00.00,{_fmt_ass_time(dur)},Title,,0,0,0,,{title_str.strip()}")
    if cfg.show_hook and cfg.hook_text.strip():
        events.append(f"Dialogue: 1,0:00:00.00,{_fmt_ass_time(dur)},Hook,,0,0,0,,{cfg.hook_text.strip()}")

    if cfg.show_subs:
        use_karaoke = "Highlight" in cfg.sub_style or "Tự Động" in cfg.sub_style
        for item in words_or_segs:
            st = float(item["start"])
            en = float(item["end"])
            if en <= seg_start or st >= seg_end:
                continue
            rs = max(0.0, st - seg_start)
            re_ = min(dur, en - seg_start)
            words = item.get("words") or []
            if use_karaoke and words:
                # Group into chunks of 4 words
                for i in range(0, len(words), 4):
                    chunk = words[i : i + 4]
                    cs = max(0.0, float(chunk[0]["start"]) - seg_start)
                    ce = min(dur, float(chunk[-1]["end"]) - seg_start)
                    if ce <= cs:
                        continue
                    k_parts = []
                    for w in chunk:
                        wd = max(10, int((float(w["end"]) - float(w["start"])) * 100))
                        k_parts.append(f"{{\\kf{wd}}}{w['word'].strip()}")
                    events.append(f"Dialogue: 0,{_fmt_ass_time(cs)},{_fmt_ass_time(ce)},Sub,,0,0,0,,{' '.join(k_parts)}")
            else:
                txt = item.get("text", "").strip()
                if txt:
                    events.append(f"Dialogue: 0,{_fmt_ass_time(rs)},{_fmt_ass_time(re_)},Sub,,0,0,0,,{txt}")

    return header + "\n".join(events) + "\n"


def transcribe_video_whisper(
    video_path: Path,
    language: str,
    log: Callable[[str], None],
) -> list[dict]:
    """Transcribe video speech using openai-whisper if available and audio exists."""
    try:
        import whisper  # type: ignore
    except ImportError:
        log("openai-whisper chưa khả dụng — dùng cắt theo thời lượng mặc định.")
        return []

    lang_map = {
        "Tự động": None,
        "Tiếng Việt": "vi",
        "English": "en",
        "Tiếng Nhật": "ja",
        "Tiếng Hàn": "ko",
        "Tiếng Thái": "th",
        "Tiếng Trung": "zh",
    }
    lang_code = lang_map.get(language)
    log("🎙️ Đang nhận diện giọng nói bằng Whisper (base)...")
    model = whisper.load_model("base")
    result = model.transcribe(str(video_path), language=lang_code, word_timestamps=True)
    return list(result.get("segments", []))


def select_highlight_segments(
    duration: float,
    transcript_segs: list[dict],
    cfg: ShortsConfig,
    fallback_title: str,
    log: Callable[[str], None],
) -> list[HighlightSegment]:
    """Pick viral highlight clips via Gemini/OpenAI or deterministic transcript/duration heuristic."""
    min_d, max_d = parse_duration_range(cfg.duration_range)
    target_d = (min_d + max_d) / 2.0
    max_n = max(1, int(duration // max(10.0, min_d))) if cfg.max_parts == "Tự động" else max(1, int(cfg.max_parts))
    max_n = min(max_n, 10)

    transcript_text = "\n".join(f"[{s['start']:.1f}-{s['end']:.1f}] {s.get('text', '').strip()}" for s in transcript_segs)

    # Try AI provider if key supplied
    key = cfg.ai_keys[0].strip() if cfg.ai_keys else ""
    if key and transcript_text and "Không cần" not in cfg.ai_provider:
        prompt = (
            f"Pick up to {max_n} best viral short segments ({min_d:.0f}-{max_d:.0f}s each) from this transcript.\n"
            f"Return STRICT JSON array of objects: [{{'start': number, 'end': number, 'title': string}}].\n"
            f"Transcript:\n{transcript_text[:12000]}"
        )
        try:
            if cfg.ai_provider == "Gemini":
                from google import genai  # type: ignore

                client = genai.Client(api_key=key)
                resp = client.models.generate_content(model=cfg.ai_model, contents=prompt)
                raw = resp.text or ""
            else:
                from openai import OpenAI  # type: ignore

                client = OpenAI(api_key=key)
                resp = client.chat.completions.create(
                    model=cfg.ai_model,
                    messages=[{"role": "user", "content": prompt}],
                )
                raw = resp.choices[0].message.content or ""
            m = re.search(r"\[.*\]", raw, re.DOTALL)
            if m:
                arr = json.loads(m.group(0).replace("'", '"'))
                picked = [
                    HighlightSegment(
                        start=max(0.0, float(x["start"])),
                        end=min(duration, float(x["end"])),
                        title=str(x.get("title") or fallback_title),
                    )
                    for x in arr
                    if float(x["end"]) - float(x["start"]) >= 5.0
                ]
                if picked:
                    log(f"🤖 AI chọn được {len(picked)} đoạn highlight.")
                    return picked[:max_n]
        except Exception as exc:
            log(f"⚠️ AI highlight fallback sang heuristic: {exc}")

    # Heuristic slicing along transcript boundaries or equal segments
    segments: list[HighlightSegment] = []
    cursor = 0.0
    while len(segments) < max_n and cursor + 5.0 < duration:
        end = min(duration, cursor + target_d)
        if transcript_segs:
            for s in transcript_segs:
                if abs(float(s["end"]) - end) < 6.0 and float(s["end"]) - cursor >= min_d:
                    end = min(duration, float(s["end"]))
                    break
        snippet = ""
        for s in transcript_segs:
            if float(s["start"]) >= cursor and float(s["start"]) < end:
                snippet = s.get("text", "").strip()[:60]
                if snippet:
                    break
        title = snippet if (cfg.ai_title and snippet) else (cfg.title_text if cfg.title_text != "Tiêu đề sẽ nằm ở đây" else fallback_title)
        segments.append(HighlightSegment(start=cursor, end=end, title=title))
        cursor = end
    return segments


def process_shorts_batch(
    cfg: ShortsConfig,
    log: Callable[[str], None],
    on_progress: Callable[[float], None],
    cancel_check: Callable[[], bool],
) -> int:
    """Process one video or folder of videos into styled vertical Shorts."""
    src = Path(cfg.source_path)
    if src.is_file():
        videos = [src]
    elif src.is_dir():
        videos = sorted(p for p in src.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS)
    else:
        raise FileNotFoundError("Không tìm thấy file hoặc thư mục video nguồn.")

    if not videos:
        raise FileNotFoundError("Không có file video hợp lệ.")

    out_root = Path(cfg.output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    created = 0

    for v_idx, vid in enumerate(videos, start=1):
        if cancel_check():
            break
        log(f"🎬 Đang xử lý ({v_idx}/{len(videos)}): {vid.name}")
        dur, w, h, has_audio = probe_video_info(vid)
        transcript = transcribe_video_whisper(vid, cfg.language, log) if has_audio else []
        highlights = select_highlight_segments(dur, transcript, cfg, vid.stem.replace("_", " "), log)

        vid_out_dir = (out_root / vid.stem) if cfg.one_folder_per_video else out_root
        vid_out_dir.mkdir(parents=True, exist_ok=True)

        if cfg.layout_mode == "Giữ tỉ lệ gốc":
            play_w = 1080 if cfg.quality == "1080p" else 720
            play_h = max(360, int(round(play_w * h / max(1, w) / 2) * 2))
        else:
            play_w, play_h = (1080, 1920) if cfg.quality == "1080p" else (720, 1280)

        for s_idx, seg in enumerate(highlights, start=1):
            if cancel_check():
                break
            out_file = vid_out_dir / f"{vid.stem}_short_{s_idx:02d}.mp4"
            ass_text = build_ass_subtitles(transcript, seg.start, seg.end, cfg, seg.title, play_w, play_h)
            with tempfile.NamedTemporaryFile("w", suffix=".ass", delete=False, encoding="utf-8") as tf:
                tf.write(ass_text)
                ass_path = Path(tf.name)
            try:
                esc_ass = ass_path.resolve().as_posix().replace(":", "\\:")
                if cfg.layout_mode == "Giữ tỉ lệ gốc":
                    vf = f"scale={play_w}:{play_h}:force_original_aspect_ratio=decrease,pad={play_w}:{play_h}:(ow-iw)/2:(oh-ih)/2:black,ass='{esc_ass}'"
                elif cfg.bg_mode == "Blur nền":
                    vf = (
                        f"split=2[main][bg];"
                        f"[bg]scale={play_w}:{play_h}:force_original_aspect_ratio=increase,crop={play_w}:{play_h},boxblur=20:2[bgb];"
                        f"[main]scale={play_w}:-2:force_original_aspect_ratio=decrease[fg];"
                        f"[bgb][fg]overlay=(W-w)/2:(H-h)/2,ass='{esc_ass}'"
                    )
                else:
                    vf = (
                        f"scale={play_w}:{int(play_h*0.58)}:force_original_aspect_ratio=decrease,"
                        f"pad={play_w}:{play_h}:(ow-iw)/2:(oh-ih)/2:{cfg.bg_color},ass='{esc_ass}'"
                    )

                cmd = [
                    _bin("ffmpeg"),
                    "-y",
                    "-ss",
                    f"{seg.start:.2f}",
                    "-t",
                    f"{max(1.0, seg.end - seg.start):.2f}",
                    "-i",
                    str(vid),
                ]
                if "split=2" in vf:
                    cmd += ["-filter_complex", vf]
                else:
                    cmd += ["-vf", vf]
                cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-c:a", "aac", "-movflags", "+faststart", str(out_file)]
                res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=_flags())
                if res.returncode != 0:
                    raise RuntimeError(res.stderr[-250:])
                created += 1
                log(f"[OK] Đã tạo {out_file.name} ({seg.end - seg.start:.1f}s)")
            finally:
                ass_path.unlink(missing_ok=True)

        on_progress(v_idx / len(videos))
    return created


def scan_youtube_channel(channel_url: str, yt_keys: list[str], min_views: int = 0) -> list[dict]:
    """Fetch videos on a YouTube channel via API v3 or yt-dlp fallback."""
    if yt_keys:
        key = yt_keys[0].strip()
        m_uc = re.search(r"(UC[A-Za-z0-9_-]{20,})", channel_url)
        m_h = re.search(r"(@[A-Za-z0-9._-]+)", channel_url)
        params: dict[str, str] = {"part": "contentDetails", "key": key}
        if m_uc:
            params["id"] = m_uc.group(1)
        elif m_h:
            params["forHandle"] = m_h.group(1)
        if "id" in params or "forHandle" in params:
            ch = httpx.get("https://www.googleapis.com/youtube/v3/channels", params=params, timeout=15.0).json()
            items = ch.get("items", [])
            if items:
                upl = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
                pl = httpx.get(
                    "https://www.googleapis.com/youtube/v3/playlistItems",
                    params={"part": "contentDetails", "playlistId": upl, "maxResults": 50, "key": key},
                    timeout=15.0,
                ).json()
                vids = [x["contentDetails"]["videoId"] for x in pl.get("items", [])]
                if vids:
                    vd = httpx.get(
                        "https://www.googleapis.com/youtube/v3/videos",
                        params={"part": "snippet,statistics,contentDetails", "id": ",".join(vids), "key": key},
                        timeout=15.0,
                    ).json()
                    rows = []
                    for v in vd.get("items", []):
                        st = v.get("statistics", {})
                        views = int(st.get("viewCount") or 0)
                        if views < min_views:
                            continue
                        rows.append({
                            "title": v["snippet"]["title"],
                            "views": views,
                            "likes": int(st.get("likeCount") or 0),
                            "published": v["snippet"]["publishedAt"][:10],
                            "duration": v["contentDetails"]["duration"],
                            "url": f"https://www.youtube.com/watch?v={v['id']}",
                        })
                    return rows

    res = subprocess.run(
        [_bin("yt-dlp"), "--dump-json", "--flat-playlist", "--playlist-end", "50", channel_url.strip()],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_flags(),
        timeout=90,
    )
    rows = []
    for line in (res.stdout or "").splitlines():
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        views = int(o.get("view_count") or 0)
        if views < min_views:
            continue
        rows.append({
            "title": o.get("title") or o.get("id", ""),
            "views": views,
            "likes": int(o.get("like_count") or 0),
            "published": o.get("upload_date") or "",
            "duration": str(int(o.get("duration") or 0)) + "s",
            "url": o.get("webpage_url") or f"https://www.youtube.com/watch?v={o.get('id', '')}",
        })
    return rows

