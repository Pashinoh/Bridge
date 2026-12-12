"""P1-A: Audio analysis router (/api/v1/analysis)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, inspect, select
from sqlalchemy.orm import Session, joinedload

from backend.core.config import Settings, get_settings
from backend.db import get_db
from backend.models.library import AudioAnalysis, Track, ensure_library_tables
from backend.schemas.library import AnalysisRequest, AnalysisResponse
from backend.services.library_service import analysis_row_to_response, run_or_reuse_track_analysis

router = APIRouter(prefix="/analysis", tags=["analysis"])


def _ensure_tables(db: Session) -> None:
    bind = db.get_bind()
    if not inspect(bind).has_table("tracks"):
        ensure_library_tables(bind)


@router.post("", response_model=AnalysisResponse)
def analyze_track(
    payload: AnalysisRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalysisResponse:
    """Analyze a track (reusing cached AudioAnalysis unless `force=True`)."""
    _ensure_tables(db)
    track = db.scalars(
        select(Track)
        .options(joinedload(Track.assets))
        .where(Track.id == payload.track_id)
    ).unique().first()
    if track is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found.")
    if not track.assets:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Track has no uploaded audio asset.")

    row = run_or_reuse_track_analysis(db, track, track.assets[0], settings, force=payload.force)
    return analysis_row_to_response(row)


@router.get("/track/{track_id}", response_model=AnalysisResponse)
def get_latest_track_analysis(
    track_id: UUID,
    db: Session = Depends(get_db),
) -> AnalysisResponse:
    """Return latest cached AudioAnalysis for a given track ID."""
    _ensure_tables(db)
    row = db.scalars(
        select(AudioAnalysis)
        .where(AudioAnalysis.track_id == track_id)
        .order_by(desc(AudioAnalysis.created_at))
        .limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track analysis not found.")
    return analysis_row_to_response(row)


@router.get("/{analysis_id}", response_model=AnalysisResponse)
def get_analysis(
    analysis_id: UUID,
    db: Session = Depends(get_db),
) -> AnalysisResponse:
    """Return an AudioAnalysis record by ID."""
    _ensure_tables(db)
    row = db.get(AudioAnalysis, analysis_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis record not found.")
    return analysis_row_to_response(row)
