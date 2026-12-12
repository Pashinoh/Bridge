"""P1-A: ORM models for tracks, track_assets, audio_analyses, playlists, and playlist_tracks."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Connection,
    DateTime,
    Engine,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base, engine as default_engine


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Track(Base):
    """Canonical track identity and metadata."""

    __tablename__ = "tracks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    artist: Mapped[str] = mapped_column(String(255), nullable=False, default="Unknown Artist")
    album: Mapped[str] = mapped_column(String(255), nullable=False, default="Unknown Album")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    artwork_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False, default="local_upload")
    is_favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    play_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
    )

    assets: Mapped[list[TrackAsset]] = relationship(
        back_populates="track",
        cascade="all, delete-orphan",
        order_by="desc(TrackAsset.created_at)",
    )
    analyses: Mapped[list[AudioAnalysis]] = relationship(
        back_populates="track",
        cascade="all, delete-orphan",
        order_by="desc(AudioAnalysis.created_at)",
    )


class TrackAsset(Base):
    """Stored local audio file associated with a Track."""

    __tablename__ = "track_assets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    track_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tracks.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False, default="audio/mpeg")
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checksum: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    sample_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    channels: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    track: Mapped[Track] = relationship(back_populates="assets")


class AudioAnalysis(Base):
    """Cached audio analysis metadata for a track asset version."""

    __tablename__ = "audio_analyses"
    __table_args__ = (
        Index("ix_audio_analyses_lookup", "track_id", "asset_version", "analyzer_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    track_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tracks.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    asset_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    analyzer_version: Mapped[str] = mapped_column(String(64), nullable=False, default="librosa-v1")
    availability: Mapped[str] = mapped_column(String(32), nullable=False, default="available")
    bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    bpm_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    key: Mapped[str | None] = mapped_column(String(16), nullable=True)
    scale: Mapped[str | None] = mapped_column(String(32), nullable=True)
    key_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    energy_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    segment_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    track: Mapped[Track] = relationship(back_populates="analyses")


class Playlist(Base):
    """User or Guest Demo playlist."""

    __tablename__ = "playlists"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
    )

    items: Mapped[list[PlaylistTrack]] = relationship(
        back_populates="playlist",
        cascade="all, delete-orphan",
        order_by="PlaylistTrack.position",
    )


class PlaylistTrack(Base):
    """Ordered track membership inside a Playlist."""

    __tablename__ = "playlist_tracks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    playlist_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("playlists.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    track_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tracks.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    playlist: Mapped[Playlist] = relationship(back_populates="items")
    track: Mapped[Track] = relationship()


def ensure_library_tables(bind: Engine | Connection | None = None) -> None:
    """Idempotently create library, playlist, and analysis tables."""
    target_bind = bind or default_engine
    library_tables: list[Table] = [
        Base.metadata.tables[Track.__tablename__],
        Base.metadata.tables[TrackAsset.__tablename__],
        Base.metadata.tables[AudioAnalysis.__tablename__],
        Base.metadata.tables[Playlist.__tablename__],
        Base.metadata.tables[PlaylistTrack.__tablename__],
    ]
    Base.metadata.create_all(
        bind=target_bind,
        tables=library_tables,
        checkfirst=True,
    )
