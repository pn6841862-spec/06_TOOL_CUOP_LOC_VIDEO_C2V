"""Settings API — keys VPN + proxy local + LAN + API key."""

from fastapi import APIRouter

from app.config import settings
from app.docker_manager import docker_manager, get_lan_ip
from app.schemas import SettingsOut, SettingsUpdate
from app.settings_store import save_env_settings

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _settings_out() -> SettingsOut:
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


@router.get("", response_model=SettingsOut)
def get_settings():
    return _settings_out()


@router.patch("", response_model=SettingsOut)
def update_settings(data: SettingsUpdate):
    if data.vpn_username is not None:
        settings.vpn_username = data.vpn_username
    if data.vpn_password is not None:
        settings.vpn_password = data.vpn_password
    if data.surfshark_vpn_username is not None:
        settings.surfshark_vpn_username = data.surfshark_vpn_username
    if data.surfshark_vpn_password is not None:
        settings.surfshark_vpn_password = data.surfshark_vpn_password
    if data.pia_vpn_username is not None:
        settings.pia_vpn_username = data.pia_vpn_username
    if data.pia_vpn_password is not None:
        settings.pia_vpn_password = data.pia_vpn_password
    if data.express_vpn_username is not None:
        settings.express_vpn_username = data.express_vpn_username
    if data.express_vpn_password is not None:
        settings.express_vpn_password = data.express_vpn_password
    if data.default_proxy_user is not None:
        settings.default_proxy_user = data.default_proxy_user
    if data.default_proxy_pass is not None:
        settings.default_proxy_pass = data.default_proxy_pass
    if data.allow_lan is not None:
        settings.allow_lan = data.allow_lan
    if data.api_key is not None:
        settings.api_key = data.api_key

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
        api_key=settings.api_key or None,
    )
    return _settings_out()
