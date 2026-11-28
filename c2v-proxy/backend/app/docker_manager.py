from __future__ import annotations

import json
import socket
from datetime import datetime
from pathlib import Path

import docker
from docker.errors import DockerException, ImageNotFound, NotFound
from sqlalchemy.orm import Session

from app.config import settings
from app.models import ProxyPool, ProxyStatus, VpnConfig
from app.paths import get_project_root
from app.vpn_credentials import (
    provider_label,
    provider_soft_limit,
    resolve_vpn_credentials,
)


def http_host_port(socks_port: int) -> int:
    """HTTP proxy on host = SOCKS port + 10000 (30001 → 40001)."""
    return socks_port + 10000


class DockerManager:
    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = docker.from_env()
        return self._client

    def is_available(self) -> bool:
        try:
            self.client.ping()
            return True
        except DockerException:
            return False

    def ensure_network(self):
        try:
            self.client.networks.get(settings.docker_network)
        except NotFound:
            self.client.networks.create(
                settings.docker_network,
                driver="bridge",
                options={"com.docker.network.bridge.name": "vpn-proxy-br0"},
            )

    def ensure_image(self):
        try:
            self.client.images.get(settings.docker_image)
            return
        except ImageNotFound:
            pass

        # Customer build: load prebuilt tar (nhanh, không cần Dockerfile trên máy khách)
        from app.bootstrap import load_bundled_image

        ok, _msg = load_bundled_image(settings.docker_image)
        if ok:
            try:
                self.client.images.get(settings.docker_image)
                return
            except ImageNotFound:
                pass

        # Dev fallback: build từ source
        dockerfile_path = get_project_root() / "docker" / "vpn-proxy"
        if not dockerfile_path.is_dir():
            raise RuntimeError(
                f"Thiếu Docker image {settings.docker_image}. "
                "Gói cài phải kèm file bundle/vpn-proxy-pool-v3.tar"
            )
        self.client.images.build(
            path=str(dockerfile_path),
            tag=settings.docker_image,
            rm=True,
        )

    def _container_name(self, proxy_id: int) -> str:
        return f"vpp-proxy-{proxy_id}"

    def start_proxy_container(
        self,
        db: Session,
        proxy: ProxyPool,
        vpn_config: VpnConfig,
    ) -> str:
        self.ensure_network()
        self.ensure_image()

        container_name = self._container_name(proxy.id)
        # Luôn dọn container trùng tên (kể cả orphan khi DB không còn container_name)
        self.remove_container_by_name(container_name)
        self.stop_proxy_container(proxy)

        ovpn_path = Path(vpn_config.filepath)
        if not ovpn_path.exists():
            raise FileNotFoundError(f"VPN config not found: {ovpn_path}")

        config_mount = ovpn_path.parent
        config_filename = ovpn_path.name

        env = {
            "OVPN_FILE": f"/vpn/{config_filename}",
            "SOCKS_PORT": "1080",
            "HTTP_PORT": "3128",
            "PROXY_USER": proxy.proxy_username,
            "PROXY_PASS": proxy.proxy_password,
            "ALLOW_LAN": "1" if proxy.allow_lan else "0",
        }

        vpn_user, vpn_pass = resolve_vpn_credentials(proxy)
        env["VPN_USERNAME"] = vpn_user
        env["VPN_PASSWORD"] = vpn_pass

        http_port = http_host_port(proxy.port)

        try:
            container = self.client.containers.run(
                image=settings.docker_image,
                name=container_name,
                detach=True,
                cap_add=["NET_ADMIN"],
                devices=["/dev/net/tun:/dev/net/tun"],
                volumes={
                    str(config_mount): {"bind": "/vpn", "mode": "ro"},
                },
                ports={
                    "1080/tcp": proxy.port,
                    "3128/tcp": http_port,
                },
                environment=env,
                network=settings.docker_network,
                restart_policy={"Name": "unless-stopped"},
                labels={
                    "vpp.proxy_id": str(proxy.id),
                    "vpp.managed": "true",
                },
            )
        except DockerException as e:
            # Conflict tên / port — dọn rồi thử 1 lần nữa
            msg = str(e).lower()
            if "conflict" in msg or "already in use" in msg:
                self.remove_container_by_name(container_name)
                container = self.client.containers.run(
                    image=settings.docker_image,
                    name=container_name,
                    detach=True,
                    cap_add=["NET_ADMIN"],
                    devices=["/dev/net/tun:/dev/net/tun"],
                    volumes={
                        str(config_mount): {"bind": "/vpn", "mode": "ro"},
                    },
                    ports={
                        "1080/tcp": proxy.port,
                        "3128/tcp": http_port,
                    },
                    environment=env,
                    network=settings.docker_network,
                    restart_policy={"Name": "unless-stopped"},
                    labels={
                        "vpp.proxy_id": str(proxy.id),
                        "vpp.managed": "true",
                    },
                )
            else:
                raise

        proxy.container_id = container.id
        proxy.container_name = container_name
        proxy.status = ProxyStatus.RUNNING
        proxy.started_at = datetime.utcnow()
        proxy.error_message = None
        db.commit()

        return container.id

    def remove_container_by_name(self, container_name: str) -> None:
        """Xóa container theo tên (orphan / sót sau crash) — không ném lỗi nếu không có."""
        if not container_name:
            return
        try:
            container = self.client.containers.get(container_name)
            try:
                container.kill()
            except DockerException:
                pass
            try:
                container.remove(force=True)
            except DockerException:
                pass
        except NotFound:
            pass
        except DockerException:
            pass

    def stop_proxy_container(self, proxy: ProxyPool):
        name = proxy.container_name or self._container_name(proxy.id)
        self.remove_container_by_name(name)
        proxy.container_id = None
        proxy.container_name = None

    def kill_all_managed_containers(self) -> int:
        """Kill + remove tất cả container do app quản lý — nhanh, song song."""
        from concurrent.futures import ThreadPoolExecutor, as_completed

        try:
            containers = self.client.containers.list(
                all=True, filters={"label": "vpp.managed=true"}
            )
        except DockerException:
            return 0

        def _kill_one(c):
            try:
                try:
                    c.kill()
                except DockerException:
                    pass
                c.remove(force=True)
                return True
            except Exception:
                return False

        killed = 0
        if not containers:
            return 0
        workers = min(16, len(containers))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for ok in as_completed(pool.submit(_kill_one, c) for c in containers):
                if ok.result():
                    killed += 1
        return killed

    def get_container_status(self, proxy: ProxyPool) -> str:
        if not proxy.container_name:
            return "stopped"
        try:
            container = self.client.containers.get(proxy.container_name)
            return container.status
        except NotFound:
            return "stopped"

    def diagnose_vpn_failure(self, proxy: ProxyPool) -> str | None:
        """Đọc log container → đoán key sai/hết hạn / vượt luồng / server lỗi.

        Lưu ý: OpenVPN AUTH_FAILED thường gộp cả key sai + hết hạn + bị cắt phiên —
        không tách 100% được chỉ từ log.
        """
        if not proxy.container_name:
            return None
        try:
            container = self.client.containers.get(proxy.container_name)
            raw = container.logs(tail=160)
            logs = (
                raw.decode("utf-8", errors="ignore")
                if isinstance(raw, (bytes, bytearray))
                else str(raw)
            )
            low = logs.lower()
            label = provider_label(getattr(proxy, "vpn_provider", None))
            soft = provider_soft_limit(getattr(proxy, "vpn_provider", None))

            running_same = 0
            try:
                from app.database import SessionLocal

                db = SessionLocal()
                try:
                    pid = getattr(proxy, "vpn_provider", None) or ""
                    running_same = (
                        db.query(ProxyPool)
                        .filter(
                            ProxyPool.vpn_provider == pid,
                            ProxyPool.status == ProxyStatus.RUNNING,
                        )
                        .count()
                    )
                finally:
                    db.close()
            except Exception:
                running_same = 0

            limit_hit = any(
                x in low
                for x in (
                    "session limit",
                    "too many connections",
                    "too many sessions",
                    "concurrent",
                    "maximum number",
                    "max sessions",
                    "connected devices",
                    "device limit",
                    "no more connections",
                    "connection limit",
                    "limit exceeded",
                )
            )
            auth_fail = any(
                x in low
                for x in (
                    "auth_failed",
                    "auth failed",
                    "authentication failed",
                    "auth-failure",
                    "received control message: auth_failed",
                    "unauthorized",
                )
            )

            # Vượt trần mềm + (auth fail hoặc log limit) → ưu tiên báo giới hạn luồng
            over_soft = soft is not None and running_same > soft
            if limit_hit or (auth_fail and over_soft):
                lim = soft if soft is not None else "?"
                return (
                    f"Có thể đã vượt giới hạn đồng thời của {label} "
                    f"(đang ~{running_same} proxy, khuyến nghị ≤{lim}/key).\n"
                    f"Giảm số proxy {label} đang chạy rồi Check IP lại."
                )

            if auth_fail:
                extra = ""
                if soft is not None and running_same >= soft:
                    extra = (
                        f"\nCũng có thể do vượt luồng {label} "
                        f"(đang ~{running_same}, khuyến nghị ≤{soft})."
                    )
                return (
                    f"Key {label} bị từ chối đăng nhập VPN.\n"
                    f"Thường gặp: (1) key sai  (2) key hết hạn  "
                    f"(3) NCC cắt phiên / giới hạn thiết bị.\n"
                    f"OpenVPN không tách riêng sai vs hết hạn — "
                    f"kiểm tra lại key trên trang NCC rồi Lưu key."
                    f"{extra}"
                )

            if "vpn tunnel failed" in low or "tunnel failed to establish" in low:
                if over_soft:
                    return (
                        f"VPN không lên được — nghi vượt giới hạn đồng thời {label} "
                        f"(~{running_same}/{soft}). Giảm số proxy rồi thử lại."
                    )
                return (
                    f"VPN không kết nối được.\n"
                    f"Có thể: key sai/hết hạn, vượt giới hạn luồng {label}, "
                    f"hoặc server UDP lỗi — thử nhà máy khác."
                )
            if "tls error" in low or "tls handshake" in low:
                return "Lỗi TLS VPN — thử nhà máy/server khác."
        except NotFound:
            return None
        except DockerException:
            return None
        except Exception:
            return None
        return None

    def explain_check_ip_failure(self, proxy: ProxyPool, err: BaseException | str) -> str:
        """Gộp log VPN + lỗi SOCKS thành hướng dẫn 3 nguyên nhân phổ biến."""
        hint = self.diagnose_vpn_failure(proxy)
        if hint:
            return hint

        label = provider_label(getattr(proxy, "vpn_provider", None))
        soft = provider_soft_limit(getattr(proxy, "vpn_provider", None))
        running_same = 0
        try:
            from app.database import SessionLocal

            db = SessionLocal()
            try:
                pid = getattr(proxy, "vpn_provider", None) or ""
                running_same = (
                    db.query(ProxyPool)
                    .filter(
                        ProxyPool.vpn_provider == pid,
                        ProxyPool.status == ProxyStatus.RUNNING,
                    )
                    .count()
                )
            finally:
                db.close()
        except Exception:
            pass

        msg = str(err or "").lower()
        socks_bad = any(
            x in msg
            for x in (
                "malformed reply",
                "connection refused",
                "timed out",
                "timeout",
                "server disconnected",
                "network unreachable",
                "connection reset",
            )
        )
        if soft is not None and running_same > soft:
            return (
                f"Check IP thất bại — nghi vượt giới hạn đồng thời {label} "
                f"(đang ~{running_same} proxy, khuyến nghị ≤{soft}/key).\n"
                f"Hoặc key sai / hết hạn. Giảm số luồng hoặc kiểm tra lại key."
            )
        if socks_bad:
            lim = f" ≤{soft}" if soft else ""
            return (
                f"Check IP thất bại (VPN/SOCKS chưa sẵn sàng).\n"
                f"Nguyên nhân thường gặp với {label}:\n"
                f"• Key sai\n"
                f"• Key hết hạn\n"
                f"• Vượt giới hạn đồng thời của NCC"
                f"{f' (khuyến nghị{lim}/key, đang ~{running_same})' if soft else ''}\n"
                f"Đợi thêm rồi Check lại, hoặc giảm số proxy / đổi key."
            )
        text = str(err or "").strip()
        return text[:220] + ("…" if len(text) > 220 else "")

    def restart_proxy_container(self, db: Session, proxy: ProxyPool):
        vpn_config = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
        if not vpn_config:
            raise ValueError("VPN config not found")
        self.start_proxy_container(db, proxy, vpn_config)


docker_manager = DockerManager()


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def serialize_rotate_ids(ids: list[int] | None) -> str | None:
    if not ids:
        return None
    return json.dumps(ids)


def deserialize_rotate_ids(raw: str | None) -> list[int]:
    if not raw:
        return []
    return json.loads(raw)


def serialize_rotate_pool(entries: list[dict] | None) -> str | None:
    if not entries:
        return None
    slim = []
    for e in entries:
        slim.append(
            {
                "path": e.get("path") or "",
                "factory_id": e.get("factory_id") or "",
                "country_code": e.get("country_code") or "",
                "country_name": e.get("country_name") or "",
                "display_name": e.get("display_name") or e.get("factory_id") or "",
                "filename": e.get("filename") or "",
            }
        )
    return json.dumps(slim, ensure_ascii=False)


def deserialize_rotate_pool(raw: str | None) -> list[dict]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, TypeError):
        return []
