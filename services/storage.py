import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from config import DATA_DIR, REPORTS_DIR


def ensure_dirs() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def _index_path() -> Path:
    return DATA_DIR / "index.json"


def _load_index() -> list[dict]:
    ensure_dirs()
    path = _index_path()
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _save_index(entries: list[dict]) -> None:
    ensure_dirs()
    with _index_path().open("w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)


def save_report(report: dict[str, Any]) -> dict[str, Any]:
    ensure_dirs()
    report_id = report.get("id") or str(uuid4())
    report["id"] = report_id
    if "created_at" not in report:
        report["created_at"] = datetime.now(timezone.utc).isoformat()

    path = REPORTS_DIR / f"{report_id}.json"
    with path.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    summary = {
        "id": report_id,
        "created_at": report["created_at"],
        "model": report.get("model", ""),
        "article_count": len(report.get("phase1", {}).get("articles", [])),
        "analysis_count": len(report.get("phase2", {}).get("analyses", [])),
        "status": report.get("meta", {}).get("status", "completed"),
    }

    entries = [e for e in _load_index() if e.get("id") != report_id]
    entries.insert(0, summary)
    _save_index(entries)
    return report


def list_reports() -> list[dict]:
    return _load_index()


def get_report(report_id: str) -> dict | None:
    path = REPORTS_DIR / f"{report_id}.json"
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def delete_report(report_id: str) -> bool:
    """Remove report file and index entry. Returns True if anything was deleted."""
    ensure_dirs()
    deleted = False
    path = REPORTS_DIR / f"{report_id}.json"
    if path.exists():
        path.unlink()
        deleted = True

    index = _load_index()
    entries = [e for e in index if e.get("id") != report_id]
    if len(entries) != len(index):
        deleted = True
        _save_index(entries)
    return deleted
