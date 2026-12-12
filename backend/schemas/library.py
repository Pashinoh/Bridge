"""P0-A frozen API schemas for library, assets, analysis, signed URLs, and Guest Demo."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from engine.contracts import AudioAnalysisResult


class TrackCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    artist: str = Field(default="Unknown Artist", max_length=255)
    album: str = Field(default="Unknown Album", max_length=255)
    duration_ms: int = Field(..., gt=0)
    artwork_url: str | None = None
    source_type: str = "local_upload"


class TrackAssetResponse(BaseModel):
    id: UUID
    track_id: UUID
    mime_type: str
    file_size: int
    checksum: str
    sample_rate: int | None = None
    channels: int | None = None
    stream_url: str
    created_at: datetime


class TrackResponse(BaseModel):
    id: UUID
    title: str
    artist: str
    album: str
    duration_ms: int
    artwork_url: str | None = None
    source_type: str
    asset: TrackAssetResponse | None = None
    analysis: AudioAnalysisResult | None = None
    created_at: datetime
    updated_at: datetime


class AnalysisRequest(BaseModel):
    track_id: UUID
    force: bool = False


class AnalysisResponse(BaseModel):
    id: UUID
    track_id: UUID
    result: AudioAnalysisResult
    created_at: datetime


class SignedUrlResponse(BaseModel):
    asset_id: UUID
    signed_url: str
    expires_at: datetime


class GuestDemoResponse(BaseModel):
    playlist_id: UUID
    name: str
    tracks: list[TrackResponse]
    prewarmed_pairs: int = 0
