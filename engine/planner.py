"""P1-A: Deterministic JSON Transition Planner."""

from __future__ import annotations

from engine.contracts import (
    AudioAnalysisResult,
    BridgeStyle,
    EnergyDirection,
    TransitionPlanPayload,
)

STYLE_DEFAULT_INSTRUMENTS: dict[BridgeStyle, list[str]] = {
    BridgeStyle.AMBIENT: ["pad", "piano"],
    BridgeStyle.PIANO: ["piano", "strings"],
    BridgeStyle.ELECTRONIC: ["synth", "pad"],
    BridgeStyle.CINEMATIC: ["strings", "piano"],
}


def _reconcile_bpm(bpm_a: float | None, bpm_b: float | None) -> float:
    """Compute a musically smooth bridge BPM, adjusting half/double-time octave mismatches."""
    if bpm_a and bpm_b:
        adjusted_b = bpm_b
        if bpm_b > bpm_a * 1.65:
            adjusted_b = bpm_b / 2.0
        elif bpm_b < bpm_a * 0.60:
            adjusted_b = bpm_b * 2.0
        blended = (bpm_a + adjusted_b) / 2.0
        return round(max(55.0, min(185.0, blended)), 2)
    if bpm_a:
        return round(max(55.0, min(185.0, bpm_a)), 2)
    if bpm_b:
        return round(max(55.0, min(185.0, bpm_b)), 2)
    return 120.0


def _infer_energy_direction(
    song_a: AudioAnalysisResult,
    song_b: AudioAnalysisResult,
    explicit: EnergyDirection | None,
) -> EnergyDirection:
    if explicit is not None:
        return explicit
    outro_a = (
        song_a.energy_profile.outro_energy
        if song_a.energy_profile and song_a.energy_profile.outro_energy is not None
        else (song_a.energy_profile.mean_energy if song_a.energy_profile else None)
    )
    intro_b = (
        song_b.energy_profile.intro_energy
        if song_b.energy_profile and song_b.energy_profile.intro_energy is not None
        else (song_b.energy_profile.mean_energy if song_b.energy_profile else None)
    )
    if outro_a is not None and intro_b is not None:
        delta = intro_b - outro_a
        if delta > 0.10:
            return EnergyDirection.LOW_TO_HIGH
        if delta < -0.10:
            return EnergyDirection.HIGH_TO_LOW
    return EnergyDirection.STABLE


def build_transition_plan(
    song_a: AudioAnalysisResult,
    song_b: AudioAnalysisResult,
    duration_seconds: int = 12,
    style: BridgeStyle = BridgeStyle.AMBIENT,
    energy_direction: EnergyDirection | None = None,
    instruments: list[str] | None = None,
) -> TransitionPlanPayload:
    """Build a deterministic TransitionPlanPayload from Song A and Song B analyses."""
    clamped_duration = max(8, min(20, int(duration_seconds)))
    bridge_bpm = _reconcile_bpm(song_a.bpm, song_b.bpm)
    direction = _infer_energy_direction(song_a, song_b, energy_direction)

    bridge_key = song_b.key or song_a.key or "C"
    bridge_scale = song_b.scale or song_a.scale or "major"
    chosen_instruments = list(instruments) if instruments else list(STYLE_DEFAULT_INSTRUMENTS[style])

    tempo_clause = (
        f"gliding from {round(song_a.bpm)} BPM toward {round(song_b.bpm)} BPM around {round(bridge_bpm)} BPM"
        if song_a.bpm and song_b.bpm
        else f"at {round(bridge_bpm)} BPM"
    )
    key_clause = (
        f"bridging {song_a.key} {song_a.scale or ''} into {song_b.key} {song_b.scale or ''}".strip()
        if song_a.key and song_b.key
        else f"centered in {bridge_key} {bridge_scale}"
    )

    prompt = (
        f"Instrumental {style.value} musical transition ({clamped_duration}s), "
        f"{tempo_clause}, {key_clause}, {direction.value.replace('_', ' ')} energy arc, "
        f"performed with {', '.join(chosen_instruments)}, seamless outro-to-intro flow, no vocals."
    )

    return TransitionPlanPayload(
        source_track_id=song_a.track_id,
        target_track_id=song_b.track_id,
        source_asset_version=song_a.asset_version,
        target_asset_version=song_b.asset_version,
        source_segment_ref=song_a.outro_segment.storage_ref if song_a.outro_segment else None,
        target_segment_ref=song_b.intro_segment.storage_ref if song_b.intro_segment else None,
        source_bpm=song_a.bpm,
        target_bpm=song_b.bpm,
        bridge_bpm=bridge_bpm,
        source_key=song_a.key,
        target_key=song_b.key,
        bridge_key=bridge_key,
        bridge_scale=bridge_scale,
        energy_direction=direction,
        duration_seconds=clamped_duration,
        style=style,
        instruments=chosen_instruments,
        prompt=prompt,
        generation_parameters={
            "duration_seconds": clamped_duration,
            "style": style.value,
            "energy_direction": direction.value,
            "instruments": sorted(chosen_instruments),
            "bridge_bpm": bridge_bpm,
            "bridge_key": bridge_key,
            "bridge_scale": bridge_scale,
        },
        planner_version="planner-v1",
    )
