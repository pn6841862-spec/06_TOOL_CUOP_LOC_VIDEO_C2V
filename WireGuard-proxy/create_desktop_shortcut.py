"""Script to create or update Desktop and Start Menu shortcut for WireGuard Proxy."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST_EXE = ROOT / "dist" / "WireGuardProxy" / "WireGuardProxy.exe"

if DIST_EXE.is_file():
    TARGET_PATH = DIST_EXE
    ARGUMENTS = ""
    WORK_DIR = DIST_EXE.parent
    ICON_PATH = DIST_EXE
else:
    PYTHONW = Path(sys.executable).parent / "pythonw.exe"
    if not PYTHONW.is_file():
        PYTHONW = Path(sys.executable)
    TARGET_PATH = PYTHONW
    ARGUMENTS = f'"{ROOT / "gui_app.py"}"'
    WORK_DIR = ROOT
    ICON_PATH = ROOT / "assets" / "app.ico"


def create_shortcut():
    import winreg

    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        )
        desktop_val, _ = winreg.QueryValueEx(key, "Desktop")
        desktop_dir = Path(os.path.expandvars(desktop_val))
    except Exception:
        desktop_dir = Path.home() / "Desktop"

    shortcut_path = desktop_dir / "WireGuard Proxy.lnk"

    ps_script = f"""
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut('{str(shortcut_path)}')
$s.TargetPath = '{str(TARGET_PATH)}'
$s.Arguments = '{ARGUMENTS}'
$s.WorkingDirectory = '{str(WORK_DIR)}'
$s.IconLocation = '{str(ICON_PATH)},0'
$s.Description = 'WireGuard Proxy Pool Desktop Manager'
$s.Save()
"""
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True)
    print(f"[OK] Đã tạo shortcut tại Desktop: {shortcut_path}")
    print(f"      Trỏ tới: {TARGET_PATH}")
    return shortcut_path


if __name__ == "__main__":
    create_shortcut()
