from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

from app.paths import get_project_root

_ROOT = get_project_root()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "VPN Proxy Pool"
    data_dir: Path = _ROOT / "data"
    configs_dir: Path = _ROOT / "data" / "configs"
    db_path: Path = _ROOT / "data" / "vpn_proxy_pool.db"
    docker_image: str = "vpn-proxy-pool:v3"
    docker_network: str = "vpn-proxy-net"
    base_port: int = 30001
    host_bind: str = "0.0.0.0"
    vpn_username: str = ""
    vpn_password: str = ""
    surfshark_vpn_username: str = ""
    surfshark_vpn_password: str = ""
    pia_vpn_username: str = ""
    pia_vpn_password: str = ""
    express_vpn_username: str = ""
    express_vpn_password: str = ""
    default_proxy_user: str = "proxyuser"
    default_proxy_pass: str = "proxypass"
    allow_lan: bool = True
    api_key: str = ""
    ip_check_url: str = "https://api.ipify.org?format=json"
    ip_geo_url: str = "https://ipapi.co/{ip}/json/"


settings = Settings()
settings.configs_dir.mkdir(parents=True, exist_ok=True)
settings.data_dir.mkdir(parents=True, exist_ok=True)
