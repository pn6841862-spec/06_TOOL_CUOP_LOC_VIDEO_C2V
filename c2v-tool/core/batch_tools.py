"""FFmpeg batch engines for Tabs 2-7: Merge, Fast Cut, Duet, Audio, Scene Cut, and Old Merge."""

from __future__ import annotations

import os
import random
import re
import subprocess
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Optional

from .ffmpeg_utils import (
    AUDIO_EXTENSIONS,
    FFMPEG_BIN,
    VIDEO_EXTENSIONS,
    build_atempo_chain,
    codec_args,
    list_media_files,
    probe_video,
    resolve_codec,
    run_ffmpeg,
    sanitize_filename,
)


def _normalize_clip_cmd(
    src: Path,
    dst: Path,
    w: int,
    h: int,
    encoder: str,
    speed: float = 1.0,
) -> list[str]:
    info = probe_video(src)
    vf = (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps=30"
    )
    if abs(speed - 1.0) > 0.005:
        vf = f"{vf},setpts=PTS/{speed:.4f}"
    cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-vf", vf]
    if info.has_audio:
        atempo = build_atempo_chain(speed)
        if atempo:
            cmd += ["-af", atempo]
        cmd += ["-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", "-shortest", "-c:a", "aac"]
    cmd += [*codec_args(encoder), str(dst)]
    return cmd


def run_smart_merge(
    videos: list[Path],
    output_dir: Path,
    group_size: int,
    width: int,
    height: int,
    codec_choice: str,
    hook_dir: Optional[Path],
    hook_per_video: bool,
    log: Callable[[str], None],
    on_progress: Callable[[float], None],
    cancel_check: Callable[[], bool],
) -> int:
    """Merge videos in groups of N with optional random hook clips."""
    if not videos:
        raise ValueError("Danh sách video đang trống.")
    output_dir.mkdir(parents=True, exist_ok=True)
    encoder = resolve_codec(codec_choice)
    hooks = list_media_files(hook_dir, VIDEO_EXTENSIONS) if hook_dir and hook_dir.is_dir() else []

    groups: list[list[Path]] = [
        videos[i : i + max(1, group_size)] for i in range(0, len(videos), max(1, group_size))
    ]
    created = 0
    with tempfile.TemporaryDirectory(prefix="c2v_merge_") as tmp_str:
        tmp_dir = Path(tmp_str)
        for g_idx, grp in enumerate(groups, start=1):
            if cancel_check():
                break
            sequence: list[Path] = []
            if hooks:
                if hook_per_video:
                    for item in grp:
                        sequence.append(random.choice(hooks))
                        sequence.append(item)
                else:
                    sequence.append(random.choice(hooks))
                    sequence.extend(grp)
            else:
                sequence = list(grp)

            norm_files: list[Path] = []
            for c_idx, clip in enumerate(sequence):
                if cancel_check():
                    break
                norm = tmp_dir / f"g{g_idx}_c{c_idx}.mp4"
                run_ffmpeg(_normalize_clip_cmd(clip, norm, width, height, encoder), cancel_check=cancel_check)
                norm_files.append(norm)

            concat_txt = tmp_dir / f"concat_{g_idx}.txt"
            concat_txt.write_text(
                "\n".join(f"file '{p.as_posix()}'" for p in norm_files),
                encoding="utf-8",
            )
            out_file = output_dir / f"merged_group_{g_idx:03d}.mp4"
            run_ffmpeg(
                [
                    FFMPEG_BIN,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_txt),
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(out_file),
                ],
                cancel_check=cancel_check,
            )
            created += 1
            log(f"[OK] Đã ghép {out_file.name} ({len(sequence)} clip)")
            on_progress(g_idx / len(groups))
    return created


def run_fast_cut(
    input_dir: Path,
    output_dir: Path,
    mode: str,
    seg_duration: float,
    num_segments: int,
    threads: int,
    codec_choice: str,
    one_folder_per_video: bool,
    skip_scale_if_9_16: bool,
    speed: float,
    delete_source: bool,
    log: Callable[[str], None],
    on_progress: Callable[[float], None],
    cancel_check: Callable[[], bool],
) -> tuple[int, int]:
    """Split videos into fast segments according to mode."""
    videos = list_media_files(input_dir, VIDEO_EXTENSIONS)
    if not videos:
        raise FileNotFoundError("Không tìm thấy video trong thư mục nguồn.")
    output_dir.mkdir(parents=True, exist_ok=True)
    encoder = resolve_codec(codec_choice)

    jobs: list[tuple[Path, Path, float, float, bool, bool]] = []
    for vid in videos:
        info = probe_video(vid)
        step = seg_duration * 2.0 if "xen kẽ" in mode.lower() else seg_duration
        starts: list[float] = []
        if "ngẫu nhiên" in mode.lower():
            max_start = max(0.0, info.duration - seg_duration)
            starts = sorted(random.uniform(0.0, max_start) for _ in range(max(1, num_segments)))
        else:
            cursor = 0.0
            while len(starts) < max(1, num_segments) and cursor + 0.5 < info.duration:
                starts.append(cursor)
                cursor += step

        is_9_16 = abs((info.width / max(1, info.height)) - (9 / 16)) < 0.08
        should_scale = not (skip_scale_if_9_16 and is_9_16)
        dest_dir = (output_dir / sanitize_filename(vid.stem)) if one_folder_per_video else output_dir
        dest_dir.mkdir(parents=True, exist_ok=True)

        for idx, st in enumerate(starts, start=1):
            dur = min(seg_duration, max(0.3, info.duration - st))
            jobs.append((vid, dest_dir / f"{vid.stem}_cut_{idx:02d}.mp4", st, dur, should_scale, info.has_audio))

    done = 0
    failed = 0
    succeeded_srcs: set[Path] = set()
    failed_srcs: set[Path] = set()

    def _run(job: tuple[Path, Path, float, float, bool, bool]) -> Path:
        src, dst, st, dur, do_scale, has_audio = job
        vf_parts: list[str] = []
        if do_scale:
            vf_parts.append("scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2:black")
        if abs(speed - 1.0) > 0.005:
            vf_parts.append(f"setpts=PTS/{speed:.4f}")
        vf_parts.append("setsar=1")
        cmd = [FFMPEG_BIN, "-y", "-ss", f"{st:.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-vf", ",".join(vf_parts)]
        if has_audio:
            atempo = build_atempo_chain(speed)
            if atempo:
                cmd += ["-af", atempo]
            cmd += ["-c:a", "aac", "-b:a", "160k"]
        else:
            cmd += ["-an"]
        cmd += [*codec_args(encoder), "-movflags", "+faststart", str(dst)]
        run_ffmpeg(cmd, cancel_check=cancel_check)
        return src

    with ThreadPoolExecutor(max_workers=max(1, threads)) as pool:
        futs = {pool.submit(_run, j): j for j in jobs}
        for fut in as_completed(futs):
            if cancel_check():
                break
            src, dst = futs[fut][0], futs[fut][1]
            try:
                fut.result()
                done += 1
                succeeded_srcs.add(src)
                log(f"[OK] {dst.name}")
            except InterruptedError:
                raise
            except Exception as exc:
                failed += 1
                failed_srcs.add(src)
                log(f"[ERR] {dst.name}: {exc}")
            on_progress((done + failed) / max(1, len(jobs)))

    if delete_source and not cancel_check():
        for s in succeeded_srcs - failed_srcs:
            try:
                os.remove(s)
                log(f"[DEL] Đã xóa video gốc: {s.name}")
            except OSError:
                pass
    return done, failed


def run_duet_batch(
    main_videos: list[Path],
    sub_videos: list[Path],
    output_dir: Path,
    layout: str,
    speed: float,
    main_vol: float,
    sub_vol: float,
    codec_choice: str,
    threads: int,
    delete_main: bool,
    log: Callable[[str], None],
    on_progress: Callable[[float], None],
    cancel_check: Callable[[], bool],
) -> tuple[int, int]:
    """Compose side-by-side or stacked duet videos from two folders."""
    if not main_videos or not sub_videos:
        raise ValueError("Cần chọn đủ thư mục Video Chính và Video Phụ.")
    output_dir.mkdir(parents=True, exist_ok=True)
    encoder = resolve_codec(codec_choice)

    pairs = [(m, sub_videos[i % len(sub_videos)]) for i, m in enumerate(main_videos)]
    done = 0
    failed = 0

    def _run_pair(idx_pair: tuple[int, tuple[Path, Path]]) -> Path:
        _, (m_vid, s_vid) = idx_pair
        m_info = probe_video(m_vid)
        s_info = probe_video(s_vid)
        if layout == "Trên - Dưới":
            cell_w, cell_h = 720, 640
            stack = "vstack=inputs=2"
        else:
            cell_w, cell_h = 540, 960
            stack = "hstack=inputs=2"

        spd = f",setpts=PTS/{speed:.4f}" if abs(speed - 1.0) > 0.005 else ""
        fc_parts = [
            f"[0:v]scale={cell_w}:{cell_h}:force_original_aspect_ratio=decrease,pad={cell_w}:{cell_h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1{spd}[v0]",
            f"[1:v]scale={cell_w}:{cell_h}:force_original_aspect_ratio=decrease,pad={cell_w}:{cell_h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1{spd}[v1]",
            f"[v0][v1]{stack}[vout]",
        ]
        cmd = [FFMPEG_BIN, "-y", "-i", str(m_vid), "-i", str(s_vid)]
        atempo = build_atempo_chain(speed)
        a_map = []
        if m_info.has_audio and s_info.has_audio:
            t_op = f",{atempo}" if atempo else ""
            fc_parts.append(f"[0:a]volume={main_vol:.2f}{t_op}[a0]")
            fc_parts.append(f"[1:a]volume={sub_vol:.2f}{t_op}[a1]")
            fc_parts.append("[a0][a1]amix=inputs=2:duration=shortest:dropout_transition=0[aout]")
            a_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
        elif m_info.has_audio:
            t_op = f",{atempo}" if atempo else ""
            fc_parts.append(f"[0:a]volume={main_vol:.2f}{t_op}[aout]")
            a_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
        elif s_info.has_audio:
            t_op = f",{atempo}" if atempo else ""
            fc_parts.append(f"[1:a]volume={sub_vol:.2f}{t_op}[aout]")
            a_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]

        out_path = output_dir / f"{m_vid.stem}_duet.mp4"
        cmd += ["-filter_complex", ";".join(fc_parts), "-map", "[vout]", *a_map, *codec_args(encoder), "-shortest", str(out_path)]
        run_ffmpeg(cmd, cancel_check=cancel_check)
        return m_vid

    with ThreadPoolExecutor(max_workers=max(1, threads)) as pool:
        futs = {pool.submit(_run_pair, (i, p)): p for i, p in enumerate(pairs)}
        for fut in as_completed(futs):
            if cancel_check():
                break
            m_vid = futs[fut][0]
            try:
                fut.result()
                done += 1
                log(f"[OK] {m_vid.stem}_duet.mp4")
                if delete_main:
                    try:
                        os.remove(m_vid)
                    except OSError:
                        pass
            except InterruptedError:
                raise
            except Exception as exc:
                failed += 1
                log(f"[ERR] {m_vid.name}: {exc}")
            on_progress((done + failed) / max(1, len(pairs)))
    return done, failed


def extract_audio_batch(
    video_dir: Path,
    output_dir: Path,
    log: Callable[[str], None],
    on_progress: Callable[[float], None],
    cancel_check: Callable[[], bool],
) -> int:
    """Extract MP3 audio tracks from all videos in video_dir."""
    videos = list_media_files(video_dir, VIDEO_EXTENSIONS)
    if not videos:
        raise FileNotFoundError("Không có video trong thư mục.")
    output_dir.mkdir(parents=True, exist_ok=True)
    done = 0
    for i, vid in enumerate(videos, start=1):
        if cancel_check():
            break
        out_mp3 = output_dir / f"{vid.stem}.mp3"
        run_ffmpeg(
            [FFMPEG_BIN, "-y", "-i", str(vid), "-vn", "-c:a", "libmp3lame", "-q:a", "2", str(out_mp3)],
            cancel_check=cancel_check,
        )
        done += 1
        log(f"[OK] Tách audio: {out_mp3.name}")
        on_progress(i / len(videos))
    return done


def merge_audio_video_batch(
    audio_files: list[Path],
    video_files: list[Path],
    output_dir: Path,
    randomize: bool,
    mute_original: bool,
    audio_speed: float,
    audio_vol: float,
    orig_vol: float,
    codec_choice: str,
    threads: int,
    delete_audio: bool,
    delete_video: bool,
    log: Callable[[str], None],
    on_progress: Callable[[float], None],
    cancel_check: Callable[[], bool],
) -> tuple[int, int]:
    """Merge audio files into videos sequentially or randomly."""
    if not audio_files or not video_files:
        raise ValueError("Cần chọn đủ thư mục Audio và Video.")
    output_dir.mkdir(parents=True, exist_ok=True)
    encoder = resolve_codec(codec_choice)

    jobs: list[tuple[Path, Path]] = []
    for i, vid in enumerate(video_files):
        aud = random.choice(audio_files) if randomize else audio_files[i % len(audio_files)]
        jobs.append((vid, aud))

    done = 0
    failed = 0

    def _run_one(pair: tuple[Path, Path]) -> tuple[Path, Path]:
        vid, aud = pair
        info = probe_video(vid)
        out_path = output_dir / f"{vid.stem}_audio.mp4"
        atempo = build_atempo_chain(audio_speed)
        a_new_ops = [f"volume={audio_vol:.2f}"]
        if atempo:
            a_new_ops.insert(0, atempo)

        if mute_original or not info.has_audio:
            fc = f"[1:a]{','.join(a_new_ops)}[aout]"
        else:
            fc = (
                f"[0:a]volume={orig_vol:.2f}[a0];"
                f"[1:a]{','.join(a_new_ops)}[a1];"
                f"[a0][a1]amix=inputs=2:duration=first:dropout_transition=0[aout]"
            )
        cmd = [
            FFMPEG_BIN,
            "-y",
            "-i",
            str(vid),
            "-stream_loop",
            "-1",
            "-i",
            str(aud),
            "-filter_complex",
            fc,
            "-map",
            "0:v",
            "-map",
            "[aout]",
            *codec_args(encoder),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(out_path),
        ]
        run_ffmpeg(cmd, cancel_check=cancel_check)
        return vid, aud

    with ThreadPoolExecutor(max_workers=max(1, threads)) as pool:
        futs = {pool.submit(_run_one, j): j for j in jobs}
        for fut in as_completed(futs):
            if cancel_check():
                break
            vid, aud = futs[fut]
            try:
                fut.result()
                done += 1
                log(f"[OK] {vid.stem}_audio.mp4 (nhạc: {aud.name})")
                if delete_video:
                    try:
                        os.remove(vid)
                    except OSError:
                        pass
                if delete_audio:
                    try:
                        os.remove(aud)
                    except OSError:
                        pass
            except InterruptedError:
                raise
            except Exception as exc:
                failed += 1
                log(f"[ERR] {vid.name}: {exc}")
            on_progress((done + failed) / max(1, len(jobs)))
    return done, failed


def detect_scene_cuts(video_path: Path, threshold: float = 0.35, min_len: float = 2.0) -> list[tuple[float, float]]:
    """Detect scene cut timestamps using FFmpeg scdet filter."""
    info = probe_video(video_path)
    cmd = [
        FFMPEG_BIN,
        "-i",
        str(video_path),
        "-vf",
        f"scdet=threshold={threshold * 100.0:.1f}",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        timeout=180,
    )
    cuts = [0.0]
    time_re = re.compile(r"lavfi\.scd\.time:\s*(\d+(?:\.\d+)?)")
    for m in time_re.finditer(res.stderr or ""):
        t = float(m.group(1))
        if t - cuts[-1] >= min_len and info.duration - t >= min_len:
            cuts.append(t)
    cuts.append(info.duration)
    return [(cuts[i], cuts[i + 1] - cuts[i]) for i in range(len(cuts) - 1) if cuts[i + 1] - cuts[i] >= 0.5]


def run_scene_cut_batch(
    input_dir: Path,
    output_dir: Path,
    threshold: float,
    min_len: float,
    max_len: float,
    scale_9_16: bool,
    codec_choice: str,
    log: Callable[[str], None],
    on_progress: Callable[[float], None],
    cancel_check: Callable[[], bool],
) -> int:
    """Split videos by detected scene transitions."""
    videos = list_media_files(input_dir, VIDEO_EXTENSIONS)
    if not videos:
        raise FileNotFoundError("Không tìm thấy video trong thư mục nguồn.")
    output_dir.mkdir(parents=True, exist_ok=True)
    encoder = resolve_codec(codec_choice)
    created = 0

    for v_idx, vid in enumerate(videos, start=1):
        if cancel_check():
            break
        log(f"Đang quét chuyển cảnh: {vid.name}...")
        scenes = detect_scene_cuts(vid, threshold=threshold, min_len=min_len)
        vid_out_dir = output_dir / sanitize_filename(vid.stem)
        vid_out_dir.mkdir(parents=True, exist_ok=True)
        for s_idx, (st, dur) in enumerate(scenes, start=1):
            if cancel_check():
                break
            clip_dur = min(dur, max_len) if max_len > 0 else dur
            dst = vid_out_dir / f"{vid.stem}_scene_{s_idx:03d}.mp4"
            cmd = [FFMPEG_BIN, "-y", "-ss", f"{st:.3f}", "-t", f"{clip_dur:.3f}", "-i", str(vid)]
            if scale_9_16:
                cmd += [
                    "-vf",
                    "scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
                ]
            cmd += [*codec_args(encoder), "-c:a", "aac", "-movflags", "+faststart", str(dst)]
            run_ffmpeg(cmd, cancel_check=cancel_check)
            created += 1
            log(f"[OK] {dst.name} ({clip_dur:.1f}s)")
        on_progress(v_idx / len(videos))
    return created


def random_rename_files(videos: list[Path]) -> list[Path]:
    """Randomly rename video files in place to random 8-char tokens."""
    renamed: list[Path] = []
    for vid in videos:
        new_path = vid.with_name(f"{uuid.uuid4().hex[:8]}{vid.suffix.lower()}")
        vid.rename(new_path)
        renamed.append(new_path)
    return renamed


def generate_thumbnail(video_path: Path, thumb_path: Path) -> Path:
    """Extract a thumbnail JPG from a video."""
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    if not thumb_path.exists():
        run_ffmpeg(
            [
                FFMPEG_BIN,
                "-y",
                "-ss",
                "0.5",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-vf",
                "scale=180:-2",
                str(thumb_path),
            ]
        )
    return thumb_path

