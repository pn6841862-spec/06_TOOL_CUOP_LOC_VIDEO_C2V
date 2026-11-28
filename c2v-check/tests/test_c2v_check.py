"""Tests for C2V CHECK perceptual hash, SQLite history, and FastAPI endpoints."""

from __future__ import annotations

import io
import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import app
from core.checker import compute_dhash_from_bytes, hamming_distance_hex, init_db, normalize_tiktok_target


def test_normalize_and_dhash() -> None:
    assert normalize_tiktok_target("@c2v_mmo04") == ("user", "@c2v_mmo04")
    assert normalize_tiktok_target("https://www.tiktok.com/@a/video/123456")[0] == "video"

    img1 = Image.new("RGB", (64, 64), "black")
    draw1 = ImageDraw.Draw(img1)
    draw1.rectangle([10, 10, 50, 50], fill="white")
    b1 = io.BytesIO()
    img1.save(b1, format="PNG")

    img2 = Image.new("RGB", (64, 64), "black")
    draw2 = ImageDraw.Draw(img2)
    draw2.rectangle([11, 10, 50, 50], fill="white")
    b2 = io.BytesIO()
    img2.save(b2, format="PNG")

    h1 = compute_dhash_from_bytes(b1.getvalue())
    h2 = compute_dhash_from_bytes(b2.getvalue())
    assert hamming_distance_hex(h1, h2) <= 4


def test_fastapi_routes(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "test_check.db"
    init_db(db)
    monkeypatch.setattr("app.init_db", lambda: init_db(db))
    monkeypatch.setattr("app.list_checked_videos", lambda: [])
    monkeypatch.setattr("app.list_history", lambda: [])

    client = TestClient(app)
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "Check Shadowban" in r_home.text
    assert client.get("/api/checked").json() == {"items": []}
    assert client.get("/api/history").json() == {"items": []}

