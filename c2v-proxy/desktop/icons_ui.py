"""Provider badges + cờ quốc gia (ảnh thật, không dựa emoji — Windows hay hiện AF)."""

from __future__ import annotations

import urllib.request
from pathlib import Path

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPixmap, QPolygonF

from app.vpn_credentials import (
    VPN_PROVIDER_EXPRESS,
    VPN_PROVIDER_NORD,
    VPN_PROVIDER_PIA,
    VPN_PROVIDER_SURFSHARK,
)

PROVIDER_META = {
    VPN_PROVIDER_NORD: {"label": "NordVPN", "color": "#4687FF", "letter": "N"},
    VPN_PROVIDER_SURFSHARK: {"label": "Surfshark", "color": "#1ECDB2", "letter": "S"},
    VPN_PROVIDER_PIA: {"label": "PIA", "color": "#4CAF50", "letter": "P"},
    VPN_PROVIDER_EXPRESS: {"label": "ExpressVPN", "color": "#DA291C", "letter": "E"},
}

FLAG_CODE = {
    "uk": "gb",
    "en": "gb",
}

_FLAGS_DIR = Path(__file__).resolve().parent / "assets" / "flags"
_flag_cache: dict[str, QIcon] = {}


def _flags_dir() -> Path:
    _FLAGS_DIR.mkdir(parents=True, exist_ok=True)
    return _FLAGS_DIR


def normalize_flag_cc(country_code: str) -> str:
    raw = (country_code or "").lower().strip()
    if len(raw) != 2 or not raw.isalpha():
        return ""
    return FLAG_CODE.get(raw, raw)


def _rounded_badge(color: str, letter: str, size: int = 28) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(0, 0, size, size, 7, 7)
    p.setPen(QColor("#ffffff"))
    font = QFont("Segoe UI", max(9, size // 2 - 2))
    font.setBold(True)
    p.setFont(font)
    p.drawText(pm.rect(), Qt.AlignCenter, letter)
    p.end()
    return pm


def provider_icon(provider_id: str, size: int = 28) -> QIcon:
    meta = PROVIDER_META.get(provider_id)
    if not meta:
        return QIcon(_rounded_badge("#64748b", "?", size))
    return QIcon(_rounded_badge(meta["color"], meta["letter"], size))


def provider_chip_text(provider_id: str) -> str:
    return PROVIDER_META.get(provider_id, {}).get("label", provider_id)


def nav_action_icon(kind: str, size: int = 22) -> QIcon:
    """Icon màu sidebar: create / start / stop / copy / delete."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    m = size * 0.12

    if kind == "create":
        p.setBrush(QColor("#facc15"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(int(m), int(m), int(size - 2 * m), int(size - 2 * m))
        pen = p.pen()
        pen.setColor(QColor("#000000"))
        pen.setWidthF(max(2.0, size * 0.12))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        cx = cy = size / 2
        arm = size * 0.22
        p.drawLine(int(cx - arm), int(cy), int(cx + arm), int(cy))
        p.drawLine(int(cx), int(cy - arm), int(cx), int(cy + arm))

    elif kind == "start":
        p.setBrush(QColor("#22c55e"))
        p.setPen(Qt.NoPen)
        tri = QPolygonF(
            [
                QPointF(size * 0.30, size * 0.18),
                QPointF(size * 0.30, size * 0.82),
                QPointF(size * 0.82, size * 0.50),
            ]
        )
        p.drawPolygon(tri)

    elif kind == "stop":
        p.setBrush(QColor("#ef4444"))
        p.setPen(Qt.NoPen)
        pad = size * 0.22
        p.drawRoundedRect(
            int(pad), int(pad), int(size - 2 * pad), int(size - 2 * pad), 3, 3
        )

    elif kind == "copy":
        p.setBrush(QColor("#7dd3fc"))
        p.setPen(QColor("#38bdf8"))
        p.drawRoundedRect(
            int(size * 0.28), int(size * 0.12), int(size * 0.52), int(size * 0.62), 3, 3
        )
        p.setBrush(QColor("#0ea5e9"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(
            int(size * 0.16), int(size * 0.28), int(size * 0.52), int(size * 0.62), 3, 3
        )

    elif kind == "delete":
        p.setBrush(QColor("#fb923c"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(
            int(size * 0.22), int(size * 0.18), int(size * 0.56), int(size * 0.12), 2, 2
        )
        p.drawRoundedRect(
            int(size * 0.28), int(size * 0.32), int(size * 0.44), int(size * 0.50), 3, 3
        )
        pen = p.pen()
        pen.setColor(QColor("#0a0a0a"))
        pen.setWidthF(max(1.5, size * 0.07))
        p.setPen(pen)
        for x in (0.40, 0.50, 0.60):
            p.drawLine(int(size * x), int(size * 0.40), int(size * x), int(size * 0.72))

    elif kind == "check":
        # chấm IP / globe đơn giản
        p.setBrush(QColor("#3b82f6"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(int(m), int(m), int(size - 2 * m), int(size - 2 * m))
        p.setBrush(QColor("#eff6ff"))
        p.drawEllipse(
            int(size * 0.28), int(size * 0.28), int(size * 0.44), int(size * 0.44)
        )
        pen = p.pen()
        pen.setColor(QColor("#1d4ed8"))
        pen.setWidthF(max(1.5, size * 0.08))
        p.setPen(pen)
        p.drawLine(int(size * 0.22), int(size * 0.50), int(size * 0.78), int(size * 0.50))
        p.drawLine(int(size * 0.50), int(size * 0.22), int(size * 0.50), int(size * 0.78))

    elif kind == "docs":
        # cuốn sách / tài liệu
        p.setBrush(QColor("#a78bfa"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(
            int(size * 0.22), int(size * 0.14), int(size * 0.56), int(size * 0.72), 3, 3
        )
        p.setBrush(QColor("#fafafa"))
        for y in (0.32, 0.46, 0.60):
            p.drawRoundedRect(
                int(size * 0.32), int(size * y), int(size * 0.36), int(size * 0.06), 1, 1
            )

    elif kind == "docker":
        # khối container + dấu tick
        p.setBrush(QColor("#38bdf8"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(
            int(size * 0.18), int(size * 0.28), int(size * 0.64), int(size * 0.48), 4, 4
        )
        p.setBrush(QColor("#0ea5e9"))
        for i, x in enumerate((0.26, 0.42, 0.58)):
            p.drawRoundedRect(
                int(size * x), int(size * 0.16), int(size * 0.14), int(size * 0.16), 2, 2
            )
        pen = p.pen()
        pen.setColor(QColor("#0a0a0a"))
        pen.setWidthF(max(1.8, size * 0.09))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawLine(
            int(size * 0.34), int(size * 0.52),
            int(size * 0.44), int(size * 0.62),
        )
        p.drawLine(
            int(size * 0.44), int(size * 0.62),
            int(size * 0.66), int(size * 0.40),
        )

    else:
        p.setBrush(QColor("#94a3b8"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(int(m), int(m), int(size - 2 * m), int(size - 2 * m))

    p.end()
    return QIcon(pm)


def _fallback_flag_pixmap(cc: str, size: int = 22) -> QPixmap:
    """Ô màu + mã ISO khi chưa tải được ảnh cờ."""
    w, h = size + 6, size
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    # palette ổn định theo hash mã nước
    hue = (sum(ord(c) for c in cc) * 37) % 360
    p.setBrush(QColor.fromHsv(hue, 140, 180))
    p.setPen(QColor("#94a3b8"))
    p.drawRoundedRect(0, 0, w - 1, h - 1, 3, 3)
    p.setPen(QColor("#ffffff"))
    font = QFont("Segoe UI", max(7, size // 3))
    font.setBold(True)
    p.setFont(font)
    p.drawText(pm.rect(), Qt.AlignCenter, cc.upper())
    p.end()
    return pm


def _download_flag(cc: str) -> Path | None:
    dest = _flags_dir() / f"{cc}.png"
    if dest.is_file() and dest.stat().st_size > 50:
        return dest
    url = f"https://flagcdn.com/w40/{cc}.png"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "C2VProxy/1.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = resp.read()
        if data:
            dest.write_bytes(data)
            return dest
    except Exception:
        return None
    return None


def flag_icon(country_code: str, size: int = 22) -> QIcon:
    cc = normalize_flag_cc(country_code)
    if not cc:
        return QIcon(_fallback_flag_pixmap("??", size))

    key = f"{cc}:{size}"
    if key in _flag_cache:
        return _flag_cache[key]

    path = _download_flag(cc)
    if path and path.is_file():
        pm = QPixmap(str(path))
        if not pm.isNull():
            # tỷ lệ cờ ~ 4:3
            scaled = pm.scaled(
                size + 8,
                size,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            icon = QIcon(scaled)
            _flag_cache[key] = icon
            return icon

    icon = QIcon(_fallback_flag_pixmap(cc, size))
    _flag_cache[key] = icon
    return icon


def country_list_label(country_code: str, country_name: str, count: int) -> str:
    """Chỉ tên nước — cờ dùng icon ảnh, không gắn emoji (tránh hiện AF AF)."""
    return f"{country_name}   ({count})"


def ensure_flags_cached(country_codes: list[str], workers: int = 12) -> None:
    """Tải song song ảnh cờ còn thiếu (không block từng cái)."""
    from concurrent.futures import ThreadPoolExecutor

    need: list[str] = []
    for code in country_codes:
        cc = normalize_flag_cc(code)
        if not cc:
            continue
        dest = _flags_dir() / f"{cc}.png"
        if not dest.is_file() or dest.stat().st_size < 50:
            need.append(cc)
    if not need:
        return
    # unique
    need = list(dict.fromkeys(need))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(_download_flag, need))


def prefetch_flags(country_codes: list[str]) -> None:
    ensure_flags_cached(country_codes)

