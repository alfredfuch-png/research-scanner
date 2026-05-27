import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from config import (
    AUTO_SCAN_CRON_HOUR,
    AUTO_SCAN_CRON_MINUTE,
    AUTO_SCAN_ENABLED,
    AUTO_SCAN_TIMEZONE,
)
from services.auto_scan import run_scheduled_auto_scan, run_startup_catchup

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _cron_auto_scan() -> None:
    try:
        result = await run_scheduled_auto_scan()
        if result.get("skipped"):
            logger.info("Auto scan skipped: %s", result.get("reason"))
        else:
            logger.info("Auto scan finished: %s", result)
    except Exception:
        logger.exception("Auto scan failed")


async def _hourly_overdue_check() -> None:
    """每小时检查是否逾期未跑（休眠唤醒后尽快补跑）。"""
    try:
        result = await run_startup_catchup()
        if not result.get("skipped"):
            logger.info("Hourly catch-up scan: %s", result)
    except Exception:
        logger.exception("Hourly catch-up failed")


def start_scheduler() -> AsyncIOScheduler | None:
    global _scheduler
    if not AUTO_SCAN_ENABLED:
        logger.info("Auto scan scheduler disabled (AUTO_SCAN_ENABLED=false)")
        return None
    if _scheduler and _scheduler.running:
        return _scheduler

    _scheduler = AsyncIOScheduler(timezone=AUTO_SCAN_TIMEZONE)
    _scheduler.add_job(
        _cron_auto_scan,
        CronTrigger(
            hour=AUTO_SCAN_CRON_HOUR,
            minute=AUTO_SCAN_CRON_MINUTE,
            timezone=AUTO_SCAN_TIMEZONE,
        ),
        id="auto_scan",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    _scheduler.add_job(
        _hourly_overdue_check,
        CronTrigger(minute=5, timezone=AUTO_SCAN_TIMEZONE),
        id="auto_scan_hourly",
        replace_existing=True,
        misfire_grace_time=300,
    )
    _scheduler.start()
    logger.info(
        "Auto scan scheduler started: daily %02d:%02d %s, every 3 days when due",
        AUTO_SCAN_CRON_HOUR,
        AUTO_SCAN_CRON_MINUTE,
        AUTO_SCAN_TIMEZONE,
    )
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Auto scan scheduler stopped")
    _scheduler = None
