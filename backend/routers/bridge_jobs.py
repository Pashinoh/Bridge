"""P1-C: Bridge jobs and assets router (/api/v1/bridge)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import desc, inspect, select
from sqlalchemy.orm import Session, joinedload, sessionmaker

from backend.core.config import Settings, get_settings
from backend.core.rate_limit import rate_limit_bridge_jobs
from backend.db import get_db
from backend.models.bridge import BridgeAsset, BridgeJob, ensure_bridge_tables
from backend.models.library import Track, ensure_library_tables
from backend.schemas.bridge import (
    BridgeAssetResponse,
    BridgeJobCreateRequest,
    BridgeJobResponse,
    BridgeJobStatus,
)
from backend.services.orchestrator import (
    asset_to_response,
    cancel_bridge_job,
    create_or_reuse_bridge_job,
    dispatch_bridge_job,
    get_job_with_relations,
    invalidate_stale_jobs,
    job_to_response,
)
from backend.services.storage import resolve_storage_path, stream_audio_file

router = APIRouter(prefix="/bridge", tags=["bridge"])


class QueueTargetSyncRequest(BaseModel):
    source_track_id: UUID
    target_track_id: UUID | None = None


def _ensure_tables(db: Session) -> None:
    bind = db.get_bind()
    if not inspect(bind).has_table("bridge_jobs"):
        ensure_bridge_tables(bind)
    if not inspect(bind).has_table("tracks"):
        ensure_library_tables(bind)


@router.post("/jobs", response_model=BridgeJobResponse, dependencies=[Depends(rate_limit_bridge_jobs)])
def create_bridge_job(
    payload: BridgeJobCreateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BridgeJobResponse:
    """Create or reuse a Bridge generation job and dispatch asynchronously."""
    if payload.source_track_id == payload.target_track_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A Bridge cannot target the same source track.",
        )

    _ensure_tables(db)
    if any(
        db.get(Track, track_id) is None
        for track_id in (payload.source_track_id, payload.target_track_id)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Source or target track does not exist.",
        )

    job, should_dispatch = create_or_reuse_bridge_job(db, payload, settings)

    if should_dispatch:
        session_factory = sessionmaker(
            bind=db.get_bind(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        background_tasks.add_task(dispatch_bridge_job, job.id, session_factory, settings)

    return job_to_response(job)


@router.get("/jobs", response_model=list[BridgeJobResponse])
def list_bridge_jobs(
    source_track_id: UUID | None = None,
    job_status: BridgeJobStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[BridgeJobResponse]:
    """List recent Bridge jobs ordered newest first."""
    _ensure_tables(db)
    stmt = (
        select(BridgeJob)
        .options(
            joinedload(BridgeJob.transition_plan),
            joinedload(BridgeJob.result_asset),
        )
        .order_by(desc(BridgeJob.created_at))
        .limit(limit)
    )
    if source_track_id is not None:
        stmt = stmt.where(BridgeJob.source_track_id == source_track_id)
    if job_status is not None:
        stmt = stmt.where(BridgeJob.status == job_status.value)

    rows = db.scalars(stmt).all()
    return [job_to_response(job) for job in rows]


@router.get("/jobs/{job_id}", response_model=BridgeJobResponse)
def get_bridge_job(
    job_id: UUID,
    db: Session = Depends(get_db),
) -> BridgeJobResponse:
    """Retrieve current Bridge job status, transition plan, and ready asset metadata."""
    _ensure_tables(db)
    job = get_job_with_relations(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bridge job not found.")
    return job_to_response(job)


@router.post("/jobs/{job_id}/cancel", response_model=BridgeJobResponse)
def cancel_bridge_job_endpoint(
    job_id: UUID,
    db: Session = Depends(get_db),
) -> BridgeJobResponse:
    """Cancel an active or queued Bridge job."""
    _ensure_tables(db)
    job = cancel_bridge_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bridge job not found.")
    return job_to_response(job)


@router.post("/target")
def sync_queue_target(
    payload: QueueTargetSyncRequest,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Invalidate obsolete jobs when the queue target changes or clears (Latest Target Wins)."""
    _ensure_tables(db)
    cancelled = invalidate_stale_jobs(
        db,
        source_track_id=payload.source_track_id,
        active_target_track_id=payload.target_track_id,
        cancel_same_target=payload.target_track_id is None,
    )
    db.commit()
    return {
        "source_track_id": str(payload.source_track_id),
        "target_track_id": str(payload.target_track_id) if payload.target_track_id else None,
        "cancelled_job_ids": [str(item.id) for item in cancelled],
    }


@router.get("/assets", response_model=list[BridgeAssetResponse])
def list_bridge_assets(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[BridgeAssetResponse]:
    """List persisted Bridge assets for Bridge History."""
    _ensure_tables(db)
    stmt = select(BridgeAsset).order_by(desc(BridgeAsset.created_at)).limit(limit)
    rows = db.scalars(stmt).all()
    return [asset_to_response(asset) for asset in rows]


@router.get("/assets/{asset_id}")
def stream_bridge_asset(
    asset_id: UUID,
    range_header: str | None = Header(default=None, alias="Range"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Stream a validated Bridge audio asset with HTTP Range (206) support."""
    _ensure_tables(db)
    asset = db.get(BridgeAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bridge asset not found.")

    try:
        file_path = resolve_storage_path(settings.storage_root, asset.storage_path)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    return stream_audio_file(
        file_path=file_path,
        mime_type=asset.mime_type,
        download_filename=f"bridge-{asset.id}{file_path.suffix or '.mp3'}",
        range_header=range_header,
    )


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bridge_asset(
    asset_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Delete a Bridge asset record and remove its audio file from storage."""
    _ensure_tables(db)
    asset = db.get(BridgeAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bridge asset not found.")

    relative_path = asset.storage_path
    db.delete(asset)
    db.commit()

    try:
        file_path = resolve_storage_path(settings.storage_root, relative_path)
        file_path.unlink(missing_ok=True)
    except ValueError:
        pass

    return Response(status_code=status.HTTP_204_NO_CONTENT)
