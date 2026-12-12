"""P1-C: Deterministic MIDI + FluidSynth fallback renderer."""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from engine.contracts import (
    BridgeStyle,
    EnergyDirection,
    GeneratorSource,
    NormalizedAudioResult,
    TransitionPlanPayload,
)
from engine.deepseek_composer import DeepSeekComposition, compose_with_deepseek
from engine.normalizer import normalize_and_validate_audio

DEFAULT_SOUNDFONT_CANDIDATES: tuple[Path, ...] = (
    Path("/usr/share/sounds/sf2/FluidR3_GM.sf2"),
    Path("/usr/share/soundfonts/FluidR3_GM.sf2"),
    Path("/usr/share/sounds/sf2/default-GM.sf2"),
    Path("/usr/share/soundfonts/default.sf2"),
)

NOTE_TO_SEMITONE: dict[str, int] = {
    "C": 0,
    "B#": 0,
    "C#": 1,
    "DB": 1,
    "D": 2,
    "D#": 3,
    "EB": 3,
    "E": 4,
    "FB": 4,
    "F": 5,
    "E#": 5,
    "F#": 6,
    "GB": 6,
    "G": 7,
    "G#": 8,
    "AB": 8,
    "A": 9,
    "A#": 10,
    "BB": 10,
    "B": 11,
    "CB": 11,
}

GM_PROGRAM_MAP: dict[str, int] = {
    "piano": 0,      # Acoustic Grand Piano
    "synth": 90,     # Pad 3 (Polysynth)
    "strings": 48,   # String Ensemble 1
    "pad": 89,       # Pad 2 (Warm)
    "bass": 33,      # Electric Bass (finger)
}

STYLE_DEFAULT_PROGRAMS: dict[BridgeStyle, tuple[int, int]] = {
    BridgeStyle.AMBIENT: (89, 0),      # Warm Pad + Piano
    BridgeStyle.PIANO: (0, 89),        # Piano + Warm Pad
    BridgeStyle.ELECTRONIC: (90, 81),  # Polysynth + Lead 2 (Sawtooth)
    BridgeStyle.CINEMATIC: (48, 0),    # String Ensemble + Piano
}

PPQN = 480


@dataclass(frozen=True)
class _MidiNote:
    channel: int
    pitch: int
    start_tick: int
    duration_ticks: int
    velocity: int


def _encode_vlq(value: int) -> bytes:
    """Encode a non-negative integer as a MIDI variable-length quantity."""
    if value < 0:
        raise ValueError(f"MIDI delta time cannot be negative: {value}")
    chunks = [value & 0x7F]
    value >>= 7
    while value:
        chunks.append((value & 0x7F) | 0x80)
        value >>= 7
    chunks.reverse()
    return bytes(chunks)


def _build_track_chunk(events: list[tuple[int, int, bytes]]) -> bytes:
    """Sort absolute-tick MIDI events and serialize into an MTrk chunk."""
    ordered = sorted(events, key=lambda item: (item[0], item[1]))
    payload = bytearray()
    prev_tick = 0
    for tick, _, raw in ordered:
        delta = tick - prev_tick
        prev_tick = tick
        payload.extend(_encode_vlq(delta))
        payload.extend(raw)
    payload.extend(_encode_vlq(0))
    payload.extend(b"\xFF\x2F\x00")
    return b"MTrk" + struct.pack(">I", len(payload)) + bytes(payload)


def _parse_key_semitone(key: str | None) -> int | None:
    """Resolve a key label such as 'C', 'F#', or 'Am' to a pitch class (0-11)."""
    if not key:
        return None
    cleaned = key.strip().upper().replace("MAJOR", "").replace("MINOR", "").strip()
    if len(cleaned) > 1 and cleaned.endswith("M") and cleaned not in {"AM", "BM", "CM", "DM", "EM", "FM", "GM"}:
        cleaned = cleaned[:-1]
    elif len(cleaned) >= 2 and cleaned.endswith("M") and cleaned[:-1] in NOTE_TO_SEMITONE:
        cleaned = cleaned[:-1]
    return NOTE_TO_SEMITONE.get(cleaned)


def _scale_intervals(scale: str | None) -> tuple[int, ...]:
    normalized = (scale or "major").strip().lower()
    if "minor" in normalized or normalized in {"aeolian", "m"}:
        return (0, 2, 3, 5, 7, 8, 10)
    if "dorian" in normalized:
        return (0, 2, 3, 5, 7, 9, 10)
    if "mixolydian" in normalized:
        return (0, 2, 4, 5, 7, 9, 10)
    return (0, 2, 4, 5, 7, 9, 11)


def _diatonic_chord(root_semitone: int, scale: tuple[int, ...], degree: int, octave: int = 4) -> list[int]:
    """Build a 3-note triad in close voicing around the requested octave."""
    base_midi = (octave + 1) * 12 + root_semitone
    indices = (degree % 7, (degree + 2) % 7, (degree + 4) % 7)
    notes: list[int] = []
    for idx, scale_pos in enumerate(indices):
        semitone_offset = scale[scale_pos]
        pitch = base_midi + semitone_offset + (12 if scale_pos < indices[0] and idx > 0 else 0)
        while pitch > 76:
            pitch -= 12
        while pitch < 52:
            pitch += 12
        notes.append(pitch)
    return sorted(notes)


def _velocity_for_progress(progress: float, direction: EnergyDirection, base: int = 72) -> int:
    """Compute velocity shaped by energy direction and gentle boundary envelope."""
    clamped_progress = max(0.0, min(1.0, progress))
    if direction == EnergyDirection.LOW_TO_HIGH:
        shaped = 48 + round(48 * clamped_progress)
    elif direction == EnergyDirection.HIGH_TO_LOW:
        shaped = 94 - round(48 * clamped_progress)
    else:
        shaped = base

    # Gentle fade-in on entry and fade-out near release to prevent harsh transitions.
    if clamped_progress < 0.08:
        shaped = int(shaped * (0.7 + 0.3 * (clamped_progress / 0.08)))
    elif clamped_progress > 0.90:
        tail = (1.0 - clamped_progress) / 0.10
        shaped = int(shaped * (0.65 + 0.35 * max(0.0, tail)))
    return max(28, min(118, shaped))


def _resolve_programs(plan: TransitionPlanPayload) -> tuple[int, int, int]:
    """Select GM program numbers for pad/chords, lead/arpeggio, and bass."""
    default_pad, default_lead = STYLE_DEFAULT_PROGRAMS.get(plan.style, (89, 0))
    mapped = [GM_PROGRAM_MAP[inst.strip().lower()] for inst in plan.instruments if inst.strip().lower() in GM_PROGRAM_MAP]
    pad_prog = mapped[0] if mapped else default_pad
    lead_prog = mapped[1] if len(mapped) > 1 else (mapped[0] if mapped and mapped[0] != default_lead else default_lead)
    bass_prog = 38 if plan.style == BridgeStyle.ELECTRONIC else 33
    return pad_prog, lead_prog, bass_prog


def build_midi_bytes(plan: TransitionPlanPayload) -> bytes:
    """Build deterministic Standard MIDI File (Format 1) bytes from a transition plan."""
    bpm = max(40.0, min(220.0, float(plan.bridge_bpm or 120.0)))
    us_per_quarter = round(60_000_000 / bpm)
    total_beats = max(4.0, (bpm / 60.0) * float(plan.duration_seconds))
    total_ticks = max(PPQN * 4, int(round(total_beats * PPQN)))
    # Leave a short tail before target duration so FluidSynth releases sustain cleanly.
    active_ticks = max(PPQN * 2, total_ticks - int(PPQN * 0.5))

    bridge_root = _parse_key_semitone(plan.bridge_key)
    if bridge_root is None:
        bridge_root = _parse_key_semitone(plan.source_key) or _parse_key_semitone(plan.target_key) or 0
    source_root = _parse_key_semitone(plan.source_key)
    target_root = _parse_key_semitone(plan.target_key)

    scale = _scale_intervals(plan.bridge_scale)
    is_minor = "minor" in (plan.bridge_scale or "").lower()
    # 4-bar chord degrees (0-based): minor -> i-VI-III-VII, major -> I-V-vi-IV
    progression = (0, 5, 2, 6) if is_minor else (0, 4, 5, 3)

    step_ticks = max(PPQN * 2, active_ticks // 4)
    if plan.style == BridgeStyle.ELECTRONIC:
        arp_step = PPQN // 2  # Eighth-note pulse
    elif plan.style == BridgeStyle.PIANO:
        arp_step = PPQN // 2
    else:
        arp_step = PPQN  # Quarter-note gentle movement

    notes: list[_MidiNote] = []
    chord_windows = 4
    for idx in range(chord_windows):
        window_start = idx * step_ticks
        if window_start >= active_ticks:
            break
        window_end = active_ticks if idx == chord_windows - 1 else min(active_ticks, (idx + 1) * step_ticks)
        window_dur = max(PPQN // 2, window_end - window_start)

        # Harmonically pivot from source_key on first bar and toward target_key on last bar when available.
        root = bridge_root
        degree = progression[idx % len(progression)]
        if idx == 0 and source_root is not None:
            root = source_root
            degree = 0
        elif idx == chord_windows - 1 and target_root is not None:
            root = target_root
            degree = 4 if target_root == bridge_root else 0

        triad = _diatonic_chord(root, scale, degree, octave=4)
        progress = window_start / max(1, active_ticks)
        pad_vel = _velocity_for_progress(progress, plan.energy_direction, base=66)

        # Channel 0: Sustained harmonic pad/chords
        for pitch in triad:
            notes.append(
                _MidiNote(
                    channel=0,
                    pitch=pitch,
                    start_tick=window_start,
                    duration_ticks=max(PPQN // 2, window_dur - 20),
                    velocity=pad_vel,
                )
            )

        # Channel 2: Root bass anchor
        bass_pitch = 36 + root + (scale[degree % 7] if root == bridge_root else 0)
        while bass_pitch < 36:
            bass_pitch += 12
        while bass_pitch > 50:
            bass_pitch -= 12
        notes.append(
            _MidiNote(
                channel=2,
                pitch=bass_pitch,
                start_tick=window_start,
                duration_ticks=max(PPQN // 2, window_dur - 30),
                velocity=max(36, pad_vel - 6),
            )
        )

        # Channel 1: Melodic/arpeggiated bridge voice
        arp_pattern = triad + [triad[1] + 12 if plan.energy_direction != EnergyDirection.HIGH_TO_LOW else triad[0]]
        cursor = window_start
        arp_idx = 0
        while cursor + (arp_step // 2) <= window_end:
            sub_progress = cursor / max(1, active_ticks)
            lead_vel = _velocity_for_progress(sub_progress, plan.energy_direction, base=74)
            pitch = arp_pattern[arp_idx % len(arp_pattern)]
            # Sparse texture at the very start/end depending on energy curve
            skip_step = (
                plan.energy_direction == EnergyDirection.LOW_TO_HIGH and sub_progress < 0.25 and arp_idx % 2 == 1
            ) or (
                plan.energy_direction == EnergyDirection.HIGH_TO_LOW and sub_progress > 0.75 and arp_idx % 2 == 1
            )
            if not skip_step:
                note_dur = max(PPQN // 4, min(arp_step - 15, window_end - cursor))
                notes.append(
                    _MidiNote(
                        channel=1,
                        pitch=min(88, pitch),
                        start_tick=cursor,
                        duration_ticks=note_dur,
                        velocity=lead_vel,
                    )
                )
            cursor += arp_step
            arp_idx += 1

    # Track 0: Tempo & Time Signature meta track
    tempo_bytes = struct.pack(">I", us_per_quarter)[1:]
    meta_events: list[tuple[int, int, bytes]] = [
        (0, 0, b"\xFF\x58\x04\x04\x02\x18\x08"),  # 4/4 time
        (0, 1, b"\xFF\x51\x03" + tempo_bytes),     # Tempo
    ]

    pad_prog, lead_prog, bass_prog = _resolve_programs(plan)
    channel_events: dict[int, list[tuple[int, int, bytes]]] = {
        0: [(0, 0, bytes([0xC0 | 0, pad_prog])), (0, 1, bytes([0xB0 | 0, 7, 92]))],
        1: [(0, 0, bytes([0xC0 | 1, lead_prog])), (0, 1, bytes([0xB0 | 1, 7, 98]))],
        2: [(0, 0, bytes([0xC0 | 2, bass_prog])), (0, 1, bytes([0xB0 | 2, 7, 86]))],
    }

    for note in notes:
        ch = note.channel
        channel_events[ch].append((note.start_tick, 2, bytes([0x90 | ch, note.pitch, note.velocity])))
        channel_events[ch].append((note.start_tick + note.duration_ticks, 1, bytes([0x80 | ch, note.pitch, 0])))

    tracks = [_build_track_chunk(meta_events)]
    for ch in (0, 1, 2):
        tracks.append(_build_track_chunk(channel_events[ch]))

    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQN)
    return header + b"".join(tracks)


def build_midi_bytes_from_deepseek(composition: DeepSeekComposition) -> bytes:
    """Serialize a DeepSeekComposition into SMF Format 1 MIDI bytes."""
    bpm = max(40.0, min(220.0, float(composition.bpm)))
    us_per_quarter = int(round(60_000_000.0 / bpm))
    tempo_bytes = struct.pack(">I", us_per_quarter)[1:]
    meta_events: list[tuple[int, int, bytes]] = [
        (0, 0, b"\xFF\x58\x04\x04\x02\x18\x08"),
        (0, 1, b"\xFF\x51\x03" + tempo_bytes),
    ]
    channel_events: dict[int, list[tuple[int, int, bytes]]] = {
        0: [(0, 0, bytes([0xC0 | 0, composition.chords_program])), (0, 1, bytes([0xB0 | 0, 7, 96]))],
        1: [(0, 0, bytes([0xC0 | 1, composition.pad_program])), (0, 1, bytes([0xB0 | 1, 7, 88]))],
    }
    for note in composition.notes:
        ch = 0 if note.channel == 0 else 1
        start_tick = max(0, int(round(note.start_beat * PPQN)))
        dur_ticks = max(PPQN // 4, int(round(note.duration_beats * PPQN)))
        channel_events[ch].append((start_tick, 2, bytes([0x90 | ch, note.pitch, note.velocity])))
        channel_events[ch].append((start_tick + dur_ticks, 1, bytes([0x80 | ch, note.pitch, 0])))

    tracks = [_build_track_chunk(meta_events)]
    for ch in (0, 1):
        tracks.append(_build_track_chunk(channel_events[ch]))

    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQN)
    return header + b"".join(tracks)


def resolve_soundfont_path(soundfont_path: Path | None = None) -> Path:
    """Locate an installed .sf2 SoundFont or raise FileNotFoundError."""
    if soundfont_path is not None:
        if soundfont_path.is_file():
            return soundfont_path
        raise FileNotFoundError(f"Configured SoundFont not found: {soundfont_path}")

    for candidate in DEFAULT_SOUNDFONT_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "No GM SoundFont (.sf2) found. Checked: "
        + ", ".join(str(p) for p in DEFAULT_SOUNDFONT_CANDIDATES)
    )


def _fallback_normalize_and_validate(
    input_path: Path,
    output_path: Path,
    target_duration_seconds: float,
    min_duration_seconds: float,
    max_duration_seconds: float,
) -> NormalizedAudioResult:
    """Normalize rendered WAV to 44.1 kHz / stereo / 192 kbps MP3 and validate via ffprobe."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg binary is required to normalize MIDI fallback output.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fade_out_start = max(0.5, target_duration_seconds - 0.35)
    filter_expr = f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_start:.2f}:d=0.35"

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(input_path),
        "-af",
        filter_expr,
        "-ar",
        "44100",
        "-ac",
        "2",
    ]
    if output_path.suffix.lower() == ".wav":
        cmd.extend(["-c:a", "pcm_s16le", str(output_path)])
        mime_type = "audio/wav"
        bitrate_kbps = 1411
    else:
        cmd.extend(["-b:a", "192k", str(output_path)])
        mime_type = "audio/mpeg"
        bitrate_kbps = 192

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0 or not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg normalization failed: {proc.stderr.strip()}")

    measured_duration = target_duration_seconds
    sample_rate = 44100
    channels = 2
    warnings: list[str] = []

    ffprobe_bin = shutil.which("ffprobe")
    if ffprobe_bin:
        probe = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,sample_rate,channels",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if probe.returncode != 0:
            raise RuntimeError(f"ffprobe validation failed: {probe.stderr.strip()}")
        info = json.loads(probe.stdout or "{}")
        audio_streams = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
        if not audio_streams:
            raise RuntimeError("Normalized MIDI fallback file contains no audio stream.")
        stream = audio_streams[0]
        sample_rate = int(stream.get("sample_rate") or 44100)
        channels = int(stream.get("channels") or 2)
        raw_dur = info.get("format", {}).get("duration")
        if raw_dur is not None:
            measured_duration = float(raw_dur)
        if sample_rate != 44100 or channels != 2:
            warnings.append(f"Unexpected stream format: {sample_rate} Hz, {channels} ch")
        if measured_duration < min_duration_seconds or measured_duration > max_duration_seconds:
            raise RuntimeError(
                f"Normalized MIDI duration {measured_duration:.2f}s outside bounds "
                f"[{min_duration_seconds:.2f}s, {max_duration_seconds:.2f}s]."
            )

    return NormalizedAudioResult(
        file_path=str(output_path),
        mime_type=mime_type,
        duration_seconds=measured_duration,
        sample_rate=sample_rate,
        channels=channels,
        bitrate_kbps=bitrate_kbps,
        generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK,
        is_valid=True,
        warnings=warnings,
    )


def render_midi_fallback(
    plan: TransitionPlanPayload,
    output_path: Path,
    soundfont_path: Path | None = None,
) -> NormalizedAudioResult:
    """Generate MIDI from `plan`, render via FluidSynth, and normalize/validate output."""
    fluidsynth_bin = shutil.which("fluidsynth")
    if not fluidsynth_bin:
        raise RuntimeError("fluidsynth binary is not installed or not in PATH.")

    resolved_sf2 = resolve_soundfont_path(soundfont_path)
    if os.getenv("DEEPSEEK_API_KEY", "").strip():
        try:
            composition = compose_with_deepseek(
                plan,
                api_key=os.getenv("DEEPSEEK_API_KEY", "").strip(),
                base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip(),
                model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip(),
            )
            midi_bytes = build_midi_bytes_from_deepseek(composition)
        except Exception:
            midi_bytes = build_midi_bytes(plan)
    else:
        midi_bytes = build_midi_bytes(plan)

    with tempfile.TemporaryDirectory(prefix="bridge_midi_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        midi_file = tmp_path / "transition.mid"
        raw_wav = tmp_path / "rendered.wav"
        midi_file.write_bytes(midi_bytes)

        render_proc = subprocess.run(
            [
                fluidsynth_bin,
                "-ni",
                "-F",
                str(raw_wav),
                "-r",
                "44100",
                str(resolved_sf2),
                str(midi_file),
            ],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        if render_proc.returncode != 0 or not raw_wav.is_file() or raw_wav.stat().st_size == 0:
            raise RuntimeError(
                f"FluidSynth failed to render MIDI fallback: {render_proc.stderr.strip() or render_proc.stdout.strip()}"
            )

        min_dur = max(4.0, float(plan.duration_seconds) * 0.5)
        max_dur = max(30.0, float(plan.duration_seconds) + 5.0)
        try:
            return normalize_and_validate_audio(
                raw_wav,
                output_path,
                generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK,
                min_duration_seconds=min_dur,
                max_duration_seconds=max_dur,
            )
        except NotImplementedError:
            return _fallback_normalize_and_validate(
                input_path=raw_wav,
                output_path=output_path,
                target_duration_seconds=float(plan.duration_seconds),
                min_duration_seconds=min_dur,
                max_duration_seconds=max_dur,
            )
