"""Shared FFmpeg/FFprobe helpers, hardware codec probing, and file utilities."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".flv", ".ts"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg", ".opus"}


@dataclass
class VideoInfo:
    path: Path
    duration: float
    width: int
    height: int
    has_audio: bool
    fps: float


def find_binary(name: str) -> str:
    """Resolve executable path for ffmpeg/ffprobe."""
    found = shutil.which(name)
    if found:
        return found
    candidates = [
        Path.home() / "AppData/Local/Programs/Python/Python312/Scripts" / f"{name}.exe",
        Path("C:/ffmpeg/bin") / f"{name}.exe",
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)
    return name


FFMPEG_BIN = find_binary("ffmpeg")
FFPROBE_BIN = find_binary("ffprobe")


def _creation_flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def strip_vietnamese_accents(text: str) -> str:
    """Remove Vietnamese diacritics and replace special Đ/đ cleanly."""
    text = text.replace("Đ", "D").replace("đ", "d")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def sanitize_filename(name: str, remove_accents: bool = False) -> str:
    """Sanitize a filename stem safely for Windows paths."""
    cleaned = strip_vietnamese_accents(name) if remove_accents else name
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", cleaned).strip(" .")
    return cleaned or "video"


def list_media_files(folder: str | Path, extensions: set[str], recursive: bool = False) -> list[Path]:
    """List sorted media files in a folder."""
    root = Path(folder)
    if not root.is_dir():
        return []
    iterator: Iterable[Path] = root.rglob("*") if recursive else root.iterdir()
    files = [p for p in iterator if p.is_file() and p.suffix.lower() in extensions]
    return sorted(files, key=lambda p: p.name.lower())


def probe_video(path: str | Path) -> VideoInfo:
    """Inspect video metadata using ffprobe."""
    p = Path(path)
    cmd = [
        FFPROBE_BIN,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(p),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_creation_flags(),
        timeout=30,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {p.name}: {res.stderr.strip()}")
    data = json.loads(res.stdout or "{}")
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration") or 0.0)
    if duration <= 0 and v_stream:
        duration = float(v_stream.get("duration") or 0.0)
    width = int(v_stream.get("width") or 1280) if v_stream else 1280
    height = int(v_stream.get("height") or 720) if v_stream else 720
    fps = 30.0
    if v_stream and v_stream.get("r_frame_rate"):
        num, _, den = str(v_stream["r_frame_rate"]).partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            fps = 30.0
    return VideoInfo(
        path=p,
        duration=max(0.0, duration),
        width=width,
        height=height,
        has_audio=a_stream is not None,
        fps=max(1.0, min(120.0, fps)),
    )


def detect_available_encoders() -> list[str]:
    """Return supported H.264 encoders on this machine."""
    try:
        res = subprocess.run(
            [FFMPEG_BIN, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_creation_flags(),
            timeout=10,
        )
        out = res.stdout
    except Exception:
        return ["libx264"]
    found = []
    for enc in ("h264_nvenc", "h264_qsv", "h264_amf", "libx264"):
        if enc in out:
            found.append(enc)
    return found or ["libx264"]


def resolve_codec(choice: str) -> str:
    """Map UI codec label to an FFmpeg video encoder name."""
    mapping = {
        "Tự động": None,
        "CPU (libx264)": "libx264",
        "NVIDIA (h264_nvenc)": "h264_nvenc",
        "Intel (h264_qsv)": "h264_qsv",
        "AMD (h264_amf)": "h264_amf",
    }
    if choice in mapping and mapping[choice]:
        return mapping[choice]  # type: ignore[return-value]
    available = detect_available_encoders()
    for preferred in ("h264_nvenc", "h264_qsv", "h264_amf", "libx264"):
        if preferred in available:
            return preferred
    return "libx264"


def codec_args(encoder: str, quality: str = "720p HD") -> list[str]:
    """Return quality-aware FFmpeg encoder flags."""
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "23", "-pix_fmt", "yuv420p"]
    if encoder == "h264_qsv":
        return ["-c:v", "h264_qsv", "-global_quality", "23", "-pix_fmt", "yuv420p"]
    if encoder == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "balanced", "-pix_fmt", "yuv420p"]
    crf = "20" if "1080" in quality else ("23" if "720" in quality else "26")
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-pix_fmt", "yuv420p"]


def resolution_for_format(fmt: str, quality: str) -> tuple[int, int]:
    """Compute target (width, height) from aspect format and quality tier."""
    base_short = 1080 if "1080" in quality else (480 if "480" in quality else 720)
    if fmt == "9:16":
        return (base_short, int(round(base_short * 16 / 9 / 2) * 2))
    if fmt == "16:9":
        return (int(round(base_short * 16 / 9 / 2) * 2), base_short)
    if fmt == "1:1":
        return (base_short, base_short)
    return (0, 0)


def escape_drawtext(text: str) -> str:
    """Escape text for FFmpeg drawtext filter."""
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace(",", "\\,")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def escape_filter_path(path: str | Path) -> str:
    """Escape Windows/Unix path for FFmpeg filter options like fontfile=..."""
    s = Path(path).resolve().as_posix()
    return s.replace(":", "\\:").replace("'", "\\'")


def hex_to_ffmpeg_color(hex_color: str, alpha: float = 1.0) -> str:
    """Convert #RRGGBB to FFmpeg color syntax with optional opacity."""
    c = hex_color.strip().lstrip("#")
    if len(c) != 6:
        c = "000000"
    if alpha >= 0.999:
        return f"0x{c}"
    return f"0x{c}@{max(0.0, min(1.0, alpha)):.2f}"


def build_atempo_chain(speed: float) -> str:
    """Build chained FFmpeg atempo filters for arbitrary speed factors (0.25..4.0+)."""
    if abs(speed - 1.0) < 0.005:
        return ""
    parts: list[str] = []
    remaining = max(0.25, min(8.0, speed))
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    parts.append(f"atempo={remaining:.4f}")
    return ",".join(parts)


def run_ffmpeg(
    cmd: list[str],
    total_duration: float = 0.0,
    on_progress: Optional[Callable[[float], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> None:
    """Execute FFmpeg with optional progress callback and cancellation check."""
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_creation_flags(),
    )
    time_re = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
    stderr_lines: list[str] = []
    try:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr_lines.append(line)
            if cancel_check and cancel_check():
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise InterruptedError("Đã dừng tác vụ theo yêu cầu.")
            if on_progress and total_duration > 0:
                m = time_re.search(line)
                if m:
                    sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                    on_progress(min(1.0, sec / total_duration))
        rc = proc.wait()
        if rc != 0:
            tail = "".join(stderr_lines[-12:]).strip()
            raise RuntimeError(f"FFmpeg error (code {rc}):\n{tail}")
    finally:
        if proc.poll() is None:
            proc.kill()

