"""
Lightweight daily background scheduler for Samriddhi scheme synchronization.
Schedules `run_scheme_sync` daily at 02:00 AM IST (Asia/Kolkata) via APScheduler,
with a clean asyncio timer fallback when APScheduler is not installed.
"""

import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Any, Optional
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.services.scheme_sync import run_scheme_sync

logger = logging.getLogger(__name__)

IST_TIMEZONE = ZoneInfo("Asia/Kolkata")
SYNC_HOUR_IST = 2
SYNC_MINUTE_IST = 0

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger

    HAS_APSCHEDULER = True
except ImportError:  # pragma: no cover - fallback when apscheduler is absent
    AsyncIOScheduler = None
    CronTrigger = None
    HAS_APSCHEDULER = False

_scheduler: Optional[Any] = None
_fallback_task: Optional[asyncio.Task] = None


def next_0200_ist_run(now: Optional[datetime] = None) -> datetime:
    """Computes the next 02:00 AM IST occurrence from `now`."""
    current = (now or datetime.now(IST_TIMEZONE)).astimezone(IST_TIMEZONE)
    candidate = current.replace(hour=SYNC_HOUR_IST, minute=SYNC_MINUTE_IST, second=0, microsecond=0)
    if candidate <= current:
        candidate += timedelta(days=1)
    return candidate


async def scheduled_scheme_sync_job() -> dict:
    """Executes one scheduled scheme sync cycle safely."""
    logger.info("Running scheduled daily scheme sync (02:00 AM IST window)...")
    result = await run_scheme_sync()
    logger.info("Scheduled scheme sync finished: status=%s", result.get("status"))
    return result


async def _fallback_daily_loop() -> None:
    while True:
        now = datetime.now(IST_TIMEZONE)
        target = next_0200_ist_run(now)
        delay_seconds = max(1.0, (target - now).total_seconds())
        logger.info("Fallback scheme sync timer sleeping %.0fs until %s", delay_seconds, target.isoformat())
        try:
            await asyncio.sleep(delay_seconds)
            await scheduled_scheme_sync_job()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # pragma: no cover - defensive guard for background loop
            logger.exception("Fallback scheme sync loop error: %s", exc)
            await asyncio.sleep(60.0)


def start_scheme_scheduler() -> Optional[Any]:
    """Starts the daily 02:00 AM IST scheme sync scheduler if enabled."""
    global _scheduler, _fallback_task

    enabled_raw = os.getenv("ENABLE_SCHEME_SCHEDULER")
    enabled = settings.ENABLE_SCHEME_SCHEDULER if enabled_raw is None else enabled_raw.lower() == "true"
    if not enabled:
        logger.info("Scheme sync scheduler disabled via ENABLE_SCHEME_SCHEDULER.")
        return None

    if HAS_APSCHEDULER:
        if _scheduler is not None and getattr(_scheduler, "running", False):
            return _scheduler
        scheduler = AsyncIOScheduler(timezone=IST_TIMEZONE)
        scheduler.add_job(
            scheduled_scheme_sync_job,
            trigger=CronTrigger(hour=SYNC_HOUR_IST, minute=SYNC_MINUTE_IST, timezone=IST_TIMEZONE),
            id="daily_scheme_sync_ist",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
        _scheduler = scheduler
        logger.info("APScheduler started for daily scheme sync at 02:00 AM IST (Asia/Kolkata).")
        return _scheduler

    if _fallback_task is None or _fallback_task.done():
        try:
            loop = asyncio.get_running_loop()
            _fallback_task = loop.create_task(_fallback_daily_loop())
            logger.info("Asyncio fallback scheduler started for daily scheme sync at 02:00 AM IST.")
        except RuntimeError:
            logger.warning("No running event loop; skipping fallback scheduler startup.")
    return _fallback_task


def stop_scheme_scheduler() -> None:
    """Stops the running APScheduler or fallback asyncio task gracefully."""
    global _scheduler, _fallback_task

    if _scheduler is not None:
        try:
            if getattr(_scheduler, "running", False):
                _scheduler.shutdown(wait=False)
        finally:
            _scheduler = None

    if _fallback_task is not None:
        if not _fallback_task.done():
            _fallback_task.cancel()
        _fallback_task = None
