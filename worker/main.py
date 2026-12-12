"""VPS 2 Trial Worker HTTP service (/health, /jobs/run, /jobs/execute, /jobs/{job_id}/cancel)."""

from __future__ import annotations

import asyncio
import hmac
import logging
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel

from engine.analyzer import analyze_segment
from engine.contracts import AudioAnalysisResult, TransitionPlanPayload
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


class WorkerAnalyzeRequest(BaseModel):
    track_id: str
    asset_version: str
    download_url: str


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


def _infer_audio_suffix(download_url: str, content_type: str, payload: bytes) -> str:
    ct = content_type.split(";")[0].strip().lower()
    ct_map = {
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
        "audio/wave": ".wav",
        "audio/mpeg": ".mp3",
        "audio/mp3": ".mp3",
        "audio/flac": ".flac",
        "audio/ogg": ".ogg",
        "audio/mp4": ".m4a",
        "audio/aac": ".aac",
        "audio/webm": ".webm",
    }
    if ct in ct_map:
        return ct_map[ct]
    if payload[:4] == b"RIFF" and payload[8:12] == b"WAVE":
        return ".wav"
    if payload[:4] == b"fLaC":
        return ".flac"
    if payload[:4] == b"OggS":
        return ".ogg"
    return Path(urlparse(download_url).path).suffix or ".mp3"


@app.post(
    "/analyze",
    response_model=AudioAnalysisResult,
    dependencies=[Depends(verify_worker_secret)],
)
async def analyze_audio_remote(
    payload: WorkerAnalyzeRequest,
) -> AudioAnalysisResult:
    """Download an authorized audio segment via signed URL and run Librosa analysis."""
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(payload.download_url)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to fetch signed audio segment.",
        ) from exc

    if resp.status_code != 200 or not resp.content:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Signed segment download returned HTTP {resp.status_code}.",
        )

    suffix = _infer_audio_suffix(
        payload.download_url,
        resp.headers.get("content-type", ""),
        resp.content,
    )
    with tempfile.TemporaryDirectory(prefix="bridge_worker_analyze_") as tmp_dir:
        target_path = Path(tmp_dir) / f"source{suffix}"
        target_path.write_bytes(resp.content)
        return await asyncio.to_thread(
            analyze_segment,
            target_path,
            payload.track_id,
            payload.asset_version,
        )
