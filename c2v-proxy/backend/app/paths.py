from pathlib import Path
import sys


def get_project_root() -> Path:
    """Resolve project root for local dev, PyInstaller, and Docker."""
    # Frozen (PyInstaller): data next to exe, or _MEIPASS for bundled assets
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    here = Path(__file__).resolve().parent.parent
    if (here.parent / "docker").exists():
        return here.parent
    return here


def get_bundle_dir() -> Path:
    """Read-only assets shipped with the app (image tar, catalogs…)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bundled = Path(meipass) / "bundle"
            if bundled.is_dir():
                return bundled
        next_to_exe = Path(sys.executable).resolve().parent / "bundle"
        if next_to_exe.is_dir():
            return next_to_exe
    root = get_project_root()
    return root / "bundle"
