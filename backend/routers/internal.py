"""P1-B / P2: Protected internal worker endpoints (/api/v1/internal)."""

from __future__ import annotations

import hmac
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.db import get_db
from backend.services.orchestrator import complete_job_with_local_asset
from engine.contracts import GeneratorSource

router = APIRouter(prefix="/internal", tags=["internal"])

ALLOWED_BRIDGE_MIME_TYPES = {"audio/mpeg", "audio/mp3", "audio/wav", "audio/ogg"}
MAX_BRIDGE_FILE_BYTES = 25 * 1024 * 1024  # 25 MB safety cap for <=30s normalized bridges


def verify_internal_worker_secret(
    x_worker_secret: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """Constant-time check for server-to-server worker authentication."""
    if not x_worker_secret or not hmac.compare_digest(
        x_worker_secret, settings.worker_secret
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Worker-Secret.",
        )


def _safe_bridge_destination(storage_root: Path, asset_id: UUID) -> Path:
    bridges_dir = (storage_root / "bridges").resolve()
    bridges_dir.mkdir(parents=True, exist_ok=True)
    target = (bridges_dir / f"{asset_id}.mp3").resolve()
    if target.parent != bridges_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage destination.",
        )
    return target


@router.post("/bridges/upload", dependencies=[Depends(verify_internal_worker_secret)])
async def upload_generated_bridge(
    job_id: UUID = Form(...),
    generator_source: GeneratorSource = Form(...),
    duration_seconds: float = Form(..., gt=0.0, le=60.0),
    mime_type: str = Form(default="audio/mpeg"),
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Receive normalized Bridge audio uploaded by VPS 2 trial worker and record it."""
    normalized_mime = mime_type.strip().lower()
    if normalized_mime not in ALLOWED_BRIDGE_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported bridge mime_type: {normalized_mime}",
        )

    payload = await file.read(MAX_BRIDGE_FILE_BYTES + 1)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded bridge audio is empty.",
        )
    if len(payload) > MAX_BRIDGE_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded bridge audio exceeds maximum allowed size.",
        )

    asset_id = uuid4()
    relative_path = f"bridges/{asset_id}.mp3"
    dest = _safe_bridge_destination(settings.storage_root, asset_id)
    dest.write_bytes(payload)

    linked_job = None
    try:
        linked_job = complete_job_with_local_asset(
            db,
            job_id=job_id,
            asset_id=asset_id,
            relative_path=relative_path,
            duration_seconds=duration_seconds,
            mime_type=normalized_mime,
            generator_source=generator_source,
            storage_root=settings.storage_root,
        )
    except SQLAlchemyError:
        db.rollback()

    if linked_job is not None and linked_job.status in {"cancelled", "expired"}:
        return {
            "asset_id": None,
            "job_id": str(job_id),
            "job_status": linked_job.status,
            "stale_discarded": True,
        }

    return {
        "asset_id": str(asset_id),
        "job_id": str(job_id),
        "job_status": linked_job.status if linked_job is not None else "unlinked",
        "generator_source": generator_source.value,
        "duration_seconds": duration_seconds,
        "mime_type": normalized_mime,
        "file_size": len(payload),
        "storage_path": str(dest),
    }
