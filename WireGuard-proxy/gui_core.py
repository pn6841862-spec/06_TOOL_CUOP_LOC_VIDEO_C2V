"""Core WireGuard proxy profile manager and wireproxy.exe process runner."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Optional

# Resolve root path correctly for both standard Python and PyInstaller frozen executable
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent

WIREPROXY_EXE = ROOT / "wireproxy.exe"
DATA_DIR = ROOT / "data"
PROFILES_PATH = DATA_DIR / "profiles.json"
CONF_DIR = DATA_DIR / "confs"

ALLOWED_INTERFACE_KEYS = {"privatekey", "address", "dns", "mtu", "listenport", "checkalive", "checkaliveinterval"}
ALLOWED_PEER_KEYS = {"publickey", "presharedkey", "endpoint", "persistentkeepalive", "allowedips"}


@dataclass
class WireProxyProfile:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "WG-Proxy"
    wg_conf_text: str = ""
    bind_host: str = "127.0.0.1"
    socks_port: int = 25344
    http_port: int = 25345
    username: str = ""
    password: str = ""
    tunnel_domains: str = ""
    log_domains: bool = False
    last_ip: str = ""
    last_country: str = ""
    latency_ms: int = 0
    auto_start: bool = False

    @property
    def clean_host(self) -> str:
        return "127.0.0.1" if self.bind_host in ("0.0.0.0", "") else self.bind_host

    @property
    def socks_url(self) -> str:
        auth = f"{self.username}:{self.password}@" if self.username and self.password else ""
        return f"socks5://{auth}{self.clean_host}:{self.socks_port}"

    @property
    def http_url(self) -> str:
        auth = f"{self.username}:{self.password}@" if self.username and self.password else ""
        return f"http://{auth}{self.clean_host}:{self.http_port}"

    @property
    def socks_address(self) -> str:
        return f"{self.clean_host}:{self.socks_port}"

    @property
    def http_address(self) -> str:
        return f"{self.clean_host}:{self.http_port}"

    @property
    def formatted_socks_string(self) -> str:
        """Format: host:port[:user:pass]"""
        if self.username and self.password:
            return f"{self.clean_host}:{self.socks_port}:{self.username}:{self.password}"
        return f"{self.clean_host}:{self.socks_port}"

    @property
    def formatted_http_string(self) -> str:
        """Format: host:port[:user:pass]"""
        if self.username and self.password:
            return f"{self.clean_host}:{self.http_port}:{self.username}:{self.password}"
        return f"{self.clean_host}:{self.http_port}"

    @property
    def endpoint(self) -> str:
        m = re.search(r"(?im)^\s*Endpoint\s*=\s*(.+)$", self.wg_conf_text)
        return m.group(1).strip() if m else "—"


def extract_wg_sections(raw_conf: str) -> str:
    """Keep clean [Interface] and [Peer] sections compatible with wireproxy.

    Handles multi-line Addresses/DNS/AllowedIPs, inline comments, and strips
    wg-quick-specific directives like PostUp, PreUp, Table, SaveConfig.
    """
    current_section = None
    interface_items: dict[str, tuple[str, str]] = {}
    peers: list[dict[str, tuple[str, str]]] = []
    current_peer: dict[str, tuple[str, str]] = {}

    for line in raw_conf.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";")):
            continue

        if line.startswith("[") and line.endswith("]"):
            sec_name = line[1:-1].strip().lower()
            if sec_name == "interface":
                current_section = "interface"
            elif sec_name == "peer":
                current_section = "peer"
                current_peer = {}
                peers.append(current_peer)
            else:
                current_section = None
            continue

        if "=" in line and current_section:
            k, v = line.split("=", 1)
            k = k.strip()
            # Remove inline comments
            v_clean = v.split("#")[0].split(";")[0].strip()
            if not v_clean:
                continue

            k_low = k.lower()
            if current_section == "interface" and k_low in ALLOWED_INTERFACE_KEYS:
                if k_low == "dns":
                    # Add 1.1.1.1 if config only has local private DNS like 10.2.0.1 to prevent i/o timeouts
                    if "1.1.1.1" not in v_clean and "8.8.8.8" not in v_clean:
                        v_clean = f"{v_clean}, 1.1.1.1"
                if k_low in ("address", "dns") and k_low in interface_items:
                    orig_k, prev_val = interface_items[k_low]
                    interface_items[k_low] = (orig_k, f"{prev_val}, {v_clean}")
                else:
                    interface_items[k_low] = (k, v_clean)
            elif current_section == "peer" and k_low in ALLOWED_PEER_KEYS:
                if k_low == "allowedips" and k_low in current_peer:
                    orig_k, prev_val = current_peer[k_low]
                    current_peer[k_low] = (orig_k, f"{prev_val}, {v_clean}")
                else:
                    current_peer[k_low] = (k, v_clean)

    if not interface_items or not peers:
        raise ValueError("File cấu hình WireGuard thiếu phần [Interface] hoặc [Peer] hợp lệ.")

    out: list[str] = ["[Interface]"]
    for k, v in interface_items.values():
        out.append(f"{k} = {v}")
    out.append("")

    for p in peers:
        out.append("[Peer]")
        for k, v in p.values():
            out.append(f"{k} = {v}")
        out.append("")

    return "\n".join(out).strip()


def build_wireproxy_conf(profile: WireProxyProfile) -> str:
    """Generate complete wireproxy INI configuration for a profile."""
    wg_part = extract_wg_sections(profile.wg_conf_text)
    lines = [wg_part, ""]

    domains = [d.strip() for d in profile.tunnel_domains.splitlines() if d.strip()]

    if profile.socks_port > 0:
        lines.append("[Socks5]")
        lines.append(f"BindAddress = {profile.bind_host}:{profile.socks_port}")
        if profile.username and profile.password:
            lines.append(f"Username = {profile.username}")
            lines.append(f"Password = {profile.password}")
        for d in domains:
            lines.append(f"TunnelDomains = {d}")
        if profile.log_domains:
            lines.append("LogDomains = true")
        lines.append("")

    if profile.http_port > 0:
        lines.append("[http]")
        lines.append(f"BindAddress = {profile.bind_host}:{profile.http_port}")
        if profile.username and profile.password:
            lines.append(f"Username = {profile.username}")
            lines.append(f"Password = {profile.password}")
        for d in domains:
            lines.append(f"TunnelDomains = {d}")
        if profile.log_domains:
            lines.append("LogDomains = true")
        lines.append("")

    return "\n".join(lines)


def validate_wireproxy_conf(conf_path: Path) -> tuple[bool, str]:
    """Validate generated config using `wireproxy.exe -n -c <conf>`."""
    if not WIREPROXY_EXE.is_file():
        return False, f"Không tìm thấy {WIREPROXY_EXE}"
    res = subprocess.run(
        [str(WIREPROXY_EXE), "-n", "-c", str(conf_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        timeout=10,
    )
    msg = (res.stdout + "\n" + res.stderr).strip()
    return res.returncode == 0, msg or ("Config OK" if res.returncode == 0 else "Config lỗi")


def is_port_in_use(host: str, port: int) -> bool:
    check_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((check_host, port)) == 0


def load_profiles(path: Path = PROFILES_PATH) -> list[WireProxyProfile]:
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        fields = set(WireProxyProfile.__dataclass_fields__.keys())
        return [WireProxyProfile(**{k: v for k, v in item.items() if k in fields}) for item in raw]
    except Exception:
        return []


def save_profiles(profiles: list[WireProxyProfile], path: Path = PROFILES_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(p) for p in profiles], indent=2, ensure_ascii=False), encoding="utf-8")


def check_proxy_exit_ip(profile: WireProxyProfile) -> tuple[str, str, int]:
    """Query public IP, country, and measure latency through proxy.

    Uses Cloudflare CDN trace first for ultra-fast and reliable resolution,
    then falls back to ip-api.com and api.ipify.org.
    Supports both HTTP and SOCKS5.
    Returns: (ip, country, latency_ms)
    """
    import httpx
    import requests

    if profile.http_port <= 0 and profile.socks_port <= 0:
        raise RuntimeError("Profile chưa bật cổng SOCKS5 hoặc HTTP để check IP.")

    def parse_cf_trace(text: str) -> tuple[str, str]:
        ip = ""
        loc = ""
        for line in text.splitlines():
            if line.startswith("ip="):
                ip = line.split("=", 1)[1].strip()
            elif line.startswith("loc="):
                loc = line.split("=", 1)[1].strip()
        return ip, loc

    t0 = time.perf_counter()

    # 1. Try Cloudflare trace via HTTP proxy
    if profile.http_port > 0:
        try:
            with httpx.Client(proxy=profile.http_url, timeout=5.0) as client:
                r = client.get("https://cloudflare.com/cdn-cgi/trace")
                if r.status_code == 200:
                    ip, loc = parse_cf_trace(r.text)
                    if ip:
                        latency = int((time.perf_counter() - t0) * 1000)
                        return ip, loc, latency
        except Exception:
            pass

    # 2. Try Cloudflare trace via SOCKS5 proxy
    if profile.socks_port > 0:
        try:
            session = requests.Session()
            session.proxies = {"http": profile.socks_url, "https": profile.socks_url}
            r = session.get("https://cloudflare.com/cdn-cgi/trace", timeout=5.0)
            if r.status_code == 200:
                ip, loc = parse_cf_trace(r.text)
                if ip:
                    latency = int((time.perf_counter() - t0) * 1000)
                    return ip, loc, latency
        except Exception:
            pass

    # 3. Fallback: ip-api.com via HTTP
    if profile.http_port > 0:
        try:
            with httpx.Client(proxy=profile.http_url, timeout=6.0) as client:
                r = client.get("http://ip-api.com/json/?fields=status,country,countryCode,query")
                r.raise_for_status()
                data = r.json()
                latency = int((time.perf_counter() - t0) * 1000)
                ip = str(data.get("query") or "")
                cc = str(data.get("countryCode") or data.get("country") or "")
                if ip:
                    return ip, cc, latency
        except Exception:
            pass

    # 4. Fallback: ipify
    if profile.http_port > 0:
        try:
            with httpx.Client(proxy=profile.http_url, timeout=6.0) as client:
                r = client.get("https://api.ipify.org?format=json")
                r.raise_for_status()
                latency = int((time.perf_counter() - t0) * 1000)
                return str(r.json().get("ip") or ""), "", latency
        except Exception as exc:
            raise RuntimeError(f"Không thể kết nối qua proxy để lấy IP: {exc}")

    raise RuntimeError("Không thể kết nối tới server kiểm tra IP qua proxy.")


class WireProxyManager:
    """Manage running wireproxy.exe child processes."""

    def __init__(self, on_log: Callable[[str, str], None], on_exit: Callable[[str, int], None]) -> None:
        self._procs: dict[str, subprocess.Popen] = {}
        self._on_log = on_log
        self._on_exit = on_exit
        self._lock = threading.Lock()

    def is_running(self, profile_id: str) -> bool:
        with self._lock:
            p = self._procs.get(profile_id)
            return p is not None and p.poll() is None

    def start(self, profile: WireProxyProfile) -> None:
        if not WIREPROXY_EXE.is_file():
            raise FileNotFoundError(f"Không tìm thấy file thực thi wireproxy.exe tại:\n{WIREPROXY_EXE}")

        if self.is_running(profile.id):
            return

        for port in (profile.socks_port, profile.http_port):
            if port > 0 and is_port_in_use(profile.bind_host, port):
                raise RuntimeError(f"Cổng {port} đang được ứng dụng khác sử dụng trên máy.")

        CONF_DIR.mkdir(parents=True, exist_ok=True)
        conf_path = CONF_DIR / f"{profile.id}.conf"
        conf_path.write_text(build_wireproxy_conf(profile), encoding="utf-8")

        ok, msg = validate_wireproxy_conf(conf_path)
        if not ok:
            raise ValueError(f"Cấu hình WireGuard không hợp lệ: {msg}")

        proc = subprocess.Popen(
            [str(WIREPROXY_EXE), "-c", str(conf_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        with self._lock:
            self._procs[profile.id] = proc

        def _reader() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                s = line.strip()
                if s:
                    self._on_log(profile.id, s)
            rc = proc.wait()
            with self._lock:
                if self._procs.get(profile.id) is proc:
                    self._procs.pop(profile.id, None)
            self._on_exit(profile.id, rc)

        threading.Thread(target=_reader, daemon=True).start()

    def stop(self, profile_id: str) -> None:
        with self._lock:
            proc = self._procs.pop(profile_id, None)
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def stop_all(self) -> None:
        with self._lock:
            ids = list(self._procs.keys())
        for pid in ids:
            self.stop(pid)
