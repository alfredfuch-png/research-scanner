import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from config import (
    AUTO_SCAN_CRON_HOUR,
    AUTO_SCAN_CRON_MINUTE,
    AUTO_SCAN_EMAIL_TO,
    AUTO_SCAN_ENABLED,
    AUTO_SCAN_INTERVAL_DAYS,
    AUTO_SCAN_MAX_RETRIES,
    AUTO_SCAN_MODEL,
    AUTO_SCAN_RETRY_DELAY_SEC,
    AUTO_SCAN_TIMEZONE,
    DATA_DIR,
    DEFAULT_MODEL_ID,
    SMTP_PASSWORD,
    SMTP_USER,
)
from services.email_notify import send_failure_alert_email, send_report_email
from services.pipeline import run_full_scan
from services.storage import save_report

logger = logging.getLogger(__name__)

STATE_PATH = DATA_DIR / "auto_scan_state.json"


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(AUTO_SCAN_TIMEZONE)
    except Exception:
        return ZoneInfo("Asia/Shanghai")


def load_auto_scan_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {}
    with STATE_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def save_auto_scan_state(state: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with STATE_PATH.open("w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_tz())
        return dt
    except ValueError:
        return None


def _should_run_now(state: dict[str, Any], *, force: bool = False) -> bool:
    if force:
        return True
    last = _parse_dt(state.get("last_success_at"))
    if not last:
        return True
    return datetime.now(_tz()) - last >= timedelta(days=AUTO_SCAN_INTERVAL_DAYS)


def _is_overdue(state: dict[str, Any]) -> bool:
    """True when interval elapsed (e.g. machine was off during scheduled window)."""
    return _should_run_now(state, force=False)


def get_auto_scan_status() -> dict[str, Any]:
    state = load_auto_scan_state()
    tz = _tz()
    now = datetime.now(tz)
    next_due = None
    last_dt = _parse_dt(state.get("last_success_at"))
    if last_dt:
        next_due = last_dt + timedelta(days=AUTO_SCAN_INTERVAL_DAYS)

    last_status = state.get("last_status")
    status_label = {
        "success": "成功",
        "success_email_failed": "扫描成功·邮件失败",
        "failed": "失败",
        "running": "运行中",
    }.get(last_status, last_status or "尚无")

    return {
        "enabled": AUTO_SCAN_ENABLED,
        "interval_days": AUTO_SCAN_INTERVAL_DAYS,
        "schedule": (
            f"每天 {AUTO_SCAN_CRON_HOUR:02d}:{AUTO_SCAN_CRON_MINUTE:02d} 检查；"
            f"开机补跑；满 {AUTO_SCAN_INTERVAL_DAYS} 天执行"
        ),
        "timezone": AUTO_SCAN_TIMEZONE,
        "email_to": AUTO_SCAN_EMAIL_TO,
        "email_configured": bool(SMTP_USER and SMTP_PASSWORD),
        "model": AUTO_SCAN_MODEL or DEFAULT_MODEL_ID,
        "max_retries": AUTO_SCAN_MAX_RETRIES,
        "last_success_at": state.get("last_success_at"),
        "last_report_id": state.get("last_report_id"),
        "last_status": last_status,
        "last_status_label": status_label,
        "last_error": state.get("last_error"),
        "last_emailed_at": state.get("last_emailed_at"),
        "next_due_at": next_due.isoformat() if next_due else None,
        "is_overdue": _is_overdue(state) if AUTO_SCAN_ENABLED else False,
        "now": now.isoformat(),
        "running": state.get("running", False),
    }


async def run_scheduled_auto_scan(*, force: bool = False) -> dict[str, Any]:
    if not AUTO_SCAN_ENABLED:
        return {"skipped": True, "reason": "AUTO_SCAN_ENABLED=false"}

    state = load_auto_scan_state()
    if state.get("running"):
        return {"skipped": True, "reason": "已有自动扫描在进行中"}

    if not _should_run_now(state, force=force):
        return {"skipped": True, "reason": f"未满 {AUTO_SCAN_INTERVAL_DAYS} 天间隔"}

    state["running"] = True
    state["last_status"] = "running"
    state["last_started_at"] = datetime.now(_tz()).isoformat()
    save_auto_scan_state(state)

    model_id = AUTO_SCAN_MODEL or DEFAULT_MODEL_ID
    last_exc: Exception | None = None
    attempts = AUTO_SCAN_MAX_RETRIES + 1

    try:
        for attempt in range(1, attempts + 1):
            try:
                report = await run_full_scan(model_id=model_id)
                report.setdefault("meta", {})["source"] = "auto"
                saved = save_report(report)

                emailed_at = None
                email_error = None
                try:
                    send_report_email(saved)
                    emailed_at = datetime.now(_tz()).isoformat()
                except Exception as exc:
                    email_error = str(exc)
                    logger.warning("报告邮件发送失败: %s", exc)

                save_auto_scan_state(
                    {
                        "running": False,
                        "last_status": "success"
                        if not email_error
                        else "success_email_failed",
                        "last_success_at": datetime.now(_tz()).isoformat(),
                        "last_report_id": saved.get("id"),
                        "last_error": email_error,
                        "last_emailed_at": emailed_at,
                        "last_email_to": AUTO_SCAN_EMAIL_TO,
                        "last_attempts": attempt,
                    }
                )
                return {
                    "ok": True,
                    "report_id": saved.get("id"),
                    "emailed": emailed_at is not None,
                    "email_error": email_error,
                    "attempts": attempt,
                }
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "自动扫描失败 (%s/%s): %s", attempt, attempts, exc
                )
                if attempt < attempts:
                    await asyncio.sleep(AUTO_SCAN_RETRY_DELAY_SEC * attempt)

        assert last_exc is not None
        try:
            send_failure_alert_email(str(last_exc), attempt=attempts)
        except Exception as mail_exc:
            logger.warning("失败告警邮件未发出: %s", mail_exc)

        save_auto_scan_state(
            {
                "running": False,
                "last_status": "failed",
                "last_error": str(last_exc),
                "last_failed_at": datetime.now(_tz()).isoformat(),
                "last_attempts": attempts,
            }
        )
        raise last_exc
    except Exception:
        state = load_auto_scan_state()
        if state.get("running"):
            state["running"] = False
            save_auto_scan_state(state)
        raise


async def run_startup_catchup() -> dict[str, Any]:
    """补跑：开机时若已逾期未扫描则立即执行（覆盖休眠/关机错过）。"""
    if not AUTO_SCAN_ENABLED:
        return {"skipped": True, "reason": "disabled"}
    state = load_auto_scan_state()
    if state.get("running"):
        return {"skipped": True, "reason": "already running"}
    if not _is_overdue(state):
        return {"skipped": True, "reason": "not overdue"}
    logger.info("检测到逾期未扫描，执行开机补跑")
    return await run_scheduled_auto_scan(force=False)
