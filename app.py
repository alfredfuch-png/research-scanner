import asyncio
import logging
import os
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import AVAILABLE_MODELS, DEFAULT_MODEL_ID, DEFAULT_PORT, ROOT_DIR
from services.auto_scan import (
    get_auto_scan_status,
    run_scheduled_auto_scan,
    run_startup_catchup,
)
from services.export_report import report_to_markdown, report_to_pdf
from services.pipeline import run_full_scan
from services.scheduler import start_scheduler, stop_scheduler
from services.storage import delete_report, ensure_dirs, get_report, list_reports, save_report

logging.basicConfig(level=logging.INFO)

STATIC_DIR = ROOT_DIR / "static"

# In-memory job store for local polling
_jobs: dict[str, dict[str, Any]] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_dirs()
    start_scheduler()
    asyncio.create_task(run_startup_catchup())
    yield
    stop_scheduler()


app = FastAPI(title="行业及竞品扫描", lifespan=lifespan)


class ScanStartRequest(BaseModel):
    model: str = DEFAULT_MODEL_ID
    extra_keywords: list[str] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)


async def _run_job(job_id: str, req: ScanStartRequest) -> None:
    job = _jobs[job_id]

    async def on_progress(step: str, message: str, payload: dict | None = None) -> None:
        job["step"] = step
        job["message"] = message
        if payload:
            if "phase1" in payload:
                job["phase1"] = payload["phase1"]
            if "report" in payload:
                job["report"] = payload["report"]
            if "keywords" in payload:
                job["keywords"] = payload["keywords"]

    try:
        job["status"] = "running"
        report = await run_full_scan(
            model_id=req.model,
            extra_keywords=req.extra_keywords,
            competitors=req.competitors,
            on_progress=on_progress,
        )
        saved = save_report(report)
        job["status"] = "completed"
        job["step"] = "done"
        job["message"] = "扫描完成"
        job["report"] = saved
    except Exception as exc:
        job["status"] = "failed"
        job["step"] = "error"
        job["message"] = str(exc)


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.get("/api/models")
async def models():
    return {"models": AVAILABLE_MODELS, "default": DEFAULT_MODEL_ID}


@app.post("/api/scan/start")
async def scan_start(req: ScanStartRequest):
    valid_ids = {m["id"] for m in AVAILABLE_MODELS}
    if req.model not in valid_ids:
        raise HTTPException(400, f"未知模型: {req.model}")

    job_id = str(uuid.uuid4())
    _jobs[job_id] = {
        "id": job_id,
        "status": "pending",
        "step": "pending",
        "message": "任务已创建",
        "model": req.model,
        "extra_keywords": req.extra_keywords,
        "competitors": req.competitors,
    }
    asyncio.create_task(_run_job(job_id, req))
    return {"job_id": job_id}


@app.get("/api/scan/{job_id}")
async def scan_status(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(404, "任务不存在")
    return {
        "id": job["id"],
        "status": job["status"],
        "step": job["step"],
        "message": job["message"],
        "phase1": job.get("phase1"),
        "report": job.get("report"),
        "keywords": job.get("keywords"),
    }


@app.get("/api/reports")
async def reports_list():
    return {"reports": list_reports()}


@app.get("/api/reports/{report_id}")
async def reports_get(report_id: str):
    report = get_report(report_id)
    if not report:
        raise HTTPException(404, "报告不存在")
    return report


@app.delete("/api/reports/{report_id}")
async def reports_delete(report_id: str):
    if not delete_report(report_id):
        raise HTTPException(404, "报告不存在")
    return {"ok": True, "id": report_id}


@app.get("/api/auto-scan/status")
async def auto_scan_status():
    return get_auto_scan_status()


@app.get("/api/reports/{report_id}/export/markdown")
async def reports_export_markdown(report_id: str):
    report = get_report(report_id)
    if not report:
        raise HTTPException(404, "报告不存在")
    content = report_to_markdown(report)
    filename = f"report-{report_id[:8]}.md"
    return Response(
        content=content.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/reports/{report_id}/export/pdf")
async def reports_export_pdf(report_id: str):
    report = get_report(report_id)
    if not report:
        raise HTTPException(404, "报告不存在")
    try:
        pdf_bytes = report_to_pdf(report)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    filename = f"report-{report_id[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/auto-scan/trigger")
async def auto_scan_trigger(force: bool = False):
    """手动触发自动扫描（测试用）。force=true 忽略 3 天间隔。"""
    try:
        return await run_scheduled_auto_scan(force=force)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.get("/")
async def index():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(404, "前端未找到")
    return FileResponse(index_path)


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def main():
    port = int(os.getenv("PORT", str(DEFAULT_PORT)))
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=port, reload=False)


if __name__ == "__main__":
    main()
