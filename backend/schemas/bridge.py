"""P0-B frozen API schemas for transition plans, bridge jobs, and bridge assets."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field

from engine.contracts import (
    BridgeStyle,
    EnergyDirection,
    GeneratorSource,
    TransitionPlanPayload,
)


class BridgeJobStatus(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BridgeJobCreateRequest(BaseModel):
    source_track_id: UUID
    target_track_id: UUID
    duration_seconds: int = Field(default=12, ge=8, le=20)
    style: BridgeStyle = BridgeStyle.AMBIENT
    energy_direction: EnergyDirection | None = None
    instruments: list[str] = Field(default_factory=lambda: ["piano", "pad"])
    force_regenerate: bool = False


class BridgeAssetResponse(BaseModel):
    id: UUID
    source_track_id: UUID
    target_track_id: UUID
    job_id: UUID
    duration_seconds: float
    mime_type: str
    generator_source: GeneratorSource
    generation_parameters_hash: str
    audio_url: str
    cached: bool = False
    created_at: datetime


class BridgeJobResponse(BaseModel):
    id: UUID
    transition_plan_id: UUID
    source_track_id: UUID
    target_track_id: UUID
    status: BridgeJobStatus
    progress: int = Field(default=0, ge=0, le=100)
    provider: str
    generator_source: GeneratorSource | None = None
    cached: bool = False
    error_code: str | None = None
    error_message: str | None = None
    plan: TransitionPlanPayload | None = None
    result_asset: BridgeAssetResponse | None = None
    created_at: datetime
    updated_at: datetime


class InternalBridgeUploadMetadata(BaseModel):
    job_id: UUID
    generator_source: GeneratorSource
    duration_seconds: float
    mime_type: str = "audio/mpeg"
