"""Catalog API: Provider → Country → Factory (UDP) + tạo proxy (one-shot)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api_jobs import job_to_dict, submit_job
from app.database import SessionLocal, get_db
from app.docker_manager import serialize_rotate_pool
from app.models import ProxyMode, ProxyPool, VpnConfig
from app.ovpn_catalog import (
    PROVIDER_DISPLAY,
    list_countries,
    list_factories,
    list_providers_available,
    list_servers,
)
from app.schemas import (
    CatalogCountryOut,
    CatalogCreateRequest,
    CatalogCreateResponse,
    CatalogFactoryOut,
    CatalogProviderOut,
    ProxyOut,
)
from app.services.rotator import schedule_rotate
from app.services.vpn_service import (
    build_proxy_out,
    create_proxies_from_catalog,
    start_proxy,
)

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


def _normalize_provider(provider: str) -> str:
    pid = (provider or "").strip().lower()
    aliases = {
        "nordvpn": "nord",
        "pia": "pia",
        "private internet access": "pia",
        "expressvpn": "express",
        "express": "express",
        "surfshark": "surfshark",
        "nord": "nord",
    }
    pid = aliases.get(pid, pid)
    if pid not in PROVIDER_DISPLAY:
        raise HTTPException(
            400,
            f"Provider không hợp lệ: {provider}. "
            f"Dùng: {', '.join(PROVIDER_DISPLAY.keys())}",
        )
    return pid


@router.get("/providers", response_model=list[CatalogProviderOut])
def api_list_providers():
    """Danh sách nhà cung cấp VPN + số nhà máy UDP."""
    return [
        CatalogProviderOut(id=pid, label=label, server_count=count)
        for pid, label, count in list_providers_available()
    ]


@router.get("/{provider}/countries", response_model=list[CatalogCountryOut])
def api_list_countries(provider: str):
    """Quốc gia theo nhà cung cấp."""
    pid = _normalize_provider(provider)
    return [
        CatalogCountryOut(code=code, name=name, factory_count=n)
        for code, name, n in list_countries(pid)
    ]


@router.get("/{provider}/factories", response_model=list[CatalogFactoryOut])
def api_list_factories(
    provider: str,
    country: str | None = Query(
        None,
        description="Mã quốc gia (vd jp, us). Bỏ trống = tất cả.",
    ),
):
    """Nhà máy UDP. Có thể lọc theo country=jp."""
    pid = _normalize_provider(provider)
    if country:
        servers = list_factories(pid, country)
    else:
        servers = list_servers(pid)
    return [
        CatalogFactoryOut(
            factory_id=s.factory_id,
            display_name=s.display_name,
            country_code=s.country_code,
            country_name=s.country_name,
            filename=s.filename,
            path=s.path,
        )
        for s in servers
    ]


def _resolve_entries(pid: str, data: CatalogCreateRequest) -> list[dict]:
    servers = list_servers(pid)
    by_id = {s.factory_id.lower(): s for s in servers}
    by_path = {s.path.replace("\\", "/").lower(): s for s in servers}

    entries: list[dict] = []
    missing: list[str] = []

    for item in data.factories:
        found = None
        if item.factory_id:
            found = by_id.get(item.factory_id.lower())
        if not found and item.path:
            key = item.path.replace("\\", "/").lower()
            found = by_path.get(key)
            if not found:
                name = item.path.replace("\\", "/").rsplit("/", 1)[-1].lower()
                for s in servers:
                    if s.filename.lower() == name:
                        found = s
                        break
        if not found:
            missing.append(item.factory_id or item.path or "?")
            continue
        entries.append(
            {
                "path": found.path,
                "factory_id": found.factory_id,
                "country_name": item.country_name or found.country_name,
                "country_code": found.country_code,
                "display_name": item.display_name or found.display_name,
            }
        )

    if missing:
        raise HTTPException(
            404,
            f"Không tìm thấy nhà máy: {', '.join(missing[:8])}"
            + ("…" if len(missing) > 8 else ""),
        )
    if not entries:
        raise HTTPException(400, "Không có nhà máy hợp lệ để tạo proxy")
    return entries


@router.post("/create", response_model=CatalogCreateResponse)
def api_create_from_catalog(data: CatalogCreateRequest, db: Session = Depends(get_db)):
    """
    Tạo proxy từ catalog (giống UI). Có thể set xoay + auto_start một phát.

    Ví dụ xoay trong Hàn Quốc + bật:
    {
      "provider": "nord",
      "factories": [{"factory_id": "..."}],
      "mode": "rotate",
      "rotate_strategy": "country",
      "rotate_country": "kr",
      "rotate_interval_seconds": 300,
      "auto_start": true
    }
    """
    pid = _normalize_provider(data.provider)
    strategy = (data.rotate_strategy or "random").lower()
    if strategy not in ("random", "country", "pool"):
        raise HTTPException(400, "rotate_strategy phải là random | country | pool")

    rotate_cc = (data.rotate_country or "").strip().lower() or None
    if data.mode == ProxyMode.ROTATE and strategy == "country" and not rotate_cc:
        # suy từ factory đầu nếu cùng nước
        entries_peek = _resolve_entries(pid, data)
        codes = {e.get("country_code", "").lower() for e in entries_peek}
        codes.discard("")
        if len(codes) == 1:
            rotate_cc = next(iter(codes))
        else:
            raise HTTPException(
                400,
                "rotate_strategy=country cần rotate_country (vd kr) "
                "hoặc mọi factory cùng một nước",
            )

    if data.mode == ProxyMode.ROTATE and strategy == "country" and rotate_cc:
        n = len(list_factories(pid, rotate_cc))
        if n < 2:
            raise HTTPException(
                400,
                f"Quốc gia '{rotate_cc}' chỉ có {n} nhà máy — "
                "cần ≥ 2 để xoay trong nước (hoặc dùng random/pool).",
            )

    entries = _resolve_entries(pid, data)

    try:
        created = create_proxies_from_catalog(
            db, pid, entries, unique_auth=data.unique_auth
        )
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e

    # Áp mode / rotate lên từng proxy vừa tạo
    out_proxies: list[ProxyOut] = []
    for p_out in created:
        proxy = db.query(ProxyPool).filter(ProxyPool.id == p_out.id).first()
        if not proxy:
            continue
        proxy.mode = data.mode
        if data.mode == ProxyMode.ROTATE:
            proxy.rotate_strategy = strategy
            proxy.rotate_country = rotate_cc
            if data.rotate_interval_seconds is not None:
                sec = max(30, int(data.rotate_interval_seconds))
                proxy.rotate_interval_seconds = sec
                proxy.rotate_interval_minutes = max(1, (sec + 59) // 60)
            if data.rotate_pool is not None:
                proxy.rotate_pool_json = serialize_rotate_pool(data.rotate_pool)
            elif strategy == "pool" and len(entries) >= 2:
                proxy.rotate_pool_json = serialize_rotate_pool(entries)
                proxy.rotate_strategy = "pool"
        else:
            proxy.rotate_country = None
        db.commit()
        db.refresh(proxy)
        vpn = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
        out_proxies.append(build_proxy_out(proxy, vpn))

    started: list[int] = []
    start_errors: list[dict] = []
    jobs: list[dict] = []

    if data.auto_start:
        for p in out_proxies:
            pid_ = p.id
            if data.async_start:

                def _make_fn(proxy_id: int):
                    def _fn():
                        s = SessionLocal()
                        try:
                            result = start_proxy(s, proxy_id)
                            row = (
                                s.query(ProxyPool)
                                .filter(ProxyPool.id == proxy_id)
                                .first()
                            )
                            if row and row.mode == ProxyMode.ROTATE:
                                schedule_rotate(row)
                            return result.model_dump(mode="json")
                        finally:
                            s.close()

                    return _fn

                job = submit_job(f"start:{pid_}", _make_fn(pid_))
                jobs.append(job_to_dict(job))
            else:
                try:
                    result = start_proxy(db, pid_)
                    row = db.query(ProxyPool).filter(ProxyPool.id == pid_).first()
                    if row and row.mode == ProxyMode.ROTATE:
                        schedule_rotate(row)
                    started.append(pid_)
                    for i, op in enumerate(out_proxies):
                        if op.id == pid_:
                            out_proxies[i] = result
                            break
                except Exception as e:
                    start_errors.append({"id": pid_, "error": str(e)})

    return CatalogCreateResponse(
        proxies=out_proxies,
        started=started,
        start_errors=start_errors,
        jobs=jobs,
    )
