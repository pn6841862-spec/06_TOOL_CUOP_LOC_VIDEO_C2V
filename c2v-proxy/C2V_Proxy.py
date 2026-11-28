"""C2V Proxy — entry cho Nuitka / chạy từ thư mục gốc repo."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from desktop.main import main

if __name__ == "__main__":
    main()
