"""Background scheduler for periodic health checks."""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings
from app.core.accounts import health_check_all
from app.db.session import SessionLocal

log = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _health_job() -> None:
    async with SessionLocal() as db:
        try:
            results = await health_check_all(db)
            log.info("health_check cycle: %s", results)
        except Exception:  # noqa: BLE001
            log.exception("health_check cycle failed")


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _health_job,
        "interval",
        seconds=settings.health_check_interval,
        id="health_check",
        next_run_time=None,  # don't fire at startup, wait full interval
    )
    _scheduler.start()
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
