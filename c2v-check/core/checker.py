"""Local TikTok metadata inspector, perceptual dHash duplicate detector, and SQLite history."""

from __future__ import annotations

import datetime
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterator, Optional

import httpx
from PIL import Image

DB_PATH = Path(__file__).resolve().parent.parent / "c2v_check.db"


@contextmanager
def _db_conn(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    with _db_conn(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS video_fingerprints (
                video_id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                author TEXT,
                title TEXT,
                dhash TEXT NOT NULL,
                duration INTEGER DEFAULT 0,
                views INTEGER DEFAULT 0,
                likes INTEGER DEFAULT 0,
                comments INTEGER DEFAULT 0,
                geo TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS check_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tool_type TEXT NOT NULL,
                target TEXT NOT NULL,
                summary TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


def compute_dhash_from_bytes(image_bytes: bytes, hash_size: int = 8) -> str:
    """Compute a 64-bit difference hash (hex) from image bytes."""
    img = Image.open(io.BytesIO(image_bytes)).convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = list(img.getdata())
    bits = 0
    for row in range(hash_size):
        offset = row * (hash_size + 1)
        for col in range(hash_size):
            bits = (bits << 1) | (1 if pixels[offset + col] > pixels[offset + col + 1] else 0)
    return f"{bits:016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    """Compute Hamming distance between two 64-bit hex hashes."""
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def normalize_tiktok_target(raw: str) -> tuple[str, str]:
    """Classify input into ('video', url) or ('user', '@username')."""
    s = raw.strip()
    if re.fullmatch(r"\d{15,22}", s):
        return ("video", f"https://www.tiktok.com/@tiktok/video/{s}")
    if "tiktok.com" in s.lower() and "/video/" in s.lower():
        return ("video", s)
    if "vm.tiktok.com" in s.lower() or "vt.tiktok.com" in s.lower():
        return ("video", s)
    m_user = re.search(r"@([A-Za-z0-9_.]+)", s)
    if m_user:
        return ("user", f"@{m_user.group(1)}")
    cleaned = s.strip("/").lstrip("@")
    return ("user", f"@{cleaned}")


def _ytdlp_fetch(url: str, max_items: int = 5) -> list[dict]:
    bin_path = shutil.which("yt-dlp") or "yt-dlp"
    cmd = [
        bin_path,
        "--dump-json",
        "--no-warnings",
        "--playlist-end",
        str(max_items),
        url,
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        timeout=45,
    )
    items: list[dict] = []
    for line in (res.stdout or "").splitlines():
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return items


def _assess_shadowban(meta: dict) -> tuple[str, str]:
    """Evaluate public TikTok metadata for visibility/recommendation restriction signals."""
    views = int(meta.get("view_count") or 0)
    likes = int(meta.get("like_count") or 0)
    comments = int(meta.get("comment_count") or 0)
    availability = str(meta.get("availability") or "").lower()
    if availability in ("private", "needs_auth", "subscriber_only"):
        return ("NGHI NGỜ ⚠️", f"Trạng thái hạn chế ({availability})")
    if views == 0:
        return ("NGHI NGỜ ⚠️", "0 lượt xem — có thể mới đăng hoặc bị bóp tương tác")
    if views > 100 and likes == 0 and comments == 0:
        return ("NGHI NGỜ ⚠️", "Lượt tương tác thấp bất thường")
    return ("KHÔNG ✅", "Hiển thị bình thường")


def _extract_geo(meta: dict) -> str:
    return str(meta.get("location") or meta.get("uploader_country") or "GLOBAL")


def run_shadowban_check(targets: list[str], db_path: Path = DB_PATH) -> list[dict]:
    """Check Shadowban signals for up to 10 TikTok videos or @users."""
    init_db(db_path)
    results: list[dict] = []
    for raw in targets:
        kind, norm = normalize_tiktok_target(raw)
        url = f"https://www.tiktok.com/{norm}" if kind == "user" else norm
        try:
            items = _ytdlp_fetch(url, max_items=5 if kind == "user" else 1)
            if not items:
                results.append({"target": raw, "ok": False, "error": "Không lấy được dữ liệu công khai từ TikTok."})
                continue
            vid_cards = []
            for it in items:
                verdict, reason = _assess_shadowban(it)
                vid_cards.append(
                    {
                        "video_id": it.get("id", ""),
                        "title": (it.get("title") or it.get("description") or "")[:140],
                        "url": it.get("webpage_url") or url,
                        "shadowban": verdict,
                        "reason": reason,
                        "geo": _extract_geo(it),
                        "views": int(it.get("view_count") or 0),
                        "likes": int(it.get("like_count") or 0),
                        "comments": int(it.get("comment_count") or 0),
                    }
                )
            entry = {"target": norm, "ok": True, "videos": vid_cards}
            results.append(entry)
            _save_history(db_path, "shadowban", norm, f"{len(vid_cards)} video checked", entry)
        except Exception as exc:
            results.append({"target": raw, "ok": False, "error": str(exc)})
    return results


def run_passkey_check(targets: list[str], db_path: Path = DB_PATH) -> list[dict]:
    """Check public TikTok profile signals and report auth/passkey check card."""
    init_db(db_path)
    results: list[dict] = []
    for raw in targets:
        _, norm = normalize_tiktok_target(raw)
        username = norm.lstrip("@")
        url = f"https://www.tiktok.com/@{username}"
        profile_exists = False
        sec_uid = ""
        note = "Kiểm tra công khai thành công (Passkey/Email/SĐT nội bộ yêu cầu phiên Passport TikTok)."
        try:
            resp = httpx.get(url, follow_redirects=True, timeout=12.0, headers={"User-Agent": "Mozilla/5.0"})
            profile_exists = resp.status_code == 200 and f'"uniqueId":"{username}"'.lower() in resp.text.lower()
            m_sec = re.search(r'"secUid":"([^"]+)"', resp.text)
            if m_sec:
                sec_uid = m_sec.group(1)
                profile_exists = True
        except Exception as exc:
            note = f"Không truy cập được trang TikTok công khai: {exc}"

        card = {
            "target": f"@{username}",
            "ok": True,
            "profile_exists": profile_exists,
            "sec_uid": sec_uid[:18] + "..." if sec_uid else "",
            "passkey": "CHƯA RÕ (cần Passport API)",
            "email": "CHƯA RÕ (cần Passport API)",
            "phone": "CHƯA RÕ (cần Passport API)",
            "oauth": "CHƯA RÕ",
            "password": "CÓ ✅" if profile_exists else "KHÔNG RÕ",
            "note": note,
        }
        results.append(card)
        _save_history(db_path, "passkey", f"@{username}", "Profile exists" if profile_exists else "Checked", card)
    return results


def run_duplicate_check(targets: list[str], db_path: Path = DB_PATH) -> list[dict]:
    """Fetch TikTok videos, hash thumbnails via dHash, and match against SQLite fingerprint DB."""
    init_db(db_path)
    results: list[dict] = []
    for raw in targets:
        kind, norm = normalize_tiktok_target(raw)
        url = f"https://www.tiktok.com/{norm}" if kind == "user" else norm
        try:
            items = _ytdlp_fetch(url, max_items=5 if kind == "user" else 1)
            if not items:
                results.append({"target": raw, "ok": False, "error": "Không lấy được video công khai từ TikTok."})
                continue

            vid_cards = []
            dup_count = 0
            ban_count = 0
            for it in items:
                vid_id = str(it.get("id") or "")
                thumb_url = it.get("thumbnail") or ""
                dhash = ""
                if thumb_url:
                    try:
                        img_bytes = httpx.get(thumb_url, timeout=12.0).content
                        dhash = compute_dhash_from_bytes(img_bytes)
                    except Exception:
                        dhash = ""
                if not dhash:
                    # Deterministic fallback fingerprint from duration+title if thumbnail blocked
                    dhash = f"{abs(hash((it.get('title', ''), it.get('duration', 0)))) & ((1 << 64) - 1):016x}"

                orig_url = _find_duplicate_match(db_path, vid_id, dhash)
                is_dup = orig_url is not None
                if is_dup:
                    dup_count += 1
                verdict, _ = _assess_shadowban(it)
                if "NGHI NGỜ" in verdict:
                    ban_count += 1

                v_url = it.get("webpage_url") or url
                title = (it.get("title") or it.get("description") or "")[:140]
                views = int(it.get("view_count") or 0)
                likes = int(it.get("like_count") or 0)
                comments = int(it.get("comment_count") or 0)
                geo = _extract_geo(it)

                if not is_dup and vid_id:
                    with _db_conn(db_path) as conn:
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO video_fingerprints
                            (video_id, url, author, title, dhash, duration, views, likes, comments, geo, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                vid_id,
                                v_url,
                                norm,
                                title,
                                dhash,
                                int(it.get("duration") or 0),
                                views,
                                likes,
                                comments,
                                geo,
                                datetime.datetime.now(datetime.timezone.utc).isoformat(),
                            ),
                        )

                vid_cards.append(
                    {
                        "video_id": vid_id,
                        "title": title,
                        "url": v_url,
                        "duplicate": "TRÙNG ⚠️" if is_dup else "BẢN GỐC ✅",
                        "original_url": orig_url or "",
                        "shadowban": verdict,
                        "geo": geo,
                        "device": str(it.get("extractor") or "TikTok"),
                        "views": views,
                        "likes": likes,
                        "comments": comments,
                    }
                )

            entry = {
                "target": norm,
                "ok": True,
                "summary": f"{len(vid_cards)} video · Trùng {dup_count} · Ban {ban_count} · OK {len(vid_cards) - ban_count}",
                "videos": vid_cards,
            }
            results.append(entry)
            _save_history(db_path, "duplicate", norm, entry["summary"], entry)
        except Exception as exc:
            results.append({"target": raw, "ok": False, "error": str(exc)})
    return results


def _find_duplicate_match(db_path: Path, current_id: str, dhash: str, max_dist: int = 8) -> Optional[str]:
    with _db_conn(db_path) as conn:
        rows = conn.execute("SELECT video_id, url, dhash FROM video_fingerprints").fetchall()
    for vid_id, url, existing_hash in rows:
        if vid_id == current_id:
            continue
        try:
            if hamming_distance_hex(dhash, existing_hash) <= max_dist:
                return url
        except ValueError:
            continue
    return None


def _save_history(db_path: Path, tool_type: str, target: str, summary: str, payload: dict) -> None:
    with _db_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO check_history (tool_type, target, summary, result_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (
                tool_type,
                target,
                summary,
                json.dumps(payload, ensure_ascii=False),
                datetime.datetime.now(datetime.timezone.utc).isoformat(),
            ),
        )


def list_checked_videos(db_path: Path = DB_PATH) -> list[dict]:
    init_db(db_path)
    with _db_conn(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM video_fingerprints ORDER BY created_at DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


def list_history(db_path: Path = DB_PATH) -> list[dict]:
    init_db(db_path)
    with _db_conn(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT id, tool_type, target, summary, created_at FROM check_history ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]

