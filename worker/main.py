"""VPS 2 Trial Worker HTTP service (/health, /jobs/run, /jobs/execute, /jobs/{job_id}/cancel)."""

from __future__ import annotations

import asyncio
import hmac
import logging
import shutil
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel

from engine.contracts import TransitionPlanPayload
from worker.config import WorkerSettings, get_worker_settings
from worker.runner import WorkerExecutionError, WorkerJobRunner

logger = logging.getLogger("bridge.worker")

app = FastAPI(title="Bridge Trial Worker", version="0.1.0")
_runner: WorkerJobRunner | None = None
_background_tasks: set[asyncio.Task[None]] = set()


def get_runner(settings: WorkerSettings = Depends(get_worker_settings)) -> WorkerJobRunner:
    global _runner
    if _runner is None:
        _runner = WorkerJobRunner(settings)
    return _runner


class WorkerExecuteRequest(BaseModel):
    job_id: UUID
    plan: TransitionPlanPayload
    upload_url: str
    source_segment_url: str | None = None
    target_segment_url: str | None = None


def verify_worker_secret(
    x_worker_secret: str | None = Header(default=None),
    settings: WorkerSettings = Depends(get_worker_settings),
) -> None:
    if not x_worker_secret or not hmac.compare_digest(
        x_worker_secret, settings.worker_secret
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing worker secret.",
        )


@app.get("/health")
def health(settings: WorkerSettings = Depends(get_worker_settings)) -> dict[str, object]:
    """Worker availability endpoint probed by VPS 1 (3s fast-fail) and keep-alive cron."""
    return {
        "status": "ok",
        "service": "bridge-worker",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ai_provider": settings.ai_provider,
        "ai_configured": bool(settings.ai_provider_api_key.strip()),
    }


@app.post(
    "/jobs/run",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_worker_secret)],
)
async def run_job_async(
    payload: WorkerExecuteRequest,
    runner: WorkerJobRunner = Depends(get_runner),
) -> dict[str, str]:
    """Accept a Bridge generation job asynchronously (202) as expected by VPS 1 orchestrator."""

    async def _run_in_background() -> None:
        try:
            await runner.execute_job(
                job_id=payload.job_id,
                plan=payload.plan,
                upload_url=payload.upload_url,
                source_segment_url=payload.source_segment_url,
                target_segment_url=payload.target_segment_url,
            )
        except Exception as exc:
            logger.warning("Background worker job %s failed: %s", payload.job_id, exc)

    task = asyncio.create_task(_run_in_background())
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return {"job_id": str(payload.job_id), "status": "accepted"}


@app.post("/jobs/execute", dependencies=[Depends(verify_worker_secret)])
async def execute_job(
    payload: WorkerExecuteRequest,
    runner: WorkerJobRunner = Depends(get_runner),
) -> dict:
    """Execute a Bridge generation job synchronously and upload normalized audio to VPS 1."""
    try:
        return await runner.execute_job(
            job_id=payload.job_id,
            plan=payload.plan,
            upload_url=payload.upload_url,
            source_segment_url=payload.source_segment_url,
            target_segment_url=payload.target_segment_url,
        )
    except WorkerExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@app.post("/jobs/{job_id}/cancel", dependencies=[Depends(verify_worker_secret)])
async def cancel_job(
    job_id: UUID,
    runner: WorkerJobRunner = Depends(get_runner),
) -> dict[str, object]:
    """Best-effort cancellation for an in-flight worker job."""
    cancelled = await runner.cancel_job(job_id)
    return {"job_id": str(job_id), "cancelled": cancelled}
