"""Load icon.ico cạnh phần mềm."""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt5.QtGui import QIcon


def app_root_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # Dev: repo root (desktop/ → parent)
    return Path(__file__).resolve().parent.parent


def app_icon_path() -> str | None:
    icon = app_root_dir() / "icon.ico"
    return str(icon) if icon.is_file() else None


def apply_window_icon(widget) -> None:
    path = app_icon_path()
    if path:
        widget.setWindowIcon(QIcon(path))
