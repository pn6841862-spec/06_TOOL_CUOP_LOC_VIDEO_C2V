from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api_jobs import get_job, job_to_dict, submit_job
from app.database import SessionLocal, get_db
from app.docker_manager import docker_manager, serialize_rotate_ids, serialize_rotate_pool
from app.models import ProxyMode, ProxyPool, ProxyStatus, VpnConfig
from app.schemas import (
    BulkCreateRequest,
    BulkDeleteRequest,
    BulkDeleteResult,
    ProxyCreate,
    ProxyOut,
    ProxyUpdate,
    SyncStatusResult,
)
from app.services.ip_checker import update_proxy_ip
from app.services.rotator import schedule_rotate, unschedule_rotate
from app.services.vpn_service import (
    apply_proxy_vpn_update,
    build_proxy_out,
    get_next_free_port,
    restart_proxy,
    rotate_proxy,
    start_proxy,
    stop_proxy,
)
from app.vpn_credentials import guess_vpn_provider_from_filename
from app.config import settings

router = APIRouter(prefix="/api/proxies", tags=["proxies"])


@router.get("", response_model=list[ProxyOut])
def list_proxies(
    db: Session = Depends(get_db),
    provider: str | None = Query(None, description="nord|surfshark|pia|express"),
    status: str | None = Query(None, description="running|stopped|error|…"),
    country: str | None = Query(None, description="Mã hoặc tên nước (jp, Korea…)"),
):
    q = db.query(ProxyPool).order_by(ProxyPool.port)
    if provider:
        q = q.filter(ProxyPool.vpn_provider == provider.strip().lower())
    if status:
        try:
            st = ProxyStatus(status.strip().lower())
            q = q.filter(ProxyPool.status == st)
        except ValueError:
            raise HTTPException(400, f"status không hợp lệ: {status}")
    proxies = q.all()
    result = []
    cc_filter = (country or "").strip().lower()
    for proxy in proxies:
        vpn_config = (
            db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
        )
        if not vpn_config:
            continue
        out = build_proxy_out(proxy, vpn_config)
        if cc_filter:
            hay = " ".join(
                [
                    (out.config_country_code or ""),
                    (out.config_country or ""),
                    (out.country or ""),
                    (out.rotate_country or ""),
                ]
            ).lower()
            if cc_filter not in hay:
                continue
        result.append(out)
    return result


@router.post("", response_model=ProxyOut)
def create_proxy(data: ProxyCreate, db: Session = Depends(get_db)):
    vpn_config = (
        db.query(VpnConfig).filter(VpnConfig.id == data.vpn_config_id).first()
    )
    if not vpn_config:
        raise HTTPException(404, "VPN config not found")

    port = data.port or get_next_free_port(db)
    existing = db.query(ProxyPool).filter(ProxyPool.port == port).first()
    if existing:
        raise HTTPException(400, f"Port {port} already in use")

    proxy = ProxyPool(
        name=data.name,
        vpn_config_id=data.vpn_config_id,
        port=port,
        vpn_provider=data.vpn_provider or guess_vpn_provider_from_filename(vpn_config.filename),
        mode=data.mode,
        rotate_interval_minutes=data.rotate_interval_minutes,
        rotate_config_ids=serialize_rotate_ids(data.rotate_config_ids),
        proxy_username=data.proxy_username or settings.default_proxy_user,
        proxy_password=data.proxy_password or settings.default_proxy_pass,
        allow_lan=data.allow_lan if data.allow_lan is not None else settings.allow_lan,
    )
    db.add(proxy)
    db.commit()
    db.refresh(proxy)

    if proxy.mode == ProxyMode.ROTATE:
        schedule_rotate(proxy)

    return build_proxy_out(proxy, vpn_config)


@router.post("/bulk", response_model=list[ProxyOut])
def bulk_create(data: BulkCreateRequest, db: Session = Depends(get_db)):
    results = []
    port = data.start_port or get_next_free_port(db)

    for config_id in data.config_ids:
        vpn_config = db.query(VpnConfig).filter(VpnConfig.id == config_id).first()
        if not vpn_config:
            continue

        if db.query(ProxyPool).filter(ProxyPool.vpn_config_id == config_id).first():
            continue

        while db.query(ProxyPool).filter(ProxyPool.port == port).first():
            port += 1

        proxy = ProxyPool(
            name=vpn_config.name,
            vpn_config_id=config_id,
            port=port,
            vpn_provider=guess_vpn_provider_from_filename(vpn_config.filename),
            proxy_username=settings.default_proxy_user,
            proxy_password=settings.default_proxy_pass,
            allow_lan=settings.allow_lan,
        )
        db.add(proxy)
        db.commit()
        db.refresh(proxy)
        results.append(build_proxy_out(proxy, vpn_config))
        port += 1

    return results


def _sync_statuses(db: Session) -> int:
    changed = 0
    for proxy in db.query(ProxyPool).all():
        if not proxy.container_name:
            continue
        cs = docker_manager.get_container_status(proxy)
        if cs == "running" and proxy.status != ProxyStatus.RUNNING:
            proxy.status = ProxyStatus.RUNNING
            changed += 1
        elif cs in ("exited", "dead", "stopped") and proxy.status == ProxyStatus.RUNNING:
            proxy.status = ProxyStatus.STOPPED
            changed += 1
        elif cs == "restarting" and proxy.status != ProxyStatus.ERROR:
            proxy.status = ProxyStatus.ERROR
            proxy.error_message = (
                "VPN không kết nối được (thiếu credentials hoặc server lỗi)"
            )
            changed += 1
    if changed:
        db.commit()
    return changed


@router.post("/sync-status", response_model=SyncStatusResult)
def sync_status(db: Session = Depends(get_db)):
    """Đồng bộ status proxy với Docker container thật."""
    changed = _sync_statuses(db)
    proxies = list_proxies(db)
    return SyncStatusResult(changed=changed, proxies=proxies)


@router.post("/delete-bulk", response_model=BulkDeleteResult)
def delete_bulk(data: BulkDeleteRequest, db: Session = Depends(get_db)):
    """Xóa nhiều proxy theo danh sách id."""
    deleted = 0
    failed: list[int] = []
    for proxy_id in data.ids:
        proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
        if not proxy:
            failed.append(proxy_id)
            continue
        try:
            unschedule_rotate(proxy_id)
            if proxy.status == ProxyStatus.RUNNING:
                stop_proxy(db, proxy_id)
                proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
            if proxy:
                db.delete(proxy)
                db.commit()
                deleted += 1
        except Exception:
            db.rollback()
            failed.append(proxy_id)
    return BulkDeleteResult(deleted=deleted, errors=len(failed), failed_ids=failed)


@router.post("/start-all")
def start_all(db: Session = Depends(get_db)):
    proxies = db.query(ProxyPool).all()
    started = []
    errors = []
    for proxy in proxies:
        try:
            start_proxy(db, proxy.id)
            p = db.query(ProxyPool).filter(ProxyPool.id == proxy.id).first()
            if p and p.mode == ProxyMode.ROTATE:
                schedule_rotate(p)
            started.append(proxy.id)
        except Exception as e:
            errors.append({"id": proxy.id, "error": str(e)})
    return {"started": started, "errors": errors}


@router.post("/stop-all")
def stop_all(db: Session = Depends(get_db)):
    proxies = db.query(ProxyPool).all()
    for proxy in proxies:
        unschedule_rotate(proxy.id)
    docker_manager.kill_all_managed_containers()
    for proxy in proxies:
        proxy.container_id = None
        proxy.container_name = None
        proxy.status = ProxyStatus.STOPPED
        proxy.started_at = None
        proxy.error_message = None
    db.commit()
    return {"ok": True}


@router.get("/{proxy_id}", response_model=ProxyOut)
def get_proxy(proxy_id: int, db: Session = Depends(get_db)):
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise HTTPException(404, "Proxy not found")
    vpn_config = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
    return build_proxy_out(proxy, vpn_config)


@router.patch("/{proxy_id}", response_model=ProxyOut)
def update_proxy(proxy_id: int, data: ProxyUpdate, db: Session = Depends(get_db)):
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise HTTPException(404, "Proxy not found")

    was_running = proxy.status == ProxyStatus.RUNNING
    old_user = proxy.proxy_username
    old_pass = proxy.proxy_password
    old_lan = bool(proxy.allow_lan)

    if data.name is not None:
        proxy.name = data.name
    if data.vpn_config_id is not None:
        proxy.vpn_config_id = data.vpn_config_id
    if data.mode is not None:
        proxy.mode = data.mode
    if data.rotate_interval_minutes is not None:
        proxy.rotate_interval_minutes = data.rotate_interval_minutes
        if data.rotate_interval_seconds is None:
            proxy.rotate_interval_seconds = max(30, data.rotate_interval_minutes * 60)
    if data.rotate_interval_seconds is not None:
        proxy.rotate_interval_seconds = max(30, data.rotate_interval_seconds)
        proxy.rotate_interval_minutes = max(1, (data.rotate_interval_seconds + 59) // 60)
    if data.rotate_strategy is not None:
        proxy.rotate_strategy = data.rotate_strategy
    if data.rotate_country is not None:
        proxy.rotate_country = data.rotate_country.strip().lower() or None
    if data.rotate_config_ids is not None:
        proxy.rotate_config_ids = serialize_rotate_ids(data.rotate_config_ids)
    if data.rotate_pool is not None:
        proxy.rotate_pool_json = serialize_rotate_pool(data.rotate_pool)
    if data.proxy_username is not None:
        proxy.proxy_username = data.proxy_username
    if data.proxy_password is not None:
        proxy.proxy_password = data.proxy_password
    if data.allow_lan is not None:
        proxy.allow_lan = data.allow_lan
    apply_proxy_vpn_update(proxy, data)

    db.commit()
    db.refresh(proxy)

    auth_changed = (
        proxy.proxy_username != old_user
        or proxy.proxy_password != old_pass
        or bool(proxy.allow_lan) != old_lan
    )
    if was_running and auth_changed:
        try:
            return restart_proxy(db, proxy_id)
        except Exception as e:
            raise HTTPException(500, str(e)) from e

    if proxy.mode == ProxyMode.ROTATE:
        schedule_rotate(proxy)
    else:
        unschedule_rotate(proxy_id)

    vpn_config = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
    return build_proxy_out(proxy, vpn_config)


@router.delete("/{proxy_id}")
def delete_proxy(proxy_id: int, db: Session = Depends(get_db)):
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise HTTPException(404, "Proxy not found")

    unschedule_rotate(proxy_id)
    if proxy.status == ProxyStatus.RUNNING:
        stop_proxy(db, proxy_id)

    db.delete(proxy)
    db.commit()
    return {"ok": True}


def _http_from_value_error(exc: Exception) -> HTTPException:
    msg = str(exc)
    low = msg.lower()
    if "not found" in low:
        return HTTPException(404, msg)
    return HTTPException(500, msg)


@router.post("/{proxy_id}/start", response_model=None)
def proxy_start(
    proxy_id: int,
    db: Session = Depends(get_db),
    async_mode: bool = Query(False, alias="async", description="true = trả job_id"),
):
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise HTTPException(404, "Proxy not found")
    if proxy.status == ProxyStatus.RUNNING:
        vpn = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
        return build_proxy_out(proxy, vpn)

    if async_mode:

        def _fn():
            s = SessionLocal()
            try:
                result = start_proxy(s, proxy_id)
                row = s.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
                if row and row.mode == ProxyMode.ROTATE:
                    schedule_rotate(row)
                return result.model_dump(mode="json")
            finally:
                s.close()

        job = submit_job(f"start:{proxy_id}", _fn)
        return {"job_id": job.id, **job_to_dict(job)}

    try:
        result = start_proxy(db, proxy_id)
        proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
        if proxy and proxy.mode == ProxyMode.ROTATE:
            schedule_rotate(proxy)
        return result
    except ValueError as e:
        raise _http_from_value_error(e) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e


@router.post("/{proxy_id}/stop", response_model=ProxyOut)
def proxy_stop(proxy_id: int, db: Session = Depends(get_db)):
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise HTTPException(404, "Proxy not found")
    if proxy.status == ProxyStatus.STOPPED and not proxy.container_name:
        vpn = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
        return build_proxy_out(proxy, vpn)
    unschedule_rotate(proxy_id)
    try:
        return stop_proxy(db, proxy_id)
    except ValueError as e:
        raise _http_from_value_error(e) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e


@router.post("/{proxy_id}/restart", response_model=ProxyOut)
def proxy_restart(proxy_id: int, db: Session = Depends(get_db)):
    try:
        return restart_proxy(db, proxy_id)
    except ValueError as e:
        raise _http_from_value_error(e) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e


@router.post("/{proxy_id}/rotate", response_model=None)
def proxy_rotate(
    proxy_id: int,
    db: Session = Depends(get_db),
    async_mode: bool = Query(False, alias="async"),
):
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise HTTPException(404, "Proxy not found")
    if proxy.mode != ProxyMode.ROTATE:
        raise HTTPException(400, "Proxy is not in rotate mode")

    if async_mode:

        def _fn():
            s = SessionLocal()
            try:
                return rotate_proxy(s, proxy_id).model_dump(mode="json")
            finally:
                s.close()

        job = submit_job(f"rotate:{proxy_id}", _fn)
        return {"job_id": job.id, **job_to_dict(job)}

    try:
        return rotate_proxy(db, proxy_id)
    except ValueError as e:
        raise _http_from_value_error(e) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e


@router.post("/{proxy_id}/check-ip", response_model=ProxyOut)
async def proxy_check_ip(proxy_id: int, db: Session = Depends(get_db)):
    proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
    if not proxy:
        raise HTTPException(404, "Proxy not found")

    if proxy.status != ProxyStatus.RUNNING:
        raise HTTPException(400, "Proxy is not running")

    try:
        await update_proxy_ip(db, proxy)
    except Exception as e:
        proxy.error_message = str(e)
        db.commit()
        raise HTTPException(500, f"IP check failed: {e}") from e

    vpn_config = db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
    return build_proxy_out(proxy, vpn_config)
