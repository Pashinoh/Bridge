"""P1-B: Shared FFmpeg audio normalizer and output validator."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from engine.contracts import GeneratorSource, NormalizedAudioResult

TARGET_SAMPLE_RATE = 44100
TARGET_CHANNELS = 2
TARGET_BITRATE_KBPS = 192


class AudioValidationError(RuntimeError):
    """Raised when normalized audio fails integrity or bounds validation."""


def _run_command(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
    )


def _probe_audio(audio_path: Path) -> dict:
    proc = _run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,sample_rate,channels",
            "-of",
            "json",
            str(audio_path),
        ]
    )
    if proc.returncode != 0:
        raise AudioValidationError(
            f"ffprobe failed for {audio_path.name}: {proc.stderr.strip()}"
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise AudioValidationError(f"Invalid ffprobe JSON output: {exc}") from exc


def _detect_max_volume_db(audio_path: Path) -> float | None:
    proc = _run_command(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(audio_path),
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ]
    )
    match = re.search(r"max_volume:\s*([-\d.]+)\s*dB", proc.stderr)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _build_filter_chain(
    target_duration_seconds: float | None,
    apply_loudnorm: bool,
    fade_seconds: float,
) -> str | None:
    filters: list[str] = []
    if apply_loudnorm:
        filters.append("loudnorm=I=-14:TP=-1.5:LRA=11")

    if target_duration_seconds is not None and target_duration_seconds > 0:
        filters.append(f"atrim=0:{target_duration_seconds:.3f}")
        filters.append("asetpts=PTS-STARTPTS")
        if fade_seconds > 0 and target_duration_seconds > fade_seconds * 2:
            fade_out_start = max(0.0, target_duration_seconds - fade_seconds)
            filters.append(f"afade=t=in:st=0:d={fade_seconds:.2f}")
            filters.append(
                f"afade=t=out:st={fade_out_start:.2f}:d={fade_seconds:.2f}"
            )
    elif fade_seconds > 0:
        filters.append(f"afade=t=in:st=0:d={fade_seconds:.2f}")

    return ",".join(filters) if filters else None


def normalize_and_validate_audio(
    input_path: Path,
    output_path: Path,
    generator_source: GeneratorSource,
    min_duration_seconds: float = 4.0,
    max_duration_seconds: float = 30.0,
    target_duration_seconds: float | None = None,
    apply_loudnorm: bool = True,
    fade_seconds: float = 0.35,
) -> NormalizedAudioResult:
    """Normalize audio to 44.1 kHz, stereo, 192 kbps MP3 (-14 LUFS + edge fades) and validate."""
    if not input_path.exists() or input_path.stat().st_size == 0:
        raise AudioValidationError(f"Input audio missing or empty: {input_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    filter_chain = _build_filter_chain(
        target_duration_seconds=target_duration_seconds,
        apply_loudnorm=apply_loudnorm,
        fade_seconds=fade_seconds,
    )

    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(input_path),
        "-vn",
    ]
    if filter_chain:
        ffmpeg_cmd.extend(["-af", filter_chain])
    ffmpeg_cmd.extend(
        [
            "-ar",
            str(TARGET_SAMPLE_RATE),
            "-ac",
            str(TARGET_CHANNELS),
            "-b:a",
            f"{TARGET_BITRATE_KBPS}k",
            "-f",
            "mp3",
            str(output_path),
        ]
    )
    proc = _run_command(ffmpeg_cmd)
    if proc.returncode != 0:
        raise AudioValidationError(
            f"FFmpeg normalization failed: {proc.stderr.strip()}"
        )

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise AudioValidationError("Normalized audio file is missing or empty.")

    probe = _probe_audio(output_path)
    streams = probe.get("streams", [])
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    if not audio_streams:
        raise AudioValidationError("Normalized file contains no audio stream.")

    stream = audio_streams[0]
    sample_rate = int(stream.get("sample_rate") or 0)
    channels = int(stream.get("channels") or 0)
    if sample_rate != TARGET_SAMPLE_RATE:
        raise AudioValidationError(
            f"Unexpected sample rate {sample_rate} Hz (expected {TARGET_SAMPLE_RATE} Hz)."
        )
    if channels != TARGET_CHANNELS:
        raise AudioValidationError(
            f"Unexpected channel count {channels} (expected {TARGET_CHANNELS})."
        )

    duration_raw = (probe.get("format") or {}).get("duration")
    if duration_raw is None:
        raise AudioValidationError("Could not determine audio duration.")
    try:
        duration_seconds = float(duration_raw)
    except (TypeError, ValueError) as exc:
        raise AudioValidationError("Could not determine audio duration.") from exc

    if duration_seconds < min_duration_seconds or duration_seconds > max_duration_seconds:
        raise AudioValidationError(
            f"Duration {duration_seconds:.2f}s outside permitted bounds "
            f"[{min_duration_seconds}s, {max_duration_seconds}s]."
        )

    warnings: list[str] = []
    max_volume_db = _detect_max_volume_db(output_path)
    if max_volume_db is not None:
        if max_volume_db <= -65.0:
            raise AudioValidationError(
                f"Normalized audio is effectively silent (max_volume={max_volume_db} dB)."
            )
        if max_volume_db >= -0.1:
            warnings.append(f"Peak level near clipping ({max_volume_db:.1f} dB).")

    return NormalizedAudioResult(
        file_path=str(output_path),
        mime_type="audio/mpeg",
        duration_seconds=round(duration_seconds, 3),
        sample_rate=sample_rate,
        channels=channels,
        bitrate_kbps=TARGET_BITRATE_KBPS,
        generator_source=generator_source,
        is_valid=True,
        warnings=warnings,
    )
