"""Tests for WireGuard-proxy Desktop GUI and wireproxy.exe integration."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from gui_app import WireGuardProxyWindow
from gui_core import (
    WireProxyManager,
    WireProxyProfile,
    build_wireproxy_conf,
    extract_wg_sections,
    is_port_in_use,
    validate_wireproxy_conf,
)

SAMPLE_WG = """[Interface]
PrivateKey = uCTIK+56CPyCvwJxmU5dBfuyJvPuSXAq1FzHdnIxe1Q=
Address = 10.200.200.2/32
DNS = 1.1.1.1
PostUp = echo ignored

[Peer]
PublicKey = QP+A67Z2UBrMgvNIdHv8gPel5URWNLS4B3ZQ2hQIZlg=
Endpoint = 127.0.0.1:51820
AllowedIPs = 0.0.0.0/0
PersistentKeepalive = 25
"""


def test_config_generation_and_wireproxy_validation(tmp_path: Path) -> None:
    prof = WireProxyProfile(id="test1", name="Test-US", wg_conf_text=SAMPLE_WG, socks_port=39101, http_port=39102)
    conf_text = build_wireproxy_conf(prof)
    assert "PostUp" not in conf_text
    assert "[Socks5]" in conf_text
    assert "[http]" in conf_text

    conf_file = tmp_path / "wg.conf"
    conf_file.write_text(conf_text, encoding="utf-8")
    ok, msg = validate_wireproxy_conf(conf_file)
    assert ok, f"wireproxy configtest failed: {msg}"


def test_real_wireproxy_process_start_stop() -> None:
    logs: list[str] = []
    mgr = WireProxyManager(lambda pid, m: logs.append(m), lambda pid, rc: None)
    prof = WireProxyProfile(id="live1", name="LiveTest", wg_conf_text=SAMPLE_WG, socks_port=39111, http_port=39112)
    mgr.start(prof)
    try:
        for _ in range(20):
            if is_port_in_use("127.0.0.1", 39111) and is_port_in_use("127.0.0.1", 39112):
                break
            time.sleep(0.15)
        assert mgr.is_running("live1")
        assert is_port_in_use("127.0.0.1", 39111)
        assert is_port_in_use("127.0.0.1", 39112)
    finally:
        mgr.stop_all()
        assert not mgr.is_running("live1")


def test_extract_wg_sections_robust() -> None:
    messy_conf = """
    # Leading comment
    ; Semicolon comment
    [Interface]
    Address = 10.0.0.2/32
    Address = fd00::2/128 # inline comment
    PrivateKey = uCTIK+56CPyCvwJxmU5dBfuyJvPuSXAq1FzHdnIxe1Q=
    DNS = 1.1.1.1
    DNS = 8.8.8.8
    PostUp = iptables -A FORWARD -i %i -j ACCEPT
    Table = auto

    [Peer]
    PublicKey = QP+A67Z2UBrMgvNIdHv8gPel5URWNLS4B3ZQ2hQIZlg=
    Endpoint = 127.0.0.1:51820
    AllowedIPs = 0.0.0.0/0
    AllowedIPs = ::/0
    PersistentKeepalive = 25
    """
    clean = extract_wg_sections(messy_conf)
    assert "PostUp" not in clean
    assert "Table" not in clean
    assert "10.0.0.2/32, fd00::2/128" in clean
    assert "1.1.1.1, 8.8.8.8" in clean
    assert "0.0.0.0/0, ::/0" in clean


def test_formatted_strings() -> None:
    p1 = WireProxyProfile(name="P1", socks_port=1080, http_port=8080)
    assert p1.formatted_socks_string == "127.0.0.1:1080"
    assert p1.socks_url == "socks5://127.0.0.1:1080"
    assert p1.http_url == "http://127.0.0.1:8080"

    p2 = WireProxyProfile(name="P2", socks_port=1080, http_port=8080, username="user", password="pwd")
    assert p2.formatted_socks_string == "127.0.0.1:1080:user:pwd"
    assert p2.socks_url == "socks5://user:pwd@127.0.0.1:1080"
    assert p2.http_url == "http://user:pwd@127.0.0.1:8080"


def test_gui_window_instantiates_and_search() -> None:
    app = QApplication.instance() or QApplication([])
    win = WireGuardProxyWindow()
    assert win.tbl.columnCount() == 7

    # Add a mock profile to test search
    prof = WireProxyProfile(name="HK-Server-01", wg_conf_text=SAMPLE_WG, socks_port=30005)
    win.profiles.append(prof)
    win._refresh_table()

    # Search match
    win._on_search_changed("HK-Server")
    assert win.tbl.rowCount() >= 1

    # Search non-match
    win._on_search_changed("XYZNonExistent999")
    assert win.tbl.rowCount() == 0

    win.close()
    assert app is not None
