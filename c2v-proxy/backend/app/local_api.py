"""Local HTTP API — chạy trên máy khách cùng C2V Proxy (không cần server remote)."""

from __future__ import annotations

import socket
import threading
import time
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import Depends, FastAPI

from app.api_auth import require_api_key
from app.docker_manager import docker_manager
from app.paths import get_project_root
from app.routers import catalog, configs, jobs, proxies, settings as settings_router

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

_server: Optional[uvicorn.Server] = None
_thread: Optional[threading.Thread] = None
_bound_port: int = DEFAULT_PORT
_bound_host: str = DEFAULT_HOST


def _port_file() -> Path:
    return get_project_root() / "data" / "api_port.txt"


def load_preferred_port() -> int:
    path = _port_file()
    try:
        if path.is_file():
            val = int(path.read_text(encoding="utf-8").strip())
            if 1024 <= val <= 65535:
                return val
    except Exception:
        pass
    return DEFAULT_PORT


def save_preferred_port(port: int) -> None:
    path = _port_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(port), encoding="utf-8")


def create_local_api_app() -> FastAPI:
    """App API dùng chung DB với desktop — không khởi động lại rotator."""
    from app.config import settings as app_settings

    app = FastAPI(
        title="C2V Proxy API",
        description=(
            "API local trên máy đang chạy C2V Proxy. "
            "Nếu đã đặt api_key: gửi header X-API-Key."
        ),
        version="1.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    _auth = [Depends(require_api_key)]
    app.include_router(catalog.router, dependencies=_auth)
    app.include_router(configs.router, dependencies=_auth)
    app.include_router(proxies.router, dependencies=_auth)
    app.include_router(settings_router.router, dependencies=_auth)
    app.include_router(jobs.router, dependencies=_auth)

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "app": "C2V Proxy",
            "docker": docker_manager.is_available(),
            "base_url": base_url(),
            "api_key_required": bool((app_settings.api_key or "").strip()),
        }

    @app.get("/")
    def root():
        return {
            "message": "C2V Proxy Local API",
            "docs": "/docs",
            "health": "/health",
            "base_url": base_url(),
        }

    return app


def _port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def pick_port(host: str = DEFAULT_HOST, preferred: int = DEFAULT_PORT) -> int:
    if _port_free(host, preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def current_port() -> int:
    return _bound_port


def base_url() -> str:
    return f"http://{_bound_host}:{_bound_port}"


def is_running() -> bool:
    return _thread is not None and _thread.is_alive()


def start_local_api(
    host: str = DEFAULT_HOST,
    port: int | None = None,
    *,
    exact: bool = False,
) -> str:
    """Start uvicorn in background thread. Returns base URL."""
    global _server, _thread, _bound_port, _bound_host

    if is_running():
        return base_url()

    preferred = port if port is not None else load_preferred_port()
    if exact:
        if not _port_free(host, preferred):
            raise RuntimeError(f"Port {preferred} đang bị chiếm. Chọn port khác.")
        _bound_port = preferred
    else:
        _bound_port = pick_port(host, preferred)

    _bound_host = host
    save_preferred_port(_bound_port)

    app = create_local_api_app()
    config = uvicorn.Config(
        app,
        host=host,
        port=_bound_port,
        log_level="warning",
        access_log=False,
    )
    _server = uvicorn.Server(config)

    def _run():
        _server.run()

    _thread = threading.Thread(target=_run, name="c2v-local-api", daemon=True)
    _thread.start()
    # đợi bind ngắn
    for _ in range(20):
        if not _port_free(host, _bound_port):
            break
        time.sleep(0.05)
    return base_url()


def stop_local_api(wait_sec: float = 2.5) -> None:
    global _server, _thread
    srv = _server
    th = _thread
    if srv is not None:
        srv.should_exit = True
    if th is not None and th.is_alive():
        th.join(timeout=wait_sec)
    _server = None
    _thread = None


def restart_local_api(port: int, host: str = DEFAULT_HOST) -> str:
    """Đổi port API: dừng rồi start lại đúng port đã chọn."""
    if not (1024 <= int(port) <= 65535):
        raise ValueError("Port phải từ 1024 đến 65535")
    stop_local_api()
    time.sleep(0.35)
    return start_local_api(host=host, port=int(port), exact=True)
