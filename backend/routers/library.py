"""P1-A: Library tracks and playlists router (/api/v1/library)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, inspect, or_, select
from sqlalchemy.orm import Session, joinedload

from backend.core.config import Settings, get_settings
from backend.db import get_db
from backend.models.library import Playlist, PlaylistTrack, Track, ensure_library_tables
from backend.schemas.library import TrackCreateRequest
from backend.services.library_service import (
    PlaylistResponse,
    PlaylistTrackItemResponse,
    TrackExtendedResponse,
    track_to_response,
)
from backend.services.storage import resolve_storage_path

router = APIRouter(prefix="/library", tags=["library"])


class TrackUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    artist: str | None = Field(default=None, max_length=255)
    album: str | None = Field(default=None, max_length=255)
    is_favorite: bool | None = None
    mark_played: bool = False


class PlaylistCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(default="", max_length=512)
    track_ids: list[UUID] = Field(default_factory=list)


class PlaylistUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=512)
    track_ids: list[UUID] | None = None


def _ensure_tables(db: Session) -> None:
    bind = db.get_bind()
    if not inspect(bind).has_table("tracks"):
        ensure_library_tables(bind)


def _playlist_to_response(playlist: Playlist) -> PlaylistResponse:
    items: list[PlaylistTrackItemResponse] = []
    for entry in sorted(playlist.items, key=lambda x: x.position):
        if entry.track is None:
            continue
        base = track_to_response(entry.track)
        items.append(
            PlaylistTrackItemResponse(
                **base.model_dump(),
                position=entry.position,
            )
        )
    return PlaylistResponse(
        id=playlist.id,
        name=playlist.name,
        description=playlist.description,
        is_demo=playlist.is_demo,
        tracks=items,
    )


@router.get("/tracks", response_model=list[TrackExtendedResponse])
def list_tracks(
    q: str | None = Query(default=None),
    sort: str = Query(default="recent", pattern="^(recent|title|artist)$"),
    favorites_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[TrackExtendedResponse]:
    """List library tracks with optional search, sorting, and favorite filter."""
    _ensure_tables(db)
    stmt = select(Track).options(joinedload(Track.assets), joinedload(Track.analyses))
    if favorites_only:
        stmt = stmt.where(Track.is_favorite.is_(True))
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Track.title.ilike(pattern),
                Track.artist.ilike(pattern),
                Track.album.ilike(pattern),
            )
        )

    if sort == "title":
        stmt = stmt.order_by(asc(Track.title))
    elif sort == "artist":
        stmt = stmt.order_by(asc(Track.artist), asc(Track.title))
    else:
        stmt = stmt.order_by(desc(Track.created_at))

    rows = db.scalars(stmt.limit(limit)).unique().all()
    return [track_to_response(t) for t in rows]


@router.post("/tracks", response_model=TrackExtendedResponse, status_code=status.HTTP_201_CREATED)
def create_track(
    payload: TrackCreateRequest,
    db: Session = Depends(get_db),
) -> TrackExtendedResponse:
    """Create a track metadata entry."""
    _ensure_tables(db)
    track = Track(
        title=payload.title.strip(),
        artist=payload.artist.strip() or "Unknown Artist",
        album=payload.album.strip() or "Unknown Album",
        duration_ms=payload.duration_ms,
        artwork_url=payload.artwork_url,
        source_type=payload.source_type,
    )
    db.add(track)
    db.commit()
    db.refresh(track)
    return track_to_response(track)


@router.get("/tracks/{track_id}", response_model=TrackExtendedResponse)
def get_track(
    track_id: UUID,
    db: Session = Depends(get_db),
) -> TrackExtendedResponse:
    """Retrieve track metadata, asset reference, and latest analysis."""
    _ensure_tables(db)
    track = db.scalars(
        select(Track)
        .options(joinedload(Track.assets), joinedload(Track.analyses))
        .where(Track.id == track_id)
    ).unique().first()
    if track is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found.")
    return track_to_response(track)


@router.patch("/tracks/{track_id}", response_model=TrackExtendedResponse)
def update_track(
    track_id: UUID,
    payload: TrackUpdateRequest,
    db: Session = Depends(get_db),
) -> TrackExtendedResponse:
    """Update track metadata, toggle favorite, or increment play count."""
    _ensure_tables(db)
    track = db.scalars(
        select(Track)
        .options(joinedload(Track.assets), joinedload(Track.analyses))
        .where(Track.id == track_id)
    ).unique().first()
    if track is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found.")

    if payload.title is not None:
        track.title = payload.title.strip()
    if payload.artist is not None:
        track.artist = payload.artist.strip() or "Unknown Artist"
    if payload.album is not None:
        track.album = payload.album.strip() or "Unknown Album"
    if payload.is_favorite is not None:
        track.is_favorite = payload.is_favorite
    if payload.mark_played:
        track.play_count += 1
        track.last_played_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(track)
    return track_to_response(track)


@router.delete("/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_track(
    track_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Delete a track and clean up its associated audio asset files."""
    _ensure_tables(db)
    track = db.scalars(
        select(Track)
        .options(joinedload(Track.assets))
        .where(Track.id == track_id)
    ).unique().first()
    if track is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found.")

    storage_paths = [asset.storage_path for asset in track.assets]
    db.delete(track)
    db.commit()

    for rel in storage_paths:
        try:
            resolve_storage_path(settings.storage_root, rel).unlink(missing_ok=True)
        except ValueError:
            pass

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/playlists", response_model=list[PlaylistResponse])
def list_playlists(
    db: Session = Depends(get_db),
) -> list[PlaylistResponse]:
    """List saved and demo playlists with ordered tracks."""
    _ensure_tables(db)
    rows = db.scalars(
        select(Playlist)
        .options(
            joinedload(Playlist.items)
            .joinedload(PlaylistTrack.track)
            .joinedload(Track.assets),
            joinedload(Playlist.items)
            .joinedload(PlaylistTrack.track)
            .joinedload(Track.analyses),
        )
        .order_by(desc(Playlist.is_demo), desc(Playlist.created_at))
    ).unique().all()
    return [_playlist_to_response(p) for p in rows]


@router.post("/playlists", response_model=PlaylistResponse, status_code=status.HTTP_201_CREATED)
def create_playlist(
    payload: PlaylistCreateRequest,
    db: Session = Depends(get_db),
) -> PlaylistResponse:
    """Create a playlist (or save current queue as a playlist)."""
    _ensure_tables(db)
    playlist = Playlist(name=payload.name.strip(), description=payload.description.strip(), is_demo=False)
    db.add(playlist)
    db.flush()

    for pos, tid in enumerate(payload.track_ids):
        if db.get(Track, tid) is not None:
            db.add(PlaylistTrack(playlist_id=playlist.id, track_id=tid, position=pos))

    db.commit()
    reloaded = db.scalars(
        select(Playlist)
        .options(
            joinedload(Playlist.items).joinedload(PlaylistTrack.track).joinedload(Track.assets),
            joinedload(Playlist.items).joinedload(PlaylistTrack.track).joinedload(Track.analyses),
        )
        .where(Playlist.id == playlist.id)
        .execution_options(populate_existing=True)
    ).unique().first()
    return _playlist_to_response(reloaded or playlist)


@router.patch("/playlists/{playlist_id}", response_model=PlaylistResponse)
def update_playlist(
    playlist_id: UUID,
    payload: PlaylistUpdateRequest,
    db: Session = Depends(get_db),
) -> PlaylistResponse:
    """Rename a playlist or update its track ordering."""
    _ensure_tables(db)
    playlist = db.scalars(
        select(Playlist)
        .options(
            joinedload(Playlist.items).joinedload(PlaylistTrack.track).joinedload(Track.assets),
            joinedload(Playlist.items).joinedload(PlaylistTrack.track).joinedload(Track.analyses),
        )
        .where(Playlist.id == playlist_id)
    ).unique().first()
    if playlist is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found.")

    if payload.name is not None:
        playlist.name = payload.name.strip()
    if payload.description is not None:
        playlist.description = payload.description.strip()
    if payload.track_ids is not None:
        playlist.items.clear()
        db.flush()
        for pos, tid in enumerate(payload.track_ids):
            if db.get(Track, tid) is not None:
                db.add(PlaylistTrack(playlist_id=playlist.id, track_id=tid, position=pos))

    db.commit()
    reloaded = db.scalars(
        select(Playlist)
        .options(
            joinedload(Playlist.items).joinedload(PlaylistTrack.track).joinedload(Track.assets),
            joinedload(Playlist.items).joinedload(PlaylistTrack.track).joinedload(Track.analyses),
        )
        .where(Playlist.id == playlist.id)
        .execution_options(populate_existing=True)
    ).unique().first()
    return _playlist_to_response(reloaded or playlist)


@router.delete("/playlists/{playlist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_playlist(
    playlist_id: UUID,
    db: Session = Depends(get_db),
) -> Response:
    """Delete a user playlist."""
    _ensure_tables(db)
    playlist = db.get(Playlist, playlist_id)
    if playlist is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found.")
    db.delete(playlist)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
