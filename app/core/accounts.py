"""Account management: Telethon client creation, import, health-check."""

from __future__ import annotations

import asyncio
import logging
import shutil
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from telethon import TelegramClient
from telethon.errors import (
    AuthKeyUnregisteredError,
    FloodWaitError,
    UserDeactivatedBanError,
    UserDeactivatedError,
)

from app.config import settings
from app.core.proxy import proxy_to_telethon
from app.db.models import Account, AccountStatus

log = logging.getLogger(__name__)


def session_path_for(phone: str) -> Path:
    safe = phone.lstrip("+").replace(" ", "")
    return settings.sessions_dir / f"{safe}.session"


def make_client(account: Account) -> TelegramClient:
    """Build a TelegramClient with the account's proxy and device metadata.

    Device params are fixed once per account and must not drift — so we always
    read them from the DB row.
    """
    proxy_arg = proxy_to_telethon(account.proxy)
    return TelegramClient(
        str(account.session_path),
        settings.telegram_api_id,
        settings.telegram_api_hash,
        proxy=proxy_arg,
        device_model=account.device_model,
        system_version=account.system_version,
        app_version=account.app_version,
        lang_code=account.lang_code,
        system_lang_code=account.system_lang_code,
        auto_reconnect=True,
        connection_retries=3,
    )


async def import_session_file(
    db: AsyncSession,
    phone: str,
    uploaded_bytes: bytes,
    proxy_id: int | None,
    device_model: str = "Samsung SM-G998B",
    system_version: str = "SDK 33",
    app_version: str = "10.13.3",
    lang_code: str = "ru",
    system_lang_code: str = "ru",
    is_donor: bool = False,
) -> Account:
    """Accept a user-uploaded .session file and register the account."""
    path = session_path_for(phone)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(uploaded_bytes)

    existing = (await db.execute(select(Account).where(Account.phone == phone))).scalar_one_or_none()
    if existing:
        existing.session_path = str(path)
        existing.proxy_id = proxy_id
        existing.device_model = device_model
        existing.system_version = system_version
        existing.app_version = app_version
        existing.lang_code = lang_code
        existing.system_lang_code = system_lang_code
        existing.is_donor = is_donor
        existing.status = AccountStatus.NEW.value
        await db.commit()
        return existing

    acc = Account(
        phone=phone,
        session_path=str(path),
        status=AccountStatus.NEW.value,
        proxy_id=proxy_id,
        device_model=device_model,
        system_version=system_version,
        app_version=app_version,
        lang_code=lang_code,
        system_lang_code=system_lang_code,
        is_donor=is_donor,
    )
    db.add(acc)
    await db.commit()
    await db.refresh(acc)
    return acc


async def delete_account(db: AsyncSession, account: Account) -> None:
    try:
        Path(account.session_path).unlink(missing_ok=True)
        journal = Path(account.session_path + "-journal")
        journal.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("Failed to delete session files for %s: %s", account.phone, exc)
    await db.delete(account)
    await db.commit()


async def health_check(db: AsyncSession, account: Account, connect_timeout: float = 15.0) -> str:
    """Connect, verify authorization, fetch profile. Update DB. Return new status string.

    Catches common Telethon errors and maps them to AccountStatus.
    """
    client = make_client(account)
    new_status = account.status
    error_text: str | None = None

    try:
        await asyncio.wait_for(client.connect(), timeout=connect_timeout)

        if not await client.is_user_authorized():
            new_status = AccountStatus.LOGGED_OUT.value
        else:
            me = await client.get_me()
            account.telegram_user_id = getattr(me, "id", None)
            account.first_name = getattr(me, "first_name", None)
            account.last_name = getattr(me, "last_name", None)
            account.username = getattr(me, "username", None)
            account.is_premium = bool(getattr(me, "premium", False))
            if account.status in {AccountStatus.NEW.value, AccountStatus.LOGGED_OUT.value}:
                new_status = AccountStatus.ACTIVE.value
            elif account.status == AccountStatus.ERROR.value:
                new_status = AccountStatus.ACTIVE.value

    except (AuthKeyUnregisteredError, UserDeactivatedError, UserDeactivatedBanError) as exc:
        new_status = AccountStatus.BANNED.value
        error_text = f"{type(exc).__name__}: {exc}"
    except FloodWaitError as exc:
        new_status = AccountStatus.FLOOD.value
        error_text = f"FloodWait {exc.seconds}s"
    except (asyncio.TimeoutError, ConnectionError, OSError) as exc:
        new_status = AccountStatus.ERROR.value
        error_text = f"{type(exc).__name__}: {exc}"
    except Exception as exc:  # noqa: BLE001 — last-resort classification
        new_status = AccountStatus.ERROR.value
        error_text = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            await client.disconnect()
        except Exception:  # noqa: BLE001
            pass

    account.status = new_status
    account.last_error = error_text
    account.last_checked_at = datetime.utcnow()
    await db.commit()
    return new_status


async def health_check_all(db: AsyncSession) -> dict[int, str]:
    """Run health-check across all accounts. Sequential to avoid hammering a single
    proxy pool at once; in practice a short N*connect is fine."""
    rows = (await db.execute(select(Account))).scalars().all()
    result: dict[int, str] = {}
    for acc in rows:
        try:
            result[acc.id] = await health_check(db, acc)
        except Exception as exc:  # noqa: BLE001
            log.exception("health_check failed for %s: %s", acc.phone, exc)
            result[acc.id] = "error"
    return result


def copy_uploaded_session_to(phone: str, src_path: Path) -> Path:
    dst = session_path_for(phone)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src_path, dst)
    return dst
