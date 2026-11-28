from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import VpnConfigOut
from app.services.vpn_service import import_ovpn_file

router = APIRouter(prefix="/api/configs", tags=["configs"])


@router.get("", response_model=list[VpnConfigOut])
def list_configs(db: Session = Depends(get_db)):
    from app.models import VpnConfig

    return db.query(VpnConfig).order_by(VpnConfig.created_at.desc()).all()


@router.post("/import", response_model=VpnConfigOut)
async def import_config(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(400, "No filename provided")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Empty file")
    try:
        return import_ovpn_file(content, file.filename, db)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/import-bulk", response_model=list[VpnConfigOut])
async def import_bulk(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    results = []
    for file in files:
        if not file.filename:
            continue
        content = await file.read()
        if content:
            try:
                results.append(import_ovpn_file(content, file.filename, db))
            except ValueError:
                pass
    return results


@router.delete("/{config_id}")
def delete_config(config_id: int, db: Session = Depends(get_db)):
    from app.models import ProxyPool, VpnConfig
    from pathlib import Path

    config = db.query(VpnConfig).filter(VpnConfig.id == config_id).first()
    if not config:
        raise HTTPException(404, "Config not found")

    in_use = db.query(ProxyPool).filter(ProxyPool.vpn_config_id == config_id).count()
    if in_use > 0:
        raise HTTPException(400, f"Config is used by {in_use} proxy(s)")

    path = Path(config.filepath)
    if path.exists():
        path.unlink()

    db.delete(config)
    db.commit()
    return {"ok": True}
