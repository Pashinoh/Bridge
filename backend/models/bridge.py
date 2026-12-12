"""P1-C: ORM models for transition_plans, bridge_jobs, and bridge_assets."""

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
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base, engine as default_engine


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TransitionPlan(Base):
    """Planned musical transition between a Song A and Song B pair."""

    __tablename__ = "transition_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_track_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), index=True, nullable=False)
    target_track_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), index=True, nullable=False)
    source_asset_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    target_asset_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    style: Mapped[str] = mapped_column(String(32), nullable=False, default="ambient")
    energy_curve: Mapped[str] = mapped_column(String(32), nullable=False, default="stable")
    instruments: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    plan_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    planner_version: Mapped[str] = mapped_column(String(32), nullable=False, default="planner-v1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    jobs: Mapped[list[BridgeJob]] = relationship(back_populates="transition_plan", cascade="all, delete-orphan")


class BridgeJob(Base):
    """Asynchronous Bridge generation job lifecycle."""

    __tablename__ = "bridge_jobs"
    __table_args__ = (
        Index("ix_bridge_jobs_pair_status", "source_track_id", "target_track_id", "status"),
        Index("ix_bridge_jobs_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    transition_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transition_plans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_track_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), index=True, nullable=False)
    target_track_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), index=True, nullable=False)
    generation_parameters_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="fluidsynth_fallback")
    provider_job_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    generator_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bridge_assets.id", ondelete="SET NULL", use_alter=True, name="fk_bridge_jobs_result_asset_id"),
        nullable=True,
    )
    claimed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
    )

    transition_plan: Mapped[TransitionPlan] = relationship(back_populates="jobs")
    result_asset: Mapped[BridgeAsset | None] = relationship(
        "BridgeAsset",
        foreign_keys=[result_asset_id],
        post_update=True,
    )


class BridgeAsset(Base):
    """Generated or MIDI-fallback Bridge audio asset persisted on VPS 1 storage."""

    __tablename__ = "bridge_assets"
    __table_args__ = (
        Index(
            "ix_bridge_assets_cache_lookup",
            "source_track_id",
            "target_track_id",
            "generation_parameters_hash",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_track_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), index=True, nullable=False)
    target_track_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), index=True, nullable=False)
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bridge_jobs.id", ondelete="CASCADE", use_alter=True, name="fk_bridge_assets_job_id"),
        index=True,
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False, default="audio/mpeg")
    generator_source: Mapped[str] = mapped_column(String(32), nullable=False)
    generation_parameters_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


def ensure_bridge_tables(bind: Engine | Connection | None = None) -> None:
    """Idempotently create Bridge tables without requiring other domain tables yet."""
    target_bind = bind or default_engine
    bridge_tables: list[Table] = [
        Base.metadata.tables[TransitionPlan.__tablename__],
        Base.metadata.tables[BridgeJob.__tablename__],
        Base.metadata.tables[BridgeAsset.__tablename__],
    ]
    Base.metadata.create_all(
        bind=target_bind,
        tables=bridge_tables,
        checkfirst=True,
    )


init_bridge_schema = ensure_bridge_tables
