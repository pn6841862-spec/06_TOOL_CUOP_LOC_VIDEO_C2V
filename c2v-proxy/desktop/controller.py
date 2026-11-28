import desktop  # noqa: F401 — setup sys.path

from datetime import datetime

from app.config import settings
from app.settings_store import load_env_file, save_env_settings
from app.database import SessionLocal
from app.docker_manager import (
    docker_manager,
    get_lan_ip,
    serialize_rotate_ids,
    serialize_rotate_pool,
)
from app.models import ProxyMode, ProxyPool, ProxyStatus, VpnConfig
from app.schemas import ProxyOut, ProxyUpdate, SettingsOut
from app.services.ip_checker import check_ip_via_proxy
from app.services.rotator import schedule_rotate, unschedule_rotate
from app.services.vpn_service import (
    apply_proxy_vpn_update,
    build_proxy_out,
    bulk_create_proxies_from_configs,
    configs_missing_proxy_count,
    create_proxies_from_catalog,
    import_ovpn_file,
    is_ugly_proxy_name,
    restart_proxy,
    rotate_proxy,
    start_proxy,
    stop_proxy,
    suggest_proxy_name,
    _factory_label,
    _meta_from_filename,
)


class AppController:
    def get_settings(self) -> SettingsOut:
        return SettingsOut(
            vpn_username_set=bool(settings.vpn_username),
            vpn_password_set=bool(settings.vpn_password),
            surfshark_vpn_username_set=bool(settings.surfshark_vpn_username),
            surfshark_vpn_password_set=bool(settings.surfshark_vpn_password),
            pia_vpn_username_set=bool(settings.pia_vpn_username),
            pia_vpn_password_set=bool(settings.pia_vpn_password),
            express_vpn_username_set=bool(settings.express_vpn_username),
            express_vpn_password_set=bool(settings.express_vpn_password),
            default_proxy_user=settings.default_proxy_user,
            default_proxy_pass=settings.default_proxy_pass,
            allow_lan=settings.allow_lan,
            lan_ip=get_lan_ip(),
            docker_available=docker_manager.is_available(),
            base_port=settings.base_port,
            api_key_set=bool((settings.api_key or "").strip()),
        )

    def update_settings(
        self,
        vpn_username: str | None = None,
        vpn_password: str | None = None,
        surfshark_vpn_username: str | None = None,
        surfshark_vpn_password: str | None = None,
        pia_vpn_username: str | None = None,
        pia_vpn_password: str | None = None,
        express_vpn_username: str | None = None,
        express_vpn_password: str | None = None,
        default_proxy_user: str | None = None,
        default_proxy_pass: str | None = None,
        allow_lan: bool | None = None,
    ) -> SettingsOut:
        if vpn_username is not None:
            settings.vpn_username = vpn_username
        if vpn_password is not None:
            settings.vpn_password = vpn_password
        if surfshark_vpn_username is not None:
            settings.surfshark_vpn_username = surfshark_vpn_username
        if surfshark_vpn_password is not None:
            settings.surfshark_vpn_password = surfshark_vpn_password
        if pia_vpn_username is not None:
            settings.pia_vpn_username = pia_vpn_username
        if pia_vpn_password is not None:
            settings.pia_vpn_password = pia_vpn_password
        if express_vpn_username is not None:
            settings.express_vpn_username = express_vpn_username
        if express_vpn_password is not None:
            settings.express_vpn_password = express_vpn_password
        if default_proxy_user is not None:
            settings.default_proxy_user = default_proxy_user
        if default_proxy_pass is not None:
            settings.default_proxy_pass = default_proxy_pass
        if allow_lan is not None:
            settings.allow_lan = allow_lan

        save_env_settings(
            vpn_username=settings.vpn_username or None,
            vpn_password=settings.vpn_password or None,
            surfshark_vpn_username=settings.surfshark_vpn_username or None,
            surfshark_vpn_password=settings.surfshark_vpn_password or None,
            pia_vpn_username=settings.pia_vpn_username or None,
            pia_vpn_password=settings.pia_vpn_password or None,
            express_vpn_username=settings.express_vpn_username or None,
            express_vpn_password=settings.express_vpn_password or None,
            default_proxy_user=settings.default_proxy_user,
            default_proxy_pass=settings.default_proxy_pass,
            allow_lan=settings.allow_lan,
        )
        return self.get_settings()

    def list_configs(self) -> list[VpnConfig]:
        db = SessionLocal()
        try:
            return db.query(VpnConfig).order_by(VpnConfig.created_at.desc()).all()
        finally:
            db.close()

    def sync_proxy_statuses(self):
        from app.models import ProxyStatus

        db = SessionLocal()
        try:
            changed = False
            for proxy in db.query(ProxyPool).all():
                if not proxy.container_name:
                    continue
                cs = docker_manager.get_container_status(proxy)
                if cs == "running" and proxy.status != ProxyStatus.RUNNING:
                    proxy.status = ProxyStatus.RUNNING
                    changed = True
                elif cs in ("exited", "dead", "stopped") and proxy.status in (
                    ProxyStatus.RUNNING,
                    ProxyStatus.STARTING,
                    ProxyStatus.ERROR,
                ):
                    hint = docker_manager.diagnose_vpn_failure(proxy)
                    proxy.status = ProxyStatus.ERROR if hint else ProxyStatus.STOPPED
                    if hint:
                        proxy.error_message = hint
                    changed = True
                elif cs == "restarting":
                    proxy.status = ProxyStatus.ERROR
                    hint = docker_manager.diagnose_vpn_failure(proxy)
                    proxy.error_message = hint or (
                        "VPN không kết nối được — có thể key sai/hết hạn hoặc server lỗi"
                    )
                    changed = True
            if changed:
                db.commit()
        finally:
            db.close()

    def load_dashboard_data(self) -> tuple[list, object]:
        """Load proxies + settings in one call for background refresh."""
        self.sync_proxy_statuses()
        proxies = self.list_proxies()
        settings = self.get_settings()
        return proxies, settings

    def list_proxies(self) -> list[ProxyOut]:
        db = SessionLocal()
        try:
            proxies = db.query(ProxyPool).order_by(ProxyPool.port).all()
            result = []
            dirty = False
            for proxy in proxies:
                vpn_config = (
                    db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
                )
                if not vpn_config:
                    continue
                if is_ugly_proxy_name(proxy.name):
                    fac = _factory_label(proxy, vpn_config)
                    country = (
                        vpn_config.country
                        or _meta_from_filename(vpn_config.filename or "")[1]
                    )
                    proxy.name = suggest_proxy_name(
                        proxy.vpn_provider or "nord", country, fac
                    )
                    dirty = True
                result.append(build_proxy_out(proxy, vpn_config))
            if dirty:
                db.commit()
            return result
        finally:
            db.close()

    def import_configs(self, file_paths: list[str]) -> int:
        db = SessionLocal()
        count = 0
        try:
            for path in file_paths:
                content = open(path, "rb").read()
                import_ovpn_file(content, path.split("/")[-1].split("\\")[-1], db)
                count += 1
            return count
        finally:
            db.close()

    def missing_proxy_config_count(self) -> int:
        db = SessionLocal()
        try:
            return configs_missing_proxy_count(db)
        finally:
            db.close()

    def bulk_create_proxies(self, allow_duplicate: bool = False) -> tuple[list[ProxyOut], int]:
        db = SessionLocal()
        try:
            return bulk_create_proxies_from_configs(db, allow_duplicate=allow_duplicate)
        finally:
            db.close()

    def create_proxies_from_catalog(
        self, provider: str, entries: list[dict]
    ) -> list[ProxyOut]:
        db = SessionLocal()
        try:
            return create_proxies_from_catalog(db, provider, entries, unique_auth=True)
        finally:
            db.close()

    def start_proxy(self, proxy_id: int) -> ProxyOut:
        db = SessionLocal()
        try:
            result = start_proxy(db, proxy_id)
            proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
            if proxy and proxy.mode == ProxyMode.ROTATE:
                schedule_rotate(proxy)
            return result
        finally:
            db.close()

    def stop_proxy(self, proxy_id: int) -> ProxyOut:
        unschedule_rotate(proxy_id)
        db = SessionLocal()
        try:
            return stop_proxy(db, proxy_id)
        finally:
            db.close()

    def restart_proxy(self, proxy_id: int) -> ProxyOut:
        db = SessionLocal()
        try:
            return restart_proxy(db, proxy_id)
        finally:
            db.close()

    def rotate_proxy(self, proxy_id: int) -> ProxyOut:
        db = SessionLocal()
        try:
            return rotate_proxy(db, proxy_id)
        finally:
            db.close()

    def check_ip(self, proxy_id: int) -> ProxyOut:
        db = SessionLocal()
        try:
            proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
            if not proxy:
                raise ValueError("Proxy not found")
            vpn_config = (
                db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
            )
            hint = vpn_config.filename if vpn_config else None
            try:
                result = check_ip_via_proxy(
                    proxy, config_hint=hint, retries=4, delay_sec=3.0
                )
            except Exception as e:
                explained = docker_manager.explain_check_ip_failure(proxy, e)
                raise ValueError(explained) from e
            proxy.public_ip = result.ip
            proxy.country = result.country
            proxy.last_ip_check = datetime.utcnow()
            proxy.error_message = None
            db.commit()
            return build_proxy_out(proxy, vpn_config)
        finally:
            db.close()

    def delete_proxy(self, proxy_id: int):
        unschedule_rotate(proxy_id)
        db = SessionLocal()
        try:
            proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
            if not proxy:
                raise ValueError("Proxy not found")
            if proxy.status.value != "stopped":
                stop_proxy(db, proxy_id)
            db.delete(proxy)
            db.commit()
        finally:
            db.close()

    def delete_proxies(self, proxy_ids: list[int]) -> tuple[int, int]:
        deleted = 0
        errors = 0
        for proxy_id in proxy_ids:
            try:
                self.delete_proxy(proxy_id)
                deleted += 1
            except Exception:
                errors += 1
        return deleted, errors

    def update_proxy(self, proxy_id: int, data: ProxyUpdate) -> ProxyOut:
        db = SessionLocal()
        try:
            proxy = db.query(ProxyPool).filter(ProxyPool.id == proxy_id).first()
            if not proxy:
                raise ValueError("Proxy not found")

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
                    proxy.rotate_interval_seconds = max(
                        30, data.rotate_interval_minutes * 60
                    )
            if data.rotate_interval_seconds is not None:
                proxy.rotate_interval_seconds = max(30, data.rotate_interval_seconds)
                proxy.rotate_interval_minutes = max(
                    1, (data.rotate_interval_seconds + 59) // 60
                )
            if data.rotate_strategy is not None:
                proxy.rotate_strategy = data.rotate_strategy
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
            # User/pass proxy nằm trong env container — đang chạy thì phải tạo lại
            if was_running and auth_changed:
                restart_proxy(db, proxy_id)
                db.refresh(proxy)

            if proxy.mode == ProxyMode.ROTATE:
                schedule_rotate(proxy)
            else:
                unschedule_rotate(proxy_id)

            vpn_config = (
                db.query(VpnConfig).filter(VpnConfig.id == proxy.vpn_config_id).first()
            )
            return build_proxy_out(proxy, vpn_config)
        finally:
            db.close()

    def start_all(self) -> tuple[int, int]:
        db = SessionLocal()
        ok, err = 0, 0
        try:
            for proxy in db.query(ProxyPool).all():
                try:
                    start_proxy(db, proxy.id)
                    p = db.query(ProxyPool).filter(ProxyPool.id == proxy.id).first()
                    if p and p.mode == ProxyMode.ROTATE:
                        schedule_rotate(p)
                    ok += 1
                except Exception:
                    err += 1
            return ok, err
        finally:
            db.close()

    def stop_all(self):
        """Đóng tất cả proxy ngay (kill song song) — dùng khi thoát app / Stop all."""
        db = SessionLocal()
        try:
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
        finally:
            db.close()
