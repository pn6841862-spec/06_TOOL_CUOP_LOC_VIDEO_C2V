from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.models import ProxyMode, ProxyStatus


class VpnConfigOut(BaseModel):
    id: int
    name: str
    filename: str
    country: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ProxyCreate(BaseModel):
    name: str
    vpn_config_id: int
    port: Optional[int] = None
    mode: ProxyMode = ProxyMode.STATIC
    rotate_interval_minutes: int = 10
    rotate_interval_seconds: Optional[int] = None
    rotate_strategy: str = "random"
    rotate_config_ids: Optional[list[int]] = None
    rotate_pool: Optional[list[dict]] = None
    rotate_country: Optional[str] = None
    proxy_username: Optional[str] = None
    proxy_password: Optional[str] = None
    allow_lan: Optional[bool] = None
    vpn_provider: Optional[str] = None
    vpn_username: Optional[str] = None
    vpn_password: Optional[str] = None


class ProxyUpdate(BaseModel):
    name: Optional[str] = None
    vpn_config_id: Optional[int] = None
    mode: Optional[ProxyMode] = None
    rotate_interval_minutes: Optional[int] = None
    rotate_interval_seconds: Optional[int] = None
    rotate_strategy: Optional[str] = None
    rotate_config_ids: Optional[list[int]] = None
    rotate_pool: Optional[list[dict]] = None
    rotate_country: Optional[str] = None
    proxy_username: Optional[str] = None
    proxy_password: Optional[str] = None
    allow_lan: Optional[bool] = None
    vpn_provider: Optional[str] = None
    vpn_username: Optional[str] = None
    vpn_password: Optional[str] = None


class ProxyOut(BaseModel):
    id: int
    name: str
    vpn_config_id: int
    vpn_config_name: str
    port: int
    status: ProxyStatus
    mode: ProxyMode
    rotate_interval_minutes: int
    rotate_interval_seconds: int = 600
    rotate_strategy: str = "random"
    rotate_config_ids: Optional[list[int]] = None
    rotate_pool: Optional[list[dict]] = None
    rotate_country: Optional[str] = None
    proxy_username: str
    proxy_password: str
    allow_lan: bool
    vpn_provider: str
    vpn_provider_label: str
    vpn_username: Optional[str] = None
    vpn_password: Optional[str] = None
    config_country: Optional[str] = None
    config_country_code: Optional[str] = None
    factory_label: Optional[str] = None
    public_ip: Optional[str] = None
    country: Optional[str] = None
    error_message: Optional[str] = None
    local_address: str
    lan_address: str
    http_port: int
    http_local_address: str
    http_lan_address: str
    proxy_url: str
    gpm_proxy_url: str
    http_proxy_url: str
    gpm_http_proxy_url: str
    uptime_seconds: Optional[int] = None
    started_at: Optional[datetime] = None
    last_ip_check: Optional[datetime] = None

    model_config = {"from_attributes": True}


class IpCheckResult(BaseModel):
    ip: str
    country: Optional[str] = None
    city: Optional[str] = None


class SettingsOut(BaseModel):
    vpn_username_set: bool
    vpn_password_set: bool
    surfshark_vpn_username_set: bool
    surfshark_vpn_password_set: bool
    pia_vpn_username_set: bool = False
    pia_vpn_password_set: bool = False
    express_vpn_username_set: bool = False
    express_vpn_password_set: bool = False
    default_proxy_user: str
    default_proxy_pass: str
    allow_lan: bool
    lan_ip: str
    docker_available: bool
    base_port: int
    api_key_set: bool = False


class SettingsUpdate(BaseModel):
    vpn_username: Optional[str] = None
    vpn_password: Optional[str] = None
    surfshark_vpn_username: Optional[str] = None
    surfshark_vpn_password: Optional[str] = None
    pia_vpn_username: Optional[str] = None
    pia_vpn_password: Optional[str] = None
    express_vpn_username: Optional[str] = None
    express_vpn_password: Optional[str] = None
    default_proxy_user: Optional[str] = None
    default_proxy_pass: Optional[str] = None
    allow_lan: Optional[bool] = None
    api_key: Optional[str] = None


class BulkCreateRequest(BaseModel):
    config_ids: list[int] = Field(..., min_length=1, max_length=20)
    start_port: Optional[int] = None


class CatalogProviderOut(BaseModel):
    id: str
    label: str
    server_count: int


class CatalogCountryOut(BaseModel):
    code: str
    name: str
    factory_count: int


class CatalogFactoryOut(BaseModel):
    factory_id: str
    display_name: str
    country_code: str
    country_name: str
    filename: str
    path: str


class CatalogCreateItem(BaseModel):
    """Một nhà máy UDP cần tạo proxy."""
    factory_id: Optional[str] = None
    path: Optional[str] = None
    country_code: Optional[str] = None
    country_name: Optional[str] = None
    display_name: Optional[str] = None


class CatalogCreateRequest(BaseModel):
    """Tạo proxy từ catalog — có thể xoay + start một phát."""
    provider: str = Field(..., description="nord | surfshark | pia | express")
    factories: list[CatalogCreateItem] = Field(..., min_length=1, max_length=50)
    unique_auth: bool = True
    mode: ProxyMode = ProxyMode.STATIC
    rotate_strategy: str = Field(
        "random",
        description="random | country | pool",
    )
    rotate_country: Optional[str] = Field(
        None,
        description="Mã nước (vd kr) khi rotate_strategy=country",
    )
    rotate_interval_seconds: Optional[int] = 600
    rotate_pool: Optional[list[dict]] = None
    auto_start: bool = False
    async_start: bool = Field(
        False,
        description="Nếu auto_start: trả job thay vì chờ start xong",
    )


class CatalogCreateResponse(BaseModel):
    proxies: list[ProxyOut]
    started: list[int] = []
    start_errors: list[dict] = []
    jobs: list[dict[str, Any]] = []


class BulkDeleteRequest(BaseModel):
    ids: list[int] = Field(..., min_length=1, max_length=200)


class BulkDeleteResult(BaseModel):
    deleted: int
    errors: int
    failed_ids: list[int] = []


class SyncStatusResult(BaseModel):
    changed: int
    proxies: list[ProxyOut]


class JobOut(BaseModel):
    id: str
    kind: str
    status: str
    created_at: str
    finished_at: Optional[str] = None
    result: Any = None
    error: Optional[str] = None
