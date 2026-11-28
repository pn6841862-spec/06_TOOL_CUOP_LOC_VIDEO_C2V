"""Tab 1 (Chức năng chính) settings, FFmpeg filtergraph builder, and batch processor."""

from __future__ import annotations

import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .ffmpeg_utils import (
    FFMPEG_BIN,
    VIDEO_EXTENSIONS,
    build_atempo_chain,
    codec_args,
    escape_drawtext,
    escape_filter_path,
    hex_to_ffmpeg_color,
    list_media_files,
    probe_video,
    resolution_for_format,
    resolve_codec,
    run_ffmpeg,
    sanitize_filename,
)


@dataclass
class CustomTextItem:
    text: str = ""
    size: int = 28
    bold: bool = True
    color: str = "#FFFFFF"
    x: float = 0.50
    y: float = 0.25


@dataclass
class MainToolConfig:
    input_dir: str = ""
    output_dir: str = ""
    parts_count: int = 2
    part_duration: float = 10.0
    from_sec: float = 0.0
    to_sec: float = 0.0
    range_mode: str = "Toàn bộ video"  # Chọn khoảng giây | Toàn bộ video | Chỉ phần đầu | Chỉ phần giữa | Chỉ phần cuối
    threads: int = 2

    trim_edges_enabled: bool = False
    trim_start_sec: float = 0.0
    trim_end_sec: float = 0.0

    auto_split_part: bool = False
    auto_parts_count: int = 2

    add_part: bool = True
    add_title: bool = True
    one_folder_per_video: bool = False
    short_render: bool = False
    method: str = "drawtext"
    output_format: str = "9:16"
    delete_source_after: bool = False
    remove_accents_in_name: bool = False

    bg_style: str = "solid"  # solid | blur | image
    bg_color: str = "#000000"
    bg_image_path: str = ""
    bg_scale: float = 1.0
    bg_pos_x: float = 0.5
    bg_pos_y: float = 0.5

    keep_input_aspect: bool = True
    flip_horizontal: bool = False
    flip_vertical: bool = False
    contrast: float = 1.0
    saturation: float = 1.0
    brightness: float = 0.0
    effect_preset: str = "None"  # None | Zoom nhẹ | Vignette | Sharpen

    sub_x: float = 0.50
    sub_y: float = 0.10
    main_pos_x: float = 0.50
    main_pos_y: float = 0.50
    main_size_w: float = 1.00
    main_size_h: float = 0.52

    crop_left: float = 0.0
    crop_right: float = 0.0
    crop_top: float = 0.0
    crop_bottom: float = 0.0

    part_x: float = 0.50
    part_y: float = 0.85

    logo_enabled: bool = False
    logo_path: str = ""
    logo_x: float = 0.08
    logo_y: float = 0.06
    logo_size: float = 0.18
    logo_opacity: float = 1.0

    quality: str = "720p HD"
    codec: str = "Tự động"
    speed: float = 1.0
    volume: float = 1.0

    font_name: str = "Arial"
    enable_subtitle: bool = True
    sub_size: int = 32
    sub_color: str = "#000000"
    sub_bg_on: bool = True
    sub_bg_color: str = "#FFFFFF"
    sub_outline_on: bool = False
    sub_outline_color: str = "#000000"

    part_size: int = 50
    part_color: str = "#000000"
    part_bg_on: bool = True
    part_bg_color: str = "#FFFFFF"
    part_outline_on: bool = False
    part_outline_color: str = "#000000"

    custom_texts: list[CustomTextItem] = field(default_factory=list)

    def to_json_file(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def from_json_file(cls, path: str | Path) -> "MainToolConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        texts = [CustomTextItem(**item) for item in raw.pop("custom_texts", [])]
        valid = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(**valid, custom_texts=texts)


def find_system_font(font_name: str) -> Optional[Path]:
    """Locate a Windows/system TTF/TTC font matching font_name."""
    win_fonts = Path("C:/Windows/Fonts")
    candidates_map = {
        "Arial": ["arialbd.ttf", "arial.ttf"],
        "Times": ["timesbd.ttf", "times.ttf"],
        "Tahoma": ["tahomabd.ttf", "tahoma.ttf"],
        "Calibri": ["calibrib.ttf", "calibri.ttf"],
        "Segoe UI": ["segoeuib.ttf", "segoeui.ttf"],
        "NotoSans": ["NotoSans-Bold.ttf", "NotoSans-Regular.ttf", "arial.ttf"],
        "YuGothic": ["YuGothB.ttc", "YuGothM.ttc", "msgothic.ttc"],
    }
    search_list = candidates_map.get(font_name, ["arialbd.ttf", "arial.ttf"])
    if win_fonts.is_dir():
        for fname in search_list:
            p = win_fonts / fname
            if p.exists():
                return p
        for any_ttf in win_fonts.glob("*.ttf"):
            return any_ttf
    return None


def compute_segments(duration: float, cfg: MainToolConfig) -> list[tuple[float, float]]:
    """Compute (start_sec, clip_duration_sec) segments for a single source video."""
    if duration <= 0.1:
        return []
    start_bound = max(0.0, cfg.trim_start_sec) if cfg.trim_edges_enabled else 0.0
    end_bound = max(start_bound + 0.2, duration - max(0.0, cfg.trim_end_sec)) if cfg.trim_edges_enabled else duration
    avail = max(0.2, end_bound - start_bound)

    if cfg.range_mode == "Toàn bộ video":
        if cfg.auto_split_part:
            n = max(1, cfg.auto_parts_count)
            seg_d = avail / n
            return [(start_bound + i * seg_d, seg_d) for i in range(n)]
        seg_d = max(1.0, cfg.part_duration)
        if cfg.short_render or cfg.parts_count <= 1:
            return [(start_bound, avail)]
        segments: list[tuple[float, float]] = []
        cursor = start_bound
        for _ in range(max(1, cfg.parts_count)):
            if cursor >= end_bound - 0.2:
                break
            d = min(seg_d, end_bound - cursor)
            segments.append((cursor, d))
            cursor += d
        return segments

    if cfg.range_mode == "Chỉ phần đầu":
        d = min(avail, max(1.0, cfg.part_duration))
        return [(start_bound, d)]

    if cfg.range_mode == "Chỉ phần cuối":
        d = min(avail, max(1.0, cfg.part_duration))
        return [(max(start_bound, end_bound - d), d)]

    if cfg.range_mode == "Chỉ phần giữa":
        d = min(avail, max(1.0, cfg.part_duration))
        mid = start_bound + max(0.0, (avail - d) / 2.0)
        return [(mid, d)]

    # Chọn khoảng giây
    s = max(start_bound, cfg.from_sec)
    e = min(end_bound, cfg.to_sec) if cfg.to_sec > cfg.from_sec else end_bound
    if e <= s + 0.1:
        return [(start_bound, avail)]
    sub_avail = e - s
    if cfg.auto_split_part:
        n = max(1, cfg.auto_parts_count)
        seg_d = sub_avail / n
        return [(s + i * seg_d, seg_d) for i in range(n)]
    return [(s, sub_avail)]


def build_main_ffmpeg_command(
    src_path: Path,
    out_path: Path,
    cfg: MainToolConfig,
    start_sec: float,
    clip_duration: float,
    part_index: int,
    src_has_audio: bool,
    single_frame_preview: bool = False,
) -> list[str]:
    """Construct the complete FFmpeg command for rendering a clip or preview frame."""
    canvas_w, canvas_h = resolution_for_format(cfg.output_format, cfg.quality)
    if canvas_w == 0 or canvas_h == 0:
        info = probe_video(src_path)
        canvas_w, canvas_h = info.width - (info.width % 2), info.height - (info.height % 2)

    inputs: list[str] = ["-y"]
    if not single_frame_preview:
        inputs += ["-ss", f"{start_sec:.3f}", "-t", f"{clip_duration:.3f}"]
    else:
        inputs += ["-ss", f"{start_sec:.3f}"]
    inputs += ["-i", str(src_path)]

    next_idx = 1
    bg_img_idx: Optional[int] = None
    logo_idx: Optional[int] = None

    if cfg.bg_style == "image" and cfg.bg_image_path and Path(cfg.bg_image_path).is_file():
        inputs += ["-i", str(cfg.bg_image_path)]
        bg_img_idx = next_idx
        next_idx += 1

    if cfg.logo_enabled and cfg.logo_path and Path(cfg.logo_path).is_file():
        inputs += ["-i", str(cfg.logo_path)]
        logo_idx = next_idx
        next_idx += 1

    filters: list[str] = []

    # 1. Background stream [bg]
    if cfg.bg_style == "blur":
        filters.append(
            f"[0:v]scale={canvas_w}:{canvas_h}:force_original_aspect_ratio=increase,"
            f"crop={canvas_w}:{canvas_h},boxblur=20:2,setsar=1[bg]"
        )
    elif bg_img_idx is not None:
        filters.append(
            f"[{bg_img_idx}:v]scale={canvas_w}:{canvas_h}:force_original_aspect_ratio=increase,"
            f"crop={canvas_w}:{canvas_h},setsar=1[bg]"
        )
    else:
        c = hex_to_ffmpeg_color(cfg.bg_color)
        dur_str = "0.1" if single_frame_preview else f"{max(0.2, clip_duration / max(0.25, cfg.speed)):.3f}"
        filters.append(f"color=c={c}:s={canvas_w}x{canvas_h}:d={dur_str}:r=30[bg]")

    # 2. Main video foreground [fg]
    fg_ops: list[str] = []
    if any(v > 0.001 for v in (cfg.crop_left, cfg.crop_right, cfg.crop_top, cfg.crop_bottom)):
        cw = max(0.1, 1.0 - cfg.crop_left - cfg.crop_right)
        ch = max(0.1, 1.0 - cfg.crop_top - cfg.crop_bottom)
        fg_ops.append(f"crop=iw*{cw:.4f}:ih*{ch:.4f}:iw*{cfg.crop_left:.4f}:ih*{cfg.crop_top:.4f}")

    if cfg.flip_horizontal:
        fg_ops.append("hflip")
    if cfg.flip_vertical:
        fg_ops.append("vflip")

    if abs(cfg.contrast - 1.0) > 0.01 or abs(cfg.saturation - 1.0) > 0.01 or abs(cfg.brightness) > 0.01:
        fg_ops.append(f"eq=contrast={cfg.contrast:.2f}:saturation={cfg.saturation:.2f}:brightness={cfg.brightness:.2f}")

    if cfg.effect_preset == "Vignette":
        fg_ops.append("vignette=PI/4")
    elif cfg.effect_preset == "Sharpen":
        fg_ops.append("unsharp=5:5:1.0:5:5:0.0")
    elif cfg.effect_preset == "Zoom nhẹ":
        fg_ops.append("scale=iw*1.08:-2,crop=iw/1.08:ih/1.08")

    box_w = max(64, int(round(canvas_w * cfg.main_size_w / 2) * 2))
    box_h = max(64, int(round(canvas_h * cfg.main_size_h / 2) * 2))
    if cfg.keep_input_aspect:
        fg_ops.append(f"scale={box_w}:{box_h}:force_original_aspect_ratio=decrease")
    else:
        fg_ops.append(f"scale={box_w}:{box_h}")

    if not single_frame_preview and abs(cfg.speed - 1.0) > 0.005:
        fg_ops.append(f"setpts=PTS/{cfg.speed:.4f}")

    fg_ops.append("setsar=1")
    filters.append(f"[0:v]{','.join(fg_ops)}[fg]")

    # 3. Overlay foreground on background
    ox = f"({canvas_w}*{cfg.main_pos_x:.4f}-overlay_w/2)"
    oy = f"({canvas_h}*{cfg.main_pos_y:.4f}-overlay_h/2)"
    filters.append(f"[bg][fg]overlay=x='{ox}':y='{oy}':shortest=1[v0]")
    cur_label = "v0"

    # 4. Logo overlay
    if logo_idx is not None:
        lw = max(24, int(round(canvas_w * cfg.logo_size / 2) * 2))
        alpha_op = f",format=rgba,colorchannelmixer=aa={cfg.logo_opacity:.2f}" if cfg.logo_opacity < 0.99 else ""
        filters.append(f"[{logo_idx}:v]scale={lw}:-2{alpha_op}[logo]")
        lx = int(canvas_w * cfg.logo_x)
        ly = int(canvas_h * cfg.logo_y)
        filters.append(f"[{cur_label}][logo]overlay={lx}:{ly}[vlogo]")
        cur_label = "vlogo"

    # 5. Text overlays (Title, PART, Custom Text)
    font_path = find_system_font(cfg.font_name)
    font_opt = f"fontfile='{escape_filter_path(font_path)}':" if font_path else ""
    draw_ops: list[str] = []

    if cfg.add_title and cfg.enable_subtitle:
        title_str = escape_drawtext(src_path.stem.replace("_", " "))
        t_color = hex_to_ffmpeg_color(cfg.sub_color)
        box_opt = f":box=1:boxcolor={hex_to_ffmpeg_color(cfg.sub_bg_color)}:boxborderw=10" if cfg.sub_bg_on else ""
        border_opt = f":borderw=2:bordercolor={hex_to_ffmpeg_color(cfg.sub_outline_color)}" if cfg.sub_outline_on else ""
        draw_ops.append(
            f"drawtext={font_opt}text='{title_str}':fontsize={cfg.sub_size}:fontcolor={t_color}"
            f":x=(w-text_w)*{cfg.sub_x:.3f}:y=(h-text_h)*{cfg.sub_y:.3f}{box_opt}{border_opt}"
        )

    if cfg.add_part:
        part_str = escape_drawtext(f"PART {part_index}")
        p_color = hex_to_ffmpeg_color(cfg.part_color)
        box_opt = f":box=1:boxcolor={hex_to_ffmpeg_color(cfg.part_bg_color)}:boxborderw=12" if cfg.part_bg_on else ""
        border_opt = f":borderw=2:bordercolor={hex_to_ffmpeg_color(cfg.part_outline_color)}" if cfg.part_outline_on else ""
        draw_ops.append(
            f"drawtext={font_opt}text='{part_str}':fontsize={cfg.part_size}:fontcolor={p_color}"
            f":x=(w-text_w)*{cfg.part_x:.3f}:y=(h-text_h)*{cfg.part_y:.3f}{box_opt}{border_opt}"
        )

    for ct in cfg.custom_texts:
        if ct.text.strip():
            draw_ops.append(
                f"drawtext={font_opt}text='{escape_drawtext(ct.text.strip())}':fontsize={ct.size}"
                f":fontcolor={hex_to_ffmpeg_color(ct.color)}:x=(w-text_w)*{ct.x:.3f}:y=(h-text_h)*{ct.y:.3f}"
            )

    if draw_ops:
        filters.append(f"[{cur_label}]{','.join(draw_ops)}[vout]")
        cur_label = "vout"

    cmd = [FFMPEG_BIN, *inputs, "-filter_complex", ";".join(filters), "-map", f"[{cur_label}]"]

    if single_frame_preview:
        cmd += ["-frames:v", "1", str(out_path)]
        return cmd

    if src_has_audio:
        a_filters: list[str] = []
        atempo = build_atempo_chain(cfg.speed)
        if atempo:
            a_filters.append(atempo)
        if abs(cfg.volume - 1.0) > 0.01:
            a_filters.append(f"volume={cfg.volume:.2f}")
        if a_filters:
            cmd += ["-af", ",".join(a_filters)]
        cmd += ["-map", "0:a?", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]

    encoder = resolve_codec(cfg.codec)
    cmd += [*codec_args(encoder, cfg.quality), "-movflags", "+faststart", str(out_path)]
    return cmd


def process_main_batch(
    cfg: MainToolConfig,
    log: Callable[[str], None],
    on_overall_progress: Callable[[float], None],
    cancel_check: Callable[[], bool],
) -> tuple[int, int]:
    """Run batch render for all videos in cfg.input_dir."""
    videos = list_media_files(cfg.input_dir, VIDEO_EXTENSIONS, recursive=False)
    if not videos:
        raise FileNotFoundError("Không tìm thấy video nào trong thư mục Input.")
    out_root = Path(cfg.output_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    tasks: list[tuple[Path, Path, float, float, int, bool]] = []
    for vid in videos:
        info = probe_video(vid)
        segs = compute_segments(info.duration, cfg)
        stem = sanitize_filename(vid.stem, remove_accents=cfg.remove_accents_in_name)
        target_dir = (out_root / stem) if cfg.one_folder_per_video else out_root
        target_dir.mkdir(parents=True, exist_ok=True)
        for idx, (s, d) in enumerate(segs, start=1):
            suffix = f"_part{idx}" if len(segs) > 1 or cfg.add_part else ""
            out_file = target_dir / f"{stem}{suffix}.mp4"
            tasks.append((vid, out_file, s, d, idx, info.has_audio))

    total = len(tasks)
    done = 0
    failed = 0
    succeeded_sources: set[Path] = set()
    failed_sources: set[Path] = set()

    def _run_one(item: tuple[Path, Path, float, float, int, bool]) -> Path:
        src, dst, s, d, idx, has_a = item
        cmd = build_main_ffmpeg_command(src, dst, cfg, s, d, idx, has_a, single_frame_preview=False)
        run_ffmpeg(cmd, total_duration=d / max(0.25, cfg.speed), cancel_check=cancel_check)
        return src

    with ThreadPoolExecutor(max_workers=max(1, cfg.threads)) as pool:
        futures = {pool.submit(_run_one, t): t for t in tasks}
        for fut in as_completed(futures):
            if cancel_check():
                break
            src_vid = futures[fut][0]
            dst_vid = futures[fut][1]
            try:
                fut.result()
                done += 1
                succeeded_sources.add(src_vid)
                log(f"[OK] {dst_vid.name}")
            except InterruptedError:
                raise
            except Exception as exc:
                failed += 1
                failed_sources.add(src_vid)
                log(f"[ERR] {dst_vid.name}: {exc}")
            on_overall_progress((done + failed) / max(1, total))

    if cfg.delete_source_after and not cancel_check():
        for src in succeeded_sources - failed_sources:
            try:
                os.remove(src)
                log(f"[DEL] Đã xóa file gốc: {src.name}")
            except OSError as exc:
                log(f"[WARN] Không thể xóa {src.name}: {exc}")

    return done, failed


def classify_videos_by_aspect(input_dir: str, output_dir: str, log: Callable[[str], None]) -> tuple[int, int]:
    """Classify videos in input_dir into 9_16, 16_9, and other subfolders."""
    videos = list_media_files(input_dir, VIDEO_EXTENSIONS)
    out_root = Path(output_dir or input_dir)
    moved_9_16 = 0
    moved_16_9 = 0
    for vid in videos:
        info = probe_video(vid)
        ratio = info.width / max(1, info.height)
        if ratio < 0.85:
            bucket = "9_16"
            moved_9_16 += 1
        elif ratio > 1.15:
            bucket = "16_9"
            moved_16_9 += 1
        else:
            bucket = "1_1"
        dest_dir = out_root / bucket
        dest_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(vid, dest_dir / vid.name)
        log(f"{vid.name} ({info.width}x{info.height}) -> {bucket}/")
    return moved_9_16, moved_16_9


def split_videos_into_folders(input_dir: str, folder_count: int, log: Callable[[str], None]) -> int:
    """Distribute videos from input_dir evenly into N numbered subfolders."""
    videos = list_media_files(input_dir, VIDEO_EXTENSIONS)
    n = max(1, folder_count)
    root = Path(input_dir)
    for i, vid in enumerate(videos):
        dest_dir = root / f"folder_{(i % n) + 1}"
        dest_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(vid), str(dest_dir / vid.name))
        log(f"{vid.name} -> {dest_dir.name}/")
    return len(videos)

