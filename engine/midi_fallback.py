"""P1-C: Deterministic MIDI + FluidSynth fallback renderer interface."""

from __future__ import annotations

from pathlib import Path

from engine.contracts import NormalizedAudioResult, TransitionPlanPayload


def render_midi_fallback(
    plan: TransitionPlanPayload,
    output_path: Path,
    soundfont_path: Path | None = None,
) -> NormalizedAudioResult:
    """Generate MIDI from `plan`, render via FluidSynth, and normalize/validate output."""
    raise NotImplementedError("Implemented in P1-C (engine/midi_fallback.py)")
