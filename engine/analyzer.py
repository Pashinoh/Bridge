"""P1-A: Audio segment trimming (FFmpeg) and Librosa analysis interface."""

from __future__ import annotations

from pathlib import Path

from engine.contracts import AudioAnalysisResult


def trim_boundary_segment(
    input_path: Path,
    output_path: Path,
    segment_type: str,
    max_seconds: float = 15.0,
) -> Path:
    """Trim up to `max_seconds` from track outro or intro using FFmpeg."""
    raise NotImplementedError("Implemented in P1-A (engine/analyzer.py)")


def analyze_segment(
    audio_path: Path,
    track_id: str,
    asset_version: str,
) -> AudioAnalysisResult:
    """Extract BPM, key/scale, energy profile, and segment metadata using Librosa."""
    raise NotImplementedError("Implemented in P1-A (engine/analyzer.py)")
