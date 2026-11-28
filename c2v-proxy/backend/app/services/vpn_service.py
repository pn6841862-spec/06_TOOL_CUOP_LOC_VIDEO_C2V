import json
import re
from datetime import datetime
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.docker_manager import (
    deserialize_rotate_ids,
    deserialize_rotate_pool,
    docker_manager,
    get_lan_ip,
    http_host_port,
    serialize_rotate_ids,
    serialize_rotate_pool,
)
from app.models import ProxyMode, ProxyPool, ProxyStatus, VpnConfig
from app.schemas import ProxyOut
from app.vpn_credentials import (
    VPN_PROVIDER_CUSTOM,
    guess_vpn_provider_from_filename,
    provider_label,
)


_FACTORY_JUNK = re.compile(
    r"\b("
    r"open\s*vpn|ovpn|udp|tcp|"
    r"surfshark|nord\s*vpn|nordvpn|"
    r"express\s*vpn|expressvpn|"
    r"private\s*internet\s*access|\bpia\b|"
    r"prod|com|manual"
    r")\b",
    re.I,
)


def _clean_factory_text(text: str) -> str:
    """Bỏ nhiễu OpenVPN / tên NCC — chỉ giữ mã nhà máy."""
    s = (text or "").strip()
    if not s:
        return ""
    s = s.replace(" · UDP", "").replace("· UDP", "").replace(" UDP", "")
    s = s.replace("_", " ").replace("-", " ").replace(".", " ")
    s = _FACTORY_JUNK.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" -·")
    if not s:
        return ""
    # Mã ngắn kiểu pk khi / us1234 → PK-KHI / US1234
    parts = s.split()
    if len(parts) <= 3 and all(len(p) <= 8 for p in parts):
        if len(parts) == 2 and len(parts[0]) == 2:
            return f"{parts[0].upper()}-{parts[1].upper()}"
        return "-".join(p.upper() for p in parts) if len(parts) > 1 else parts[0].upper()
    return s.title()


def suggest_proxy_name(
    provider: str,
    country: str | None = None,
    factory: str | None = None,
) -> str:
    """Tên đẹp: Surfshark · Pakistan · PK-KHI — không theo tên file .ovpn."""
    parts = [provider_label(provider)]
    if country and country.strip() and country.strip() != "—":
        parts.append(country.strip())
    fac = (factory or "").strip()
    if fac and fac not in parts:
        parts.append(fac)
    return " · ".join(parts)[:120]


def is_ugly_proxy_name(name: str | None) -> bool:
    low = (name or "").lower()
    if not low:
        return True
    junk = (
        "openvpn",
        "open vpn",
        "ovpn",
        ".prod.",
        "nordvpn.com",
        "surfshark.com",
        "_udp",
        " udp",
        "comsurfshark",
    )
    return any(j in low for j in junk)


def _meta_from_filename(filename: str) -> tuple[str | None, str | None, str | None]:
    """(country_code, country_name, factory_id) từ tên file .ovpn nếu nhận dạng được."""
    from app.ovpn_catalog import ISO_COUNTRY, _country_name

    fn = Path(filename or "").name
    lower = fn.lower()

    m = re.match(r"^([a-z]{2})(\d+)\.nordvpn\.com\.udp", lower)
    if m:
        cc = m.group(1)
        return cc, _country_name(cc), f"{cc}{m.group(2)}".upper()

    m = re.match(r"^([a-z]{2})-([a-z0-9]+)\.prod\.surfshark\.com_udp", lower)
    if m:
        cc, city = m.group(1), m.group(2)
        return cc, _country_name(cc), f"{cc}-{city}".upper()

    # Surfshark biến thể / file đổi tên
    m = re.search(r"([a-z]{2})-([a-z0-9]{2,})\b", lower)
    if m and ("surfshark" in lower or lower.endswith("_udp.ovpn")):
        cc, city = m.group(1), m.group(2)
        if cc in ISO_COUNTRY:
            return cc, _country_name(cc), f"{cc}-{city}".upper()

    m = re.match(r"^([a-z]{2})_([a-z0-9_]+)\.ovpn$", lower)
    if m and m.group(1) in ISO_COUNTRY:
        cc = m.group(1)
        factory = m.group(2).replace("_", " ").title()
        return cc, _country_name(cc), factory

    return None, None, None


def _country_code_from_name(name: str | None) -> str | None:
    if not name:
        return None
    from app.ovpn_catalog import ISO_COUNTRY

    needle = name.strip().lower()
    if len(needle) == 2 and needle.isalpha():
        return needle
    for code, cname in ISO_COUNTRY.items():
        if cname.lower() == needle:
            return code
    return None


def _factory_label(proxy: ProxyPool, vpn_config: VpnConfig) -> str:
    """Nhãn nhà máy (UDP) — không hiện OpenVPN / tên NCC."""
    _, _, from_file = _meta_from_filename(vpn_config.filename or "")
    if from_file:
        return from_file

    if " · " in (proxy.name or ""):
        cleaned = _clean_factory_text(proxy.name.split(" · ", 1)[-1])
        if cleaned:
            return cleaned

    for raw in (vpn_config.filename, vpn_config.name, proxy.name):
        cleaned = _clean_factory_text(Path(raw or "").stem if raw else "")
        if cleaned:
            return cleaned

    return "—"


def build_proxy_out(proxy: ProxyPool, vpn_config: VpnConfig) -> ProxyOut:
    lan_ip = get_lan_ip()
    http_port = http_host_port(proxy.port)
    user = proxy.proxy_username
    password = proxy.proxy_password
    auth = f"{user}:{password}@"
    proxy_url = f"socks5://{auth}{lan_ip}:{proxy.port}"
    http_proxy_url = f"http://{auth}{lan_ip}:{http_port}"
    # Dạng phổ biến IP:Port:User:Pass (GPM / antidetect / share LAN) — dùng IP LAN, không dùng 127.0.0.1
    gpm_proxy_url = f"socks5://{lan_ip}:{proxy.port}:{user}:{password}"
    gpm_http_proxy_url = f"{lan_ip}:{http_port}:{user}:{password}"

    uptime = None
    if proxy.started_at and proxy.status == ProxyStatus.RUNNING:
        uptime = int((datetime.utcnow() - proxy.started_at).total_seconds())

    return ProxyOut(
        id=proxy.id,
        name=proxy.name,
        vpn_config_id=proxy.vpn_config_id,
        vpn_config_name=vpn_config.name,
        port=proxy.port,
        status=proxy.status,
        mode=proxy.mode,
        rotate_interval_minutes=proxy.rotate_interval_minutes,
        rotate_interval_seconds=getattr(proxy, "rotate_interval_seconds", None)
        or max(60, (proxy.rotate_interval_minutes or 10) * 60),
        rotate_strategy=getattr(proxy, "rotate_strategy", None) or "random",
        rotate_config_ids=deserialize_rotate_ids(proxy.rotate_config_ids),
        rotate_pool=deserialize_rotate_pool(getattr(proxy, "rotate_pool_json", None)),
        rotate_country=getattr(proxy, "rotate_country", None) or None,
        proxy_username=proxy.proxy_username,
        proxy_password=proxy.proxy_password,
        allow_lan=proxy.allow_lan,
        vpn_provider=proxy.vpn_provider or "nord",
        vpn_provider_label=provider_label(proxy.vpn_provider),
        vpn_username=proxy.vpn_username,
        vpn_password=proxy.vpn_password,
        config_country=(
            vpn_config.country
            or _meta_from_filename(vpn_config.filename or "")[1]
        ),
        config_country_code=(
            _meta_from_filename(vpn_config.filename or "")[0]
            or _country_code_from_name(vpn_config.country)
        ),
        factory_label=_factory_label(proxy, vpn_config),
        public_ip=proxy.public_ip,
        country=proxy.country,
        error_message=proxy.error_message,
        local_address=f"127.0.0.1:{proxy.port}",
        lan_address=f"{lan_ip}:{proxy.port}",
        http_port=http_port,
        http_local_address=f"127.0.0.1:{http_port}",
        http_lan_address=f"{lan_ip}:{http_port}",
        proxy_url=proxy_url,
        gpm_proxy_url=gpm_proxy_url,
        http_proxy_url=http_proxy_url,
        gpm_http_proxy_url=gpm_http_proxy_url,
        uptime_seconds=uptime,
        started_at=proxy.started_at,
        last_ip_check=proxy.last_ip_check,
    )


def get_next_free_port(db: Session, start: int | None = None) -> int:
    start = start or settings.base_port
    used = set()
    for (port,) in db.query(ProxyPool.port).all():
        used.add(port)
        used.add(http_host_port(port))
    port = start
    while port in used or http_host_port(port) in used:
        port += 1
    return port


def import_ovpn_file(file_content: bytes, filename: str, db: Session) -> VpnConfig:
    safe_name = Path(filename).name
    if not safe_name.endswith((".ovpn", ".conf")):
        raise ValueError("Only .ovpn and .conf files are supported")

    dest = settings.configs_dir / safe_name
    counter = 1
    while dest.exists():
        stem = Path(safe_name).stem
        ext = Path(safe_name).suffix
        dest = settings.configs_dir / f"{stem}_{counter}{ext}"
        counter += 1

    dest.write_bytes(file_content)

    display_name = dest.stem.replace("_", " ").replace("-", " ").title()
    country = _guess_country(display_name)

    config = VpnConfig(
        name=display_name,
        filename=dest.name,
        filepath=str(dest),
        country=country,
    )
    db.add(config)
    db.commit()
    db.refresh(config)
    return config


def _guess_country(name: str) -> str | None:
    lower = name.lower()
    if "us " in lower or lower.startswith("us") or "united states" in lower:
        return "United States"
    if "uk" in lower or "london" in lower:
        return "United Kingdom"
    if "de" in lower or "germany" in lower or "frankfurt" in lower:
        return "Germany"
    if "jp" in lower or "japan" in lower or "tokyo" in lower:
        return "Japan"
    return None


def ensure_config_from_path(
    db: Session, file_path: str, country: str | None = None
) -> VpnConfig:
    """Import .ovpn from catalog path, or reuse existing row with same filename."""
    path = Path(file_path)
    if not path.is_file():
        raise ValueError(f"Không tìm thấy file: {file_path}")

    safe_name = path.name
    existing = (
        db.query(VpnConfig)
        .filter(VpnConfig.filename == safe_name)
        .order_by(VpnConfig.id.desc())
        .first()
    )
    if existing and Path(existing.filepath).is_file():
        if country and not existing.country:
            existing.country = country
            db.commit()
            db.refresh(existing)
        return existing

    content = path.read_bytes()
    cfg = import_ovpn_file(content, safe_name, db)
    if country:
        cfg.country = country
        cfg.name = path.stem.replace("_", " ").replace("-", " ").title()
        db.commit()
        db.refresh(cfg)
    return cfg


def create_proxies_from_catalog(
    db: Session,
    provider: str,
    entries: list[dict],
    unique_auth: bool = True,
) -> list[ProxyOut]:
    """Create proxies from catalog picks: [{path, factory_id, country_name, display_name}]."""
    if not entries:
        raise ValueError("Chưa chọn nhà máy (UDP) nào.")

    results: list[ProxyOut] = []
    port = get_next_free_port(db)

    for entry in entries:
        file_path = entry.get("path") or ""
        country = entry.get("country_name")
        if entry.get("factory_id"):
            display = str(entry["factory_id"]).upper()
        else:
            display = str(entry.get("display_name") or Path(file_path).stem)
            display = display.replace(" · UDP", "").replace(" UDP", "").strip()
            display = _clean_factory_text(display) or display

        vpn_config = ensure_config_from_path(db, file_path, country=country)
        # Đặt tên config gọn (không stem file thô)
        nice_cfg = suggest_proxy_name(provider, country, display)
        if is_ugly_proxy_name(vpn_config.name) or not vpn_config.name:
            vpn_config.name = nice_cfg
            db.commit()
            db.refresh(vpn_config)

        port = get_next_free_port(db, start=port)

        if unique_auth:
            user = f"{settings.default_proxy_user}{port}"
            password = f"{settings.default_proxy_pass}{port}"
        else:
            user = settings.default_proxy_user
            password = settings.default_proxy_pass

        proxy_name = suggest_proxy_name(provider, country, display)
        proxy = ProxyPool(
            name=proxy_name,
            vpn_config_id=vpn_config.id,
            port=port,
            vpn_provider=provider or guess_vpn_provider_from_filename(vpn_config.filename),
            proxy_username=user,
            proxy_password=password,
            allow_lan=settings.allow_lan,
        )
        db.add(proxy)
        db.commit()
        db.refresh(proxy)
        results.append(build_proxy_out(proxy, vpn_config))
        port += 1

    return results


def bulk_create_proxies_from_configs(
    db: Session, allow_duplicate: bool = False
) -> tuple[list[ProxyOut], int]:
    """Create proxies from VPN configs.

    allow_duplicate=False: only configs that have no proxy yet.
    allow_duplicate=True: add one more proxy for every config (same .ovpn OK).
    """
    configs = db.query(VpnConfig).order_by(VpnConfig.id).all()
    if not configs:
        raise ValueError("Chưa có VPN config. Hãy import file .ovpn trước.")

    existing_config_ids = {
        row[0] for row in db.query(ProxyPool.vpn_config_id).distinct().all()
    }

    port = get_next_free_port(db)
    results: list[ProxyOut] = []
    skipped = 0

    for vpn_config in configs:
        if not allow_duplicate and vpn_config.id in existing_config_ids:
            skipped += 1
            continue

        port = get_next_free_port(db, start=port)

        user = settings.default_proxy_user
        password = settings.default_proxy_pass
        if allow_duplicate:
            user = f"{settings.default_proxy_user}{port}"
            password = f"{settings.default_proxy_pass}{port}"

        proxy = ProxyPool(
            name=vpn_config.name,
            vpn_config_id=vpn_config.id,
            port=port,
            vpn_provider=guess_vpn_provider_from_filename(vpn_config.filename),
            proxy_username=user,
            proxy_password=password,
            allow_lan=settings.allow_lan,
        )
        db.add(proxy)
        db.commit()
        db.refresh(proxy)
        results.append(build_proxy_out(proxy, vpn_config))
        existing_config_ids.add(vpn_config.id)
        port += 1

    return results, skipped


def configs_missing_proxy_count(db: Session) -> int:
    configs = db.query(VpnConfig).count()
    used = db.query(ProxyPool.vpn_config_id).distinct().count()
    return max(0, configs - used)


def apply_proxy_vpn_update(proxy: ProxyPool, data) -> None:
    if data.vpn_provider is not None:
        proxy.vpn_provider = data.vpn_provider
        if data.vpn_provider != VPN_PROVIDER_CUSTOM:
            proxy.vpn_username = None
            proxy.vpn_password = None
    if data.vpn_username is not None:
        proxy.vpn_username = data.vpn_username or None
    if data.vpn_password is not None:
        proxy.vpn_password = data.vpn_password or None


def start_proxy(db: Session, proxy_id: int) -> ProxyOut:
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise ValueError("Proxy not found")

    vpn_config = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
    if not vpn_config:
        raise ValueError("VPN config not found")

    proxy.status = ProxyStatus.STARTING
    db.commit()

    try:
        docker_manager.start_proxy_container(db, proxy, vpn_config)
    except Exception as e:
        proxy.status = ProxyStatus.ERROR
        proxy.error_message = str(e)
        db.commit()
        raise

    return build_proxy_out(proxy, vpn_config)


def stop_proxy(db: Session, proxy_id: int) -> ProxyOut:
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise ValueError("Proxy not found")

    docker_manager.stop_proxy_container(proxy)
    proxy.status = ProxyStatus.STOPPED
    proxy.started_at = None
    db.commit()

    vpn_config = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
    return build_proxy_out(proxy, vpn_config)


def restart_proxy(db: Session, proxy_id: int) -> ProxyOut:
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise ValueError("Proxy not found")

    proxy.status = ProxyStatus.STARTING
    db.commit()

    try:
        docker_manager.restart_proxy_container(db, proxy)
    except Exception as e:
        proxy.status = ProxyStatus.ERROR
        proxy.error_message = str(e)
        db.commit()
        raise

    vpn_config = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
    return build_proxy_out(proxy, vpn_config)


def rotate_proxy(db: Session, proxy_id: int) -> ProxyOut:
    import random

    from app.ovpn_catalog import list_servers
    from app.services.ip_checker import check_ip_via_proxy

    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise ValueError("Proxy not found")

    if proxy.mode != ProxyMode.ROTATE:
        raise ValueError("Proxy is not in rotate mode")

    strategy = (getattr(proxy, "rotate_strategy", None) or "random").lower()
    current = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
    current_fn = (current.filename if current else "") or ""
    rotate_cc = (getattr(proxy, "rotate_country", None) or "").strip().lower()

    next_config: VpnConfig | None = None

    if strategy == "pool":
        pool = deserialize_rotate_pool(getattr(proxy, "rotate_pool_json", None))
        if len(pool) >= 2:
            proxy.rotate_index = (proxy.rotate_index + 1) % len(pool)
            entry = pool[proxy.rotate_index]
            next_config = ensure_config_from_path(
                db,
                entry.get("path") or "",
                country=entry.get("country_name"),
            )
        else:
            # Legacy: rotate_config_ids
            config_ids = deserialize_rotate_ids(proxy.rotate_config_ids)
            if len(config_ids) < 2:
                raise ValueError("Xoay theo danh sách cần chọn ít nhất 2 nhà máy")
            proxy.rotate_index = (proxy.rotate_index + 1) % len(config_ids)
            next_config = (
                db.query(VpnConfig)
                .filter(VpnConfig.id == config_ids[proxy.rotate_index])
                .first()
            )
            if not next_config:
                raise ValueError("Không tìm thấy config xoay tiếp theo")
    else:
        # random toàn provider, hoặc country = random trong 1 nước
        servers = list_servers(proxy.vpn_provider or "nord")
        if strategy == "country" or rotate_cc:
            if not rotate_cc:
                raise ValueError(
                    "Xoay theo quốc gia cần rotate_country (vd kr, jp, us)"
                )
            servers = [
                s for s in servers if (s.country_code or "").lower() == rotate_cc
            ]
            if len(servers) < 2:
                raise ValueError(
                    f"Quốc gia '{rotate_cc}' cần ≥ 2 nhà máy UDP để xoay "
                    f"(hiện có {len(servers)})"
                )
        if len(servers) < 2:
            raise ValueError("Catalog nhà cung cấp cần ≥ 2 nhà máy để xoay ngẫu nhiên")
        candidates = [s for s in servers if s.filename != current_fn] or servers
        pick = random.choice(candidates)
        next_config = ensure_config_from_path(
            db, pick.path, country=pick.country_name
        )

    if not next_config:
        raise ValueError("Không chọn được server xoay tiếp theo")

    proxy.vpn_config_id = next_config.id
    # Cập nhật tên theo nhà máy mới (gọn, không theo file)
    fac = _factory_label(proxy, next_config)
    country = next_config.country or _meta_from_filename(next_config.filename or "")[1]
    if is_ugly_proxy_name(proxy.name) or " · " in (proxy.name or ""):
        proxy.name = suggest_proxy_name(
            proxy.vpn_provider or "nord", country, fac
        )
    proxy.status = ProxyStatus.ROTATING
    db.commit()

    try:
        docker_manager.restart_proxy_container(db, proxy)
        # Đợi OpenVPN + SOCKS sẵn sàng rồi mới check IP (tránh Malformed reply)
        result = check_ip_via_proxy(
            proxy,
            config_hint=next_config.filename,
            retries=8,
            delay_sec=4.0,
        )
        proxy.public_ip = result.ip
        proxy.country = result.country
        proxy.last_ip_check = datetime.utcnow()
        proxy.status = ProxyStatus.RUNNING
        proxy.error_message = None
        db.commit()
    except Exception as e:
        # Tunnel có thể vẫn đang lên — không bắt buộc fail cả rotate
        err = str(e)
        proxy.status = ProxyStatus.RUNNING
        proxy.error_message = (
            "Đã đổi server; IP chưa check được ngay "
            f"(thử lại nút IP sau vài giây). Chi tiết: {err}"
        )
        db.commit()
        # Không raise — xoay đã xong, chỉ check IP chưa kịp
        return build_proxy_out(proxy, next_config)

    return build_proxy_out(proxy, next_config)
