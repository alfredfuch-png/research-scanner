import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from config import (
    AUTO_SCAN_CRON_HOUR,
    AUTO_SCAN_CRON_MINUTE,
    AUTO_SCAN_EMAIL_TO,
    AUTO_SCAN_ENABLED,
    AUTO_SCAN_INTERVAL_DAYS,
    AUTO_SCAN_MODEL,
    AUTO_SCAN_TIMEZONE,
    DATA_DIR,
    DEFAULT_MODEL_ID,
)
from services.email_notify import send_report_email
from services.pipeline import run_full_scan
from services.storage import save_report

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


def _should_run_now(state: dict[str, Any], *, force: bool = False) -> bool:
    if force:
        return True
    last = state.get("last_success_at")
    if not last:
        return True
    try:
        last_dt = datetime.fromisoformat(last)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=_tz())
    except ValueError:
        return True
    return datetime.now(_tz()) - last_dt >= timedelta(days=AUTO_SCAN_INTERVAL_DAYS)


def get_auto_scan_status() -> dict[str, Any]:
    state = load_auto_scan_state()
    tz = _tz()
    now = datetime.now(tz)
    next_run = None
    last = state.get("last_success_at")
    if last:
        try:
            last_dt = datetime.fromisoformat(last)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=tz)
            next_run = last_dt + timedelta(days=AUTO_SCAN_INTERVAL_DAYS)
        except ValueError:
            pass

    return {
        "enabled": AUTO_SCAN_ENABLED,
        "interval_days": AUTO_SCAN_INTERVAL_DAYS,
        "schedule": (
            f"每天 {AUTO_SCAN_CRON_HOUR:02d}:{AUTO_SCAN_CRON_MINUTE:02d} 检查，"
            f"距上次成功满 {AUTO_SCAN_INTERVAL_DAYS} 天则执行"
        ),
        "timezone": AUTO_SCAN_TIMEZONE,
        "email_to": AUTO_SCAN_EMAIL_TO,
        "model": AUTO_SCAN_MODEL or DEFAULT_MODEL_ID,
        "last_success_at": state.get("last_success_at"),
        "last_report_id": state.get("last_report_id"),
        "last_status": state.get("last_status"),
        "last_error": state.get("last_error"),
        "last_emailed_at": state.get("last_emailed_at"),
        "next_due_at": next_run.isoformat() if next_run else None,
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

        state = {
            "running": False,
            "last_status": "success" if not email_error else "success_email_failed",
            "last_success_at": datetime.now(_tz()).isoformat(),
            "last_report_id": saved.get("id"),
            "last_error": email_error,
            "last_emailed_at": emailed_at,
            "last_email_to": AUTO_SCAN_EMAIL_TO,
        }
        save_auto_scan_state(state)
        return {
            "ok": True,
            "report_id": saved.get("id"),
            "emailed": emailed_at is not None,
            "email_error": email_error,
        }
    except Exception as exc:
        state = load_auto_scan_state()
        state["running"] = False
        state["last_status"] = "failed"
        state["last_error"] = str(exc)
        state["last_failed_at"] = datetime.now(_tz()).isoformat()
        save_auto_scan_state(state)
        raise
