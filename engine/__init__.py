"""Shared Bridge audio intelligence and generation engine package."""

from engine.contracts import (
    AudioAnalysisResult,
    AudioSegmentMetadata,
    BridgeStyle,
    EnergyDirection,
    EnergyProfile,
    GeneratorSource,
    NormalizedAudioResult,
    TransitionPlanPayload,
    compute_bridge_cache_key,
)

__all__ = [
    "AudioAnalysisResult",
    "AudioSegmentMetadata",
    "BridgeStyle",
    "EnergyDirection",
    "EnergyProfile",
    "GeneratorSource",
    "NormalizedAudioResult",
    "TransitionPlanPayload",
    "compute_bridge_cache_key",
]
