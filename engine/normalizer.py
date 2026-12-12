"""P1-B: Shared FFmpeg audio normalizer and output validator interface."""

from __future__ import annotations

from pathlib import Path

from engine.contracts import GeneratorSource, NormalizedAudioResult


def normalize_and_validate_audio(
    input_path: Path,
    output_path: Path,
    generator_source: GeneratorSource,
    min_duration_seconds: float = 4.0,
    max_duration_seconds: float = 30.0,
) -> NormalizedAudioResult:
    """Normalize audio to 44.1 kHz, stereo, 192 kbps and validate stream integrity."""
    raise NotImplementedError("Implemented in P1-B (engine/normalizer.py)")
