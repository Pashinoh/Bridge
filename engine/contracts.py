"""Frozen Phase 0 contracts for Bridge audio analysis, planning, and generation."""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class AvailabilityStatus(str, Enum):
    AVAILABLE = "available"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


class EnergyDirection(str, Enum):
    LOW_TO_HIGH = "low_to_high"
    HIGH_TO_LOW = "high_to_low"
    STABLE = "stable"


class BridgeStyle(str, Enum):
    AMBIENT = "ambient"
    PIANO = "piano"
    ELECTRONIC = "electronic"
    CINEMATIC = "cinematic"


class GeneratorSource(str, Enum):
    HOSTED_AI = "hosted_ai"
    FLUIDSYNTH_FALLBACK = "fluidsynth_fallback"


class AudioSegmentMetadata(BaseModel):
    """Metadata for a trimmed intro or outro audio segment."""

    segment_type: str = Field(..., description="'intro' or 'outro'")
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., ge=0)
    duration_ms: int = Field(..., ge=0)
    silence_trimmed: bool = False
    storage_ref: str | None = None


class EnergyProfile(BaseModel):
    """Energy summary extracted from a track or segment."""

    mean_energy: float = Field(..., ge=0.0, le=1.0)
    intro_energy: float | None = Field(default=None, ge=0.0, le=1.0)
    outro_energy: float | None = Field(default=None, ge=0.0, le=1.0)
    curve: list[float] = Field(default_factory=list)


class AudioAnalysisResult(BaseModel):
    """P0-A frozen contract returned by engine.analyzer."""

    track_id: str
    asset_version: str
    analyzer_version: str = "librosa-v1"
    availability: AvailabilityStatus = AvailabilityStatus.AVAILABLE
    bpm: float | None = Field(default=None, gt=0.0)
    bpm_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    key: str | None = None
    scale: str | None = None
    key_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    energy_profile: EnergyProfile | None = None
    intro_segment: AudioSegmentMetadata | None = None
    outro_segment: AudioSegmentMetadata | None = None


class TransitionPlanPayload(BaseModel):
    """P0-A frozen contract produced by engine.planner and consumed by AI & MIDI engines."""

    source_track_id: str
    target_track_id: str
    source_asset_version: str
    target_asset_version: str
    source_segment_ref: str | None = None
    target_segment_ref: str | None = None
    source_bpm: float | None = Field(default=None, gt=0.0)
    target_bpm: float | None = Field(default=None, gt=0.0)
    bridge_bpm: float = Field(default=120.0, gt=0.0)
    source_key: str | None = None
    target_key: str | None = None
    bridge_key: str = "C"
    bridge_scale: str = "major"
    energy_direction: EnergyDirection = EnergyDirection.STABLE
    duration_seconds: int = Field(default=12, ge=8, le=20)
    style: BridgeStyle = BridgeStyle.AMBIENT
    instruments: list[str] = Field(default_factory=lambda: ["piano", "pad"])
    prompt: str = ""
    generation_parameters: dict[str, Any] = Field(default_factory=dict)
    planner_version: str = "planner-v1"


class NormalizedAudioResult(BaseModel):
    """P1-B validated audio output contract returned by normalizer."""

    file_path: str
    mime_type: str = "audio/mpeg"
    duration_seconds: float = Field(..., gt=0.0)
    sample_rate: int = 44100
    channels: int = 2
    bitrate_kbps: int = 192
    generator_source: GeneratorSource
    is_valid: bool = True
    warnings: list[str] = Field(default_factory=list)


def compute_bridge_cache_key(
    source_track_id: str,
    target_track_id: str,
    source_asset_version: str,
    target_asset_version: str,
    duration_seconds: int,
    style: str,
    energy_direction: str,
    instruments: list[str],
    planner_version: str = "planner-v1",
) -> str:
    """Compute a deterministic SHA-256 cache key for a track pair and generation parameters."""
    canonical = {
        "source_track_id": source_track_id,
        "target_track_id": target_track_id,
        "source_asset_version": source_asset_version,
        "target_asset_version": target_asset_version,
        "duration_seconds": duration_seconds,
        "style": style,
        "energy_direction": energy_direction,
        "instruments": sorted(instruments),
        "planner_version": planner_version,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
