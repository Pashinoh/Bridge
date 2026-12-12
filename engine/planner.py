"""P1-A: Deterministic JSON Transition Planner interface."""

from __future__ import annotations

from engine.contracts import (
    AudioAnalysisResult,
    BridgeStyle,
    EnergyDirection,
    TransitionPlanPayload,
)


def build_transition_plan(
    song_a: AudioAnalysisResult,
    song_b: AudioAnalysisResult,
    duration_seconds: int = 12,
    style: BridgeStyle = BridgeStyle.AMBIENT,
    energy_direction: EnergyDirection | None = None,
    instruments: list[str] | None = None,
) -> TransitionPlanPayload:
    """Build a deterministic TransitionPlanPayload from Song A and Song B analyses."""
    raise NotImplementedError("Implemented in P1-A (engine/planner.py)")
