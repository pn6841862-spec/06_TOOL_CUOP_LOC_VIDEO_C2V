"""C2V CHECK — Local Web Server (FastAPI) matching check.c2vtool.com."""

from __future__ import annotations

import sys
import webbrowser
from pathlib import Path

import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.checker import (
    init_db,
    list_checked_videos,
    list_history,
    run_duplicate_check,
    run_passkey_check,
    run_shadowban_check,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="BETA TOOL Check", lifespan=lifespan)


class CheckRequest(BaseModel):
    targets: list[str]


@app.get("/", response_class=HTMLResponse)
def index_page() -> str:
    return (ROOT / "static" / "index.html").read_text(encoding="utf-8")


@app.post("/api/check/shadowban")
def api_shadowban(req: CheckRequest) -> dict:
    clean = [t.strip() for t in req.targets if t.strip()][:10]
    return {"items": run_shadowban_check(clean)}


@app.post("/api/check/passkey")
def api_passkey(req: CheckRequest) -> dict:
    clean = [t.strip() for t in req.targets if t.strip()][:10]
    return {"items": run_passkey_check(clean)}


@app.post("/api/check/duplicate")
def api_duplicate(req: CheckRequest) -> dict:
    clean = [t.strip() for t in req.targets if t.strip()][:10]
    return {"items": run_duplicate_check(clean)}


@app.get("/api/checked")
def api_checked() -> dict:
    return {"items": list_checked_videos()}


@app.get("/api/history")
def api_history() -> dict:
    return {"items": list_history()}


def main() -> None:
    url = "http://127.0.0.1:8765"
    webbrowser.open(url)
    uvicorn.run(app, host="127.0.0.1", port=8765)


if __name__ == "__main__":
    main()
