import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ProxyMode(str, enum.Enum):
    STATIC = "static"
    ROTATE = "rotate"


class ProxyStatus(str, enum.Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    ERROR = "error"
    ROTATING = "rotating"


class VpnConfig(Base):
    __tablename__ = "vpn_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    filepath: Mapped[str] = mapped_column(String(1024), nullable=False)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    proxies: Mapped[list["ProxyPool"]] = relationship(back_populates="vpn_config")


class ProxyPool(Base):
    __tablename__ = "proxy_pools"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    vpn_config_id: Mapped[int] = mapped_column(ForeignKey("vpn_configs.id"), nullable=False)
    port: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    container_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    container_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[ProxyStatus] = mapped_column(
        Enum(ProxyStatus), default=ProxyStatus.STOPPED
    )
    mode: Mapped[ProxyMode] = mapped_column(Enum(ProxyMode), default=ProxyMode.STATIC)
    rotate_interval_minutes: Mapped[int] = mapped_column(Integer, default=10)
    rotate_interval_seconds: Mapped[int] = mapped_column(Integer, default=600)
    rotate_strategy: Mapped[str] = mapped_column(String(16), default="random")
    rotate_config_ids: Mapped[str | None] = mapped_column(Text, nullable=True)
    rotate_pool_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    rotate_index: Mapped[int] = mapped_column(Integer, default=0)
    rotate_country: Mapped[str | None] = mapped_column(String(16), nullable=True)
    vpn_provider: Mapped[str] = mapped_column(String(32), default="nord")
    vpn_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vpn_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    proxy_username: Mapped[str] = mapped_column(String(128), default="proxyuser")
    proxy_password: Mapped[str] = mapped_column(String(128), default="proxypass")
    allow_lan: Mapped[bool] = mapped_column(Boolean, default=True)
    public_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_ip_check: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    vpn_config: Mapped["VpnConfig"] = relationship(back_populates="proxies")
