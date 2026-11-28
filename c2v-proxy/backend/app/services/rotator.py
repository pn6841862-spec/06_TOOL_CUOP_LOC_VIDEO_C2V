from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import ProxyMode, ProxyPool, ProxyStatus
from app.services.vpn_service import rotate_proxy

scheduler = BackgroundScheduler()


def _rotate_seconds(proxy: ProxyPool) -> int:
    sec = getattr(proxy, "rotate_interval_seconds", None)
    if sec and sec > 0:
        return max(30, int(sec))
    mins = proxy.rotate_interval_minutes or 10
    return max(30, int(mins) * 60)


def _rotate_job(proxy_id: int):
    db = SessionLocal()
    try:
        proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
        if not proxy or proxy.mode != ProxyMode.ROTATE:
            return
        if proxy.status not in (ProxyStatus.RUNNING, ProxyStatus.ERROR):
            return
        rotate_proxy(db, proxy_id)
    except Exception as e:
        proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
        if proxy:
            proxy.status = ProxyStatus.ERROR
            proxy.error_message = f"Rotate failed: {e}"
            db.commit()
    finally:
        db.close()


def schedule_rotate(proxy: ProxyPool):
    job_id = f"rotate_{proxy.id}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
    if proxy.mode == ProxyMode.ROTATE:
        seconds = _rotate_seconds(proxy)
        if seconds > 0:
            scheduler.add_job(
                _rotate_job,
                "interval",
                seconds=seconds,
                id=job_id,
                args=[proxy.id],
                replace_existing=True,
            )


def unschedule_rotate(proxy_id: int):
    job_id = f"rotate_{proxy_id}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)


def load_rotate_jobs():
    db = SessionLocal()
    try:
        proxies = (
            db.query(ProxyPool)
            .filter(ProxyPool.mode == ProxyMode.ROTATE)
            .filter(ProxyPool.status == ProxyStatus.RUNNING)
            .all()
        )
        for proxy in proxies:
            schedule_rotate(proxy)
    finally:
        db.close()


def start_scheduler():
    if not scheduler.running:
        scheduler.start()
        load_rotate_jobs()
