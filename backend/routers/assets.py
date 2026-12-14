"""P1-A: Audio assets upload & HTTP Range streaming router (/api/v1/assets)."""

from __future__ import annotations

import hashlib
import mimetypes
import uuid
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session, joinedload

from backend.core.config import Settings, get_settings
from backend.core.rate_limit import rate_limit_uploads
from backend.db import get_db
from backend.models.library import Track, TrackAsset, ensure_library_tables
from backend.schemas.library import SignedUrlResponse, TrackAssetResponse
from backend.services.library_service import (
    TrackExtendedResponse,
    persist_analysis_result,
    track_to_response,
)
from backend.services.storage import (
    resolve_storage_path,
    sign_asset_download_url,
    stream_audio_file,
    verify_signed_asset_params,
)
from engine.analyzer import analyze_segment, probe_audio_metadata

router = APIRouter(prefix="/assets", tags=["assets"])

_ALLOWED_EXTENSIONS: dict[str, str] = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".webm": "audio/webm",
    ".opus": "audio/opus",
}


def _ensure_tables(db: Session) -> None:
    bind = db.get_bind()
    if not inspect(bind).has_table("tracks"):
        ensure_library_tables(bind)


@router.post(
    "/upload",
    response_model=TrackExtendedResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_uploads)],
)
async def upload_audio_asset(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    artist: str | None = Form(default=None),
    album: str | None = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TrackExtendedResponse:
    """Upload a local audio file, validate format/size, extract metadata, and run initial analysis."""
    _ensure_tables(db)

    raw_filename = Path(file.filename or "upload.mp3").name
    ext = Path(raw_filename).suffix.lower()
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if ext not in _ALLOWED_EXTENSIONS and not mime.startswith("audio/"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported audio file type ({ext or mime or 'unknown'}).",
        )
    resolved_ext = ext if ext in _ALLOWED_EXTENSIONS else (mimetypes.guess_extension(mime) or ".mp3")
    resolved_mime = _ALLOWED_EXTENSIONS.get(resolved_ext, mime or "audio/mpeg")

    max_bytes = max(1, settings.max_upload_mb) * 1024 * 1024
    asset_id = uuid.uuid4()
    rel_path = f"tracks/{asset_id}{resolved_ext}"
    abs_path = resolve_storage_path(settings.storage_root, rel_path)
    abs_path.parent.mkdir(parents=True, exist_ok=True)

    sha256 = hashlib.sha256()
    total_size = 0
    try:
        with abs_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 256)
                if not chunk:
                    break
                total_size += len(chunk)
                if total_size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds MAX_UPLOAD_MB ({settings.max_upload_mb} MB).",
                    )
                sha256.update(chunk)
                out.write(chunk)
    except HTTPException:
        abs_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        abs_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded audio: {exc}") from exc

    if total_size <= 0:
        abs_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded audio file is empty.")

    checksum = sha256.hexdigest()
    track_id = uuid.uuid4()
    # FFmpeg/librosa work is blocking: keep it off the event loop so one upload cannot stall every request.
    meta = await run_in_threadpool(probe_audio_metadata, abs_path)
    analysis_result = await run_in_threadpool(analyze_segment, abs_path, str(track_id), checksum[:16])

    fallback_title = Path(raw_filename).stem.replace("_", " ").replace("-", " ").strip() or "Untitled Track"
    resolved_title = (title or meta.get("title") or fallback_title).strip()[:255] or "Untitled Track"
    resolved_artist = (artist or meta.get("artist") or "Unknown Artist").strip()[:255] or "Unknown Artist"
    resolved_album = (album or meta.get("album") or "Unknown Album").strip()[:255] or "Unknown Album"
    duration_ms = int(meta.get("duration_ms") or 0)

    track = Track(
        id=track_id,
        title=resolved_title,
        artist=resolved_artist,
        album=resolved_album,
        duration_ms=duration_ms,
        source_type="local_upload",
    )
    db.add(track)
    db.flush()

    asset = TrackAsset(
        id=asset_id,
        track_id=track.id,
        storage_path=rel_path,
        mime_type=resolved_mime,
        file_size=total_size,
        checksum=checksum,
        sample_rate=meta.get("sample_rate"),
        channels=meta.get("channels"),
    )
    db.add(asset)
    db.flush()

    persist_analysis_result(db, track.id, analysis_result)
    db.commit()

    refreshed = db.scalars(
        select(Track)
        .options(joinedload(Track.assets), joinedload(Track.analyses))
        .where(Track.id == track.id)
    ).unique().first()
    return track_to_response(refreshed or track)


@router.get("/{asset_id}", response_model=TrackAssetResponse)
def get_asset_metadata(
    asset_id: UUID,
    db: Session = Depends(get_db),
) -> TrackAssetResponse:
    """Return metadata for a stored TrackAsset."""
    _ensure_tables(db)
    asset = db.get(TrackAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track asset not found.")
    return TrackAssetResponse(
        id=asset.id,
        track_id=asset.track_id,
        mime_type=asset.mime_type,
        file_size=asset.file_size,
        checksum=asset.checksum,
        sample_rate=asset.sample_rate,
        channels=asset.channels,
        stream_url=f"/api/v1/assets/{asset.id}/download",
        created_at=asset.created_at,
    )


@router.post("/{asset_id}/signed-url", response_model=SignedUrlResponse)
def create_signed_asset_url(
    asset_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SignedUrlResponse:
    """Issue a short-lived signed download URL for cross-node worker retrieval."""
    _ensure_tables(db)
    asset = db.get(TrackAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track asset not found.")
    signed_url, expires_at = sign_asset_download_url(asset.id, settings)
    return SignedUrlResponse(asset_id=asset.id, signed_url=signed_url, expires_at=expires_at)


@router.get("/{asset_id}/download")
def download_or_stream_asset(
    asset_id: UUID,
    expires: int | None = Query(default=None),
    sig: str | None = Query(default=None),
    range_header: str | None = Header(default=None, alias="Range"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Stream a track asset with HTTP Range (206) support; validates signed params if provided."""
    _ensure_tables(db)
    if (expires is not None or sig is not None) and not (
        expires is not None
        and sig is not None
        and verify_signed_asset_params(asset_id, expires, sig, settings.signed_url_secret)
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired signed URL.")

    asset = db.get(TrackAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track asset not found.")

    try:
        file_path = resolve_storage_path(settings.storage_root, asset.storage_path)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    return stream_audio_file(
        file_path=file_path,
        mime_type=asset.mime_type,
        download_filename=f"track-{asset.id}{file_path.suffix or '.mp3'}",
        range_header=range_header,
    )


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(
    asset_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Delete an uploaded TrackAsset and remove its local file."""
    _ensure_tables(db)
    asset = db.get(TrackAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track asset not found.")
    rel_path = asset.storage_path
    db.delete(asset)
    db.commit()
    try:
        resolve_storage_path(settings.storage_root, rel_path).unlink(missing_ok=True)
    except ValueError:
        pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)
