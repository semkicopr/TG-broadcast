from __future__ import annotations

from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class AccountStatus(str, PyEnum):
    NEW = "new"
    WARMING = "warming"
    ACTIVE = "active"
    FLOOD = "flood"
    BANNED = "banned"
    LOGGED_OUT = "logged_out"
    ERROR = "error"


class ProxyKind(str, PyEnum):
    RESIDENTIAL = "residential"
    MOBILE = "mobile"
    DATACENTER = "datacenter"
    UNKNOWN = "unknown"


class ProxyType(str, PyEnum):
    SOCKS5 = "socks5"
    SOCKS4 = "socks4"
    HTTP = "http"
    MTPROTO = "mtproto"


class Proxy(Base):
    __tablename__ = "proxies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type: Mapped[str] = mapped_column(String(16), default=ProxyType.SOCKS5.value)
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int] = mapped_column(Integer)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # MTProto-specific secret (hex). Not used for socks/http.
    secret: Mapped[str | None] = mapped_column(String(255), nullable=True)
    kind: Mapped[str] = mapped_column(String(16), default=ProxyKind.UNKNOWN.value)
    health_status: Mapped[str] = mapped_column(String(32), default="unknown")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    accounts: Mapped[list[Account]] = relationship(back_populates="proxy")

    __table_args__ = (UniqueConstraint("host", "port", "username", name="uq_proxy_hostportuser"),)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    session_path: Mapped[str] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(32), default=AccountStatus.NEW.value)
    is_donor: Mapped[bool] = mapped_column(Boolean, default=False)
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False)

    # Profile cache
    first_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    about: Mapped[str | None] = mapped_column(Text, nullable=True)
    telegram_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Fixed device metadata (set once at first connect, never changed)
    device_model: Mapped[str] = mapped_column(String(128), default="Samsung SM-G998B")
    system_version: Mapped[str] = mapped_column(String(64), default="SDK 33")
    app_version: Mapped[str] = mapped_column(String(32), default="10.13.3")
    lang_code: Mapped[str] = mapped_column(String(8), default="ru")
    system_lang_code: Mapped[str] = mapped_column(String(8), default="ru")

    # Operational
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Moscow")
    active_hours: Mapped[str] = mapped_column(String(16), default="09:00-23:00")
    warmup_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    flood_wait_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    proxy_id: Mapped[int | None] = mapped_column(ForeignKey("proxies.id"), nullable=True)
    proxy: Mapped[Proxy | None] = relationship(back_populates="accounts")

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class AccountAction(Base):
    __tablename__ = "account_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    action_type: Mapped[str] = mapped_column(String(32))  # send/read/typing/online/...
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class SendLog(Base):
    __tablename__ = "send_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True, nullable=True)
    campaign_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    target: Mapped[str | None] = mapped_column(String(255), nullable=True)
    result: Mapped[str] = mapped_column(String(32))  # sent/failed/skipped/flood
    error_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    rendered_text: Mapped[str | None] = mapped_column(Text, nullable=True)
