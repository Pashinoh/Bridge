"""P1-A: Audio segment trimming (FFmpeg/WAV) and audio intelligence analysis."""

from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

from engine.contracts import (
    AudioAnalysisResult,
    AudioSegmentMetadata,
    AvailabilityStatus,
    EnergyProfile,
)

# Analyzer version constants - single source of truth
ANALYZER_LIBROSA_V1 = "librosa-v1"
ANALYZER_PCM_V1 = "pcm-energy-v1"
ANALYZER_METADATA_V1 = "metadata-v1"

PITCH_CLASSES: tuple[str, ...] = (
    "C",
    "C#",
    "D",
    "D#",
    "E",
    "F",
    "F#",
    "G",
    "G#",
    "A",
    "A#",
    "B",
)

# Krumhansl-Schmuckler major and minor key profiles
_MAJOR_PROFILE = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_MINOR_PROFILE = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)


def resolve_analyzer_version(audio_path: Path | None = None) -> str:
    """Return the analyzer version label that will be used for the given audio path.

    Mirrors the branch order in analyze_segment to ensure the version matches
    what the analysis will produce. Returns the label for the first available
    analysis method (Librosa > WAV PCM > FFmpeg PCM > metadata-only).
    """
    if audio_path is None:
        # Default to librosa when no path provided (caller will try it)
        return ANALYZER_LIBROSA_V1

    try:
        # Check if librosa is importable
        import importlib.util
        if importlib.util.find_spec("librosa") is not None:
            return ANALYZER_LIBROSA_V1
    except ImportError:
        pass

    # WAV fallback path
    if audio_path.suffix.lower() == ".wav":
        return ANALYZER_PCM_V1

    # FFmpeg fallback path
    if shutil.which("ffmpeg"):
        return ANALYZER_PCM_V1

    return ANALYZER_METADATA_V1


def probe_audio_metadata(audio_path: Path) -> dict[str, Any]:
    """Extract duration_ms, sample_rate, channels, and tags using ffprobe or stdlib wave."""
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    ffprobe_bin = shutil.which("ffprobe")
    if ffprobe_bin:
        proc = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration,format_name:format_tags=title,artist,album",
                "-show_entries",
                "stream=codec_type,sample_rate,channels",
                "-of",
                "json",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            data = json.loads(proc.stdout)
            fmt = data.get("format", {}) or {}
            tags = fmt.get("tags", {}) or {}
            streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
            stream = streams[0] if streams else {}
            duration_s = float(fmt.get("duration") or 0.0)
            return {
                "duration_ms": max(0, int(round(duration_s * 1000))),
                "sample_rate": int(stream["sample_rate"]) if stream.get("sample_rate") else None,
                "channels": int(stream["channels"]) if stream.get("channels") else None,
                "title": tags.get("title") or tags.get("TITLE"),
                "artist": tags.get("artist") or tags.get("ARTIST"),
                "album": tags.get("album") or tags.get("ALBUM"),
            }

    if audio_path.suffix.lower() == ".wav":
        with wave.open(str(audio_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            channels = wf.getnchannels()
            duration_ms = int(round((frames / max(1, rate)) * 1000))
            return {
                "duration_ms": max(0, duration_ms),
                "sample_rate": rate,
                "channels": channels,
                "title": None,
                "artist": None,
                "album": None,
            }

    return {
        "duration_ms": 0,
        "sample_rate": None,
        "channels": None,
        "title": None,
        "artist": None,
        "album": None,
    }


def _trim_wav_stdlib(
    input_path: Path,
    output_path: Path,
    start_seconds: float,
    duration_seconds: float,
) -> Path:
    with wave.open(str(input_path), "rb") as src:
        params = src.getparams()
        rate = max(1, params.framerate)
        total_frames = src.getnframes()
        start_frame = max(0, min(total_frames, int(round(start_seconds * rate))))
        frame_count = max(1, min(total_frames - start_frame, int(round(duration_seconds * rate))))
        src.setpos(start_frame)
        raw = src.readframes(frame_count)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as dst:
        dst.setparams(params)
        dst.writeframes(raw)
    return output_path


def trim_boundary_segment(
    input_path: Path,
    output_path: Path,
    segment_type: str,
    max_seconds: float = 15.0,
) -> Path:
    """Trim up to `max_seconds` from track outro or intro using FFmpeg (or WAV fallback)."""
    normalized_type = segment_type.strip().lower()
    if normalized_type not in {"intro", "outro"}:
        raise ValueError(f"segment_type must be 'intro' or 'outro', got {segment_type!r}")
    if not input_path.is_file():
        raise FileNotFoundError(f"Input audio not found: {input_path}")

    meta = probe_audio_metadata(input_path)
    total_seconds = (meta["duration_ms"] or 0) / 1000.0
    if total_seconds <= 0.0:
        clip_duration = max_seconds
        start_seconds = 0.0
    elif total_seconds <= max_seconds:
        start_seconds = 0.0
        clip_duration = total_seconds
    elif normalized_type == "intro":
        start_seconds = 0.0
        clip_duration = max_seconds
    else:
        start_seconds = max(0.0, total_seconds - max_seconds)
        clip_duration = max_seconds

    output_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{start_seconds:.3f}",
            "-t",
            f"{clip_duration:.3f}",
            "-i",
            str(input_path),
            "-vn",
            str(output_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        if proc.returncode == 0 and output_path.is_file() and output_path.stat().st_size > 0:
            return output_path
        raise RuntimeError(f"FFmpeg segment trim failed: {proc.stderr.strip()}")

    if input_path.suffix.lower() == ".wav" and output_path.suffix.lower() == ".wav":
        return _trim_wav_stdlib(input_path, output_path, start_seconds, clip_duration)

    raise RuntimeError("FFmpeg is required to trim non-WAV audio segments.")


def _pearson_corr(xs: tuple[float, ...], ys: list[float]) -> float:
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return 0.0
    return num / (den_x * den_y)


def _detect_boundary_silence(
    audio_path: Path,
    segment_type: str,
    max_seconds: float = 0.5,
) -> float:
    """Detect the leading (intro) or trailing (outro) silence duration in seconds.

    Uses 10 ms RMS windows and a ~-30 dB threshold, and never reports more than
    `max_seconds` of silence.
    """
    if not audio_path.is_file():
        return 0.0

    try:
        with wave.open(str(audio_path), "rb") as wf:
            if wf.getnchannels() == 0 or wf.getsampwidth() != 2:
                return 0.0
            rate = max(1, wf.getframerate())
            raw = wf.readframes(wf.getnframes())
    except Exception:
        return 0.0

    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    mono = [s / 32768.0 for s in samples]
    return _boundary_silence_from_samples(mono, rate, segment_type, max_seconds)


def _boundary_silence_from_samples(
    mono: list[float],
    rate: int,
    segment_type: str,
    max_seconds: float = 0.5,
) -> float:
    """Return the leading/trailing silence duration for mono samples."""
    if not mono:
        return 0.0

    silence_threshold = 0.023
    window = max(1, int(rate * 0.01))
    max_silence_samples = max(1, int(rate * max_seconds))

    def _is_silent(chunk: list[float]) -> bool:
        if not chunk:
            return True
        rms = math.sqrt(sum(v * v for v in chunk) / len(chunk))
        return rms < silence_threshold

    if segment_type == "intro":
        scanned = 0
        for start in range(0, min(len(mono), max_silence_samples * 2), window):
            if not _is_silent(mono[start:start + window]):
                break
            scanned += window
        return min(scanned / rate, max_seconds)

    # Outro: walk backwards from the end over the trailing window.
    scanned = 0
    end = len(mono)
    while end > 0 and scanned < max_silence_samples:
        start = max(0, end - window)
        if not _is_silent(mono[start:end]):
            break
        scanned += end - start
        end = start
    return min(scanned / rate, max_seconds)


def _boundary_silence_from_numpy(y: Any, sr: int, segment_type: str, max_seconds: float = 0.5) -> float:
    """Vectorized boundary-silence detection for decoded audio (any container)."""
    import numpy as np  # type: ignore[import-not-found]

    if y is None or getattr(y, "size", 0) == 0:
        return 0.0

    silence_threshold = 0.023
    window = max(1, int(sr * 0.01))
    max_silence_samples = max(1, int(sr * max_seconds))

    if segment_type == "intro":
        block = y[: min(y.size, max_silence_samples * 2)]
    else:
        block = y[max(0, y.size - max_silence_samples * 2):]

    usable = (block.size // window) * window
    if usable == 0:
        return 0.0

    rms = np.sqrt(np.mean(block[:usable].reshape(-1, window) ** 2, axis=1))
    silent = rms < silence_threshold
    audible = ~silent
    if not bool(audible.any()):
        return min(max_seconds, (silent.size * window) / sr)
    index = int(np.argmax(audible)) if segment_type == "intro" else int(np.argmax(audible[::-1]))
    return min((index * window) / sr, max_seconds)


def _estimate_key_from_chroma(chroma_means: list[float]) -> tuple[str | None, str | None, float | None]:
    if len(chroma_means) != 12 or sum(chroma_means) <= 0:
        return None, None, None

    best_score = -2.0
    second_score = -2.0
    best_key = "C"
    best_scale = "major"

    for root in range(12):
        rotated = [chroma_means[(root + i) % 12] for i in range(12)]
        maj = _pearson_corr(_MAJOR_PROFILE, rotated)
        min_ = _pearson_corr(_MINOR_PROFILE, rotated)
        for score, scale_name in ((maj, "major"), (min_, "minor")):
            if score > best_score:
                second_score = best_score
                best_score = score
                best_key = PITCH_CLASSES[root]
                best_scale = scale_name
            elif score > second_score:
                second_score = score

    if best_score < 0.25:
        return None, None, None
    margin = max(0.0, best_score - max(0.0, second_score))
    confidence = max(0.2, min(0.99, round(0.5 * best_score + 0.5 * min(1.0, margin * 3.0), 3)))
    return best_key, best_scale, confidence


def _compute_energy_profile_from_wav(
    wav_path: Path,
    skip_leading_ms: int = 0,
    skip_trailing_ms: int = 0,
) -> tuple[EnergyProfile, int]:
    """Compute a 0..1 RMS energy curve from a 16-bit PCM WAV file using stdlib wave.

    `skip_leading_ms`/`skip_trailing_ms` exclude detected boundary silence so it is
    never reported as musical energy.
    """
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        rate = max(1, wf.getframerate())
        total_frames = wf.getnframes()
        duration_ms = int(round((total_frames / rate) * 1000))
        if sampwidth != 2 or total_frames == 0:
            return EnergyProfile(mean_energy=0.5, intro_energy=0.5, outro_energy=0.5, curve=[0.5]), duration_ms
        raw = wf.readframes(total_frames)

    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    mono: list[float]
    if channels > 1:
        mono = [
            sum(samples[i + c] for c in range(channels)) / (channels * 32768.0)
            for i in range(0, len(samples) - channels + 1, channels)
        ]
    else:
        mono = [s / 32768.0 for s in samples]

    if not mono:
        return EnergyProfile(mean_energy=0.0, intro_energy=0.0, outro_energy=0.0, curve=[0.0]), duration_ms

    if skip_leading_ms > 0:
        mono = mono[int(skip_leading_ms * rate / 1000):]
    if skip_trailing_ms > 0:
        mono = mono[: max(0, len(mono) - int(skip_trailing_ms * rate / 1000))]
    if not mono:
        return EnergyProfile(mean_energy=0.0, intro_energy=0.0, outro_energy=0.0, curve=[0.0]), duration_ms

    bins = min(16, max(4, len(mono) // max(1, rate)))
    chunk_size = max(1, len(mono) // bins)
    curve: list[float] = []
    for idx in range(bins):
        start = idx * chunk_size
        end = len(mono) if idx == bins - 1 else min(len(mono), (idx + 1) * chunk_size)
        slice_vals = mono[start:end]
        if not slice_vals:
            continue
        rms = math.sqrt(sum(v * v for v in slice_vals) / len(slice_vals))
        # Normalize speech/music RMS (~0.01..0.35) cleanly into [0, 1]
        normalized = max(0.0, min(1.0, round(rms / 0.30, 3)))
        curve.append(normalized)

    if not curve:
        curve = [0.5]
    mean_e = round(sum(curve) / len(curve), 3)
    intro_count = max(1, len(curve) // 4)
    intro_e = round(sum(curve[:intro_count]) / intro_count, 3)
    outro_e = round(sum(curve[-intro_count:]) / intro_count, 3)
    return EnergyProfile(mean_energy=mean_e, intro_energy=intro_e, outro_energy=outro_e, curve=curve), duration_ms


def _build_segment_metadata(
    segment_type: str,
    start_ms: int,
    end_ms: int,
    silence_trimmed: bool = False,
) -> AudioSegmentMetadata:
    """Build AudioSegmentMetadata with silence_trimmed flag."""
    return AudioSegmentMetadata(
        segment_type=segment_type,
        start_ms=start_ms,
        end_ms=end_ms,
        duration_ms=max(0, end_ms - start_ms),
        silence_trimmed=silence_trimmed,
    )


def _analyze_with_librosa(
    audio_path: Path,
    track_id: str,
    asset_version: str,
) -> AudioAnalysisResult:
    import librosa  # type: ignore[import-not-found]  # Lazy import: installed on VPS 2 worker
    import numpy as np  # type: ignore[import-not-found]

    y, sr = librosa.load(str(audio_path), sr=22050, mono=True)
    duration_ms = int(round(librosa.get_duration(y=y, sr=sr) * 1000))
    if y.size == 0 or duration_ms < 500:
        return AudioAnalysisResult(
            track_id=track_id,
            asset_version=asset_version,
            analyzer_version=ANALYZER_LIBROSA_V1,
            availability=AvailabilityStatus.UNAVAILABLE,
        )

    tempo_arr, beats = librosa.beat.beat_track(y=y, sr=sr)
    bpm_val = float(np.atleast_1d(tempo_arr)[0])
    bpm = round(bpm_val, 2) if 40.0 <= bpm_val <= 220.0 else None
    bpm_confidence = round(min(0.98, max(0.25, len(beats) / max(4.0, (duration_ms / 1000.0) * 1.5))), 3) if bpm else None

    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
    chroma_means = [float(v) for v in np.mean(chroma, axis=1)]
    key, scale, key_conf = _estimate_key_from_chroma(chroma_means)

    lead_silence_s = _boundary_silence_from_numpy(y, sr, "intro")
    trail_silence_s = _boundary_silence_from_numpy(y, sr, "outro")
    lead_silence_ms = int(round(lead_silence_s * 1000))
    trail_silence_ms = int(round(trail_silence_s * 1000))

    audible_start = min(len(y), int(lead_silence_s * sr))
    audible_end = max(audible_start, len(y) - int(trail_silence_s * sr))
    audible = y[audible_start:audible_end]

    rms = librosa.feature.rms(y=audible)[0] if audible.size else np.array([0.0])
    bins = 16
    chunks = np.array_split(rms, bins)
    curve = [max(0.0, min(1.0, round(float(np.mean(c)) / 0.25, 3))) for c in chunks if c.size > 0]
    if not curve:
        curve = [0.0]
    intro_n = max(1, len(curve) // 4)
    energy_profile = EnergyProfile(
        mean_energy=round(sum(curve) / len(curve), 3),
        intro_energy=round(sum(curve[:intro_n]) / intro_n, 3),
        outro_energy=round(sum(curve[-intro_n:]) / intro_n, 3),
        curve=curve,
    )

    intro_end = min(duration_ms, 15_000)
    intro_start = min(lead_silence_ms, intro_end)
    outro_start = max(0, duration_ms - 15_000)
    outro_end = max(outro_start, duration_ms - trail_silence_ms)

    intro_segment = AudioSegmentMetadata(
        segment_type="intro",
        start_ms=intro_start,
        end_ms=intro_end,
        duration_ms=intro_end - intro_start,
        silence_trimmed=intro_start > 0,
    )

    outro_segment = AudioSegmentMetadata(
        segment_type="outro",
        start_ms=outro_start,
        end_ms=outro_end,
        duration_ms=outro_end - outro_start,
        silence_trimmed=outro_end < duration_ms,
    )

    return AudioAnalysisResult(
        track_id=track_id,
        asset_version=asset_version,
        analyzer_version=ANALYZER_LIBROSA_V1,
        availability=AvailabilityStatus.AVAILABLE,
        bpm=bpm,
        bpm_confidence=bpm_confidence,
        key=key,
        scale=scale,
        key_confidence=key_conf,
        energy_profile=energy_profile,
        intro_segment=intro_segment,
        outro_segment=outro_segment,
    )


def analyze_segment(
    audio_path: Path,
    track_id: str,
    asset_version: str,
) -> AudioAnalysisResult:
    """Extract BPM, key/scale, energy profile, and segment metadata.

    Uses Librosa when available (worker environment), or honestly falls back to
    PCM RMS energy extraction (`availability=partial`) without fabricating BPM/key.
    """
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio path not found: {audio_path}")

    try:
        return _analyze_with_librosa(audio_path, track_id, asset_version)
    except ImportError:
        pass
    except Exception:
        pass

    # Fallback when Librosa is not installed in the current runtime (e.g. VPS 1 backend).
    if audio_path.suffix.lower() == ".wav":
        try:
            lead_silence_ms = int(round(_detect_boundary_silence(audio_path, "intro") * 1000))
            trail_silence_ms = int(round(_detect_boundary_silence(audio_path, "outro") * 1000))
            energy_profile, duration_ms = _compute_energy_profile_from_wav(
                audio_path,
                skip_leading_ms=lead_silence_ms,
                skip_trailing_ms=trail_silence_ms,
            )
            intro_end = min(duration_ms, 15_000)
            intro_start = min(lead_silence_ms, intro_end)
            outro_start = max(0, duration_ms - 15_000)
            outro_end = max(outro_start, duration_ms - trail_silence_ms)

            return AudioAnalysisResult(
                track_id=track_id,
                asset_version=asset_version,
                analyzer_version=ANALYZER_PCM_V1,
                availability=AvailabilityStatus.PARTIAL,
                bpm=None,
                bpm_confidence=None,
                key=None,
                scale=None,
                key_confidence=None,
                energy_profile=energy_profile,
                intro_segment=_build_segment_metadata(
                    "intro", intro_start, intro_end, silence_trimmed=(intro_start > 0)
                ),
                outro_segment=_build_segment_metadata(
                    "outro", outro_start, outro_end, silence_trimmed=(outro_end < duration_ms)
                ),
            )
        except Exception:
            pass

    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        try:
            with tempfile.TemporaryDirectory(prefix="bridge_pcm_") as tmp_dir:
                tmp_wav = Path(tmp_dir) / "decoded.wav"
                proc = subprocess.run(
                    [ffmpeg_bin, "-y", "-i", str(audio_path), "-ac", "1", "-ar", "22050", str(tmp_wav)],
                    capture_output=True,
                    text=True,
                    timeout=20,
                    check=False,
                )
                if proc.returncode == 0 and tmp_wav.is_file():
                    lead_silence_ms = int(round(_detect_boundary_silence(tmp_wav, "intro") * 1000))
                    trail_silence_ms = int(round(_detect_boundary_silence(tmp_wav, "outro") * 1000))
                    energy_profile, duration_ms = _compute_energy_profile_from_wav(
                        tmp_wav,
                        skip_leading_ms=lead_silence_ms,
                        skip_trailing_ms=trail_silence_ms,
                    )
                    intro_end = min(duration_ms, 15_000)
                    intro_start = min(lead_silence_ms, intro_end)
                    outro_start = max(0, duration_ms - 15_000)
                    outro_end = max(outro_start, duration_ms - trail_silence_ms)

                    return AudioAnalysisResult(
                        track_id=track_id,
                        asset_version=asset_version,
                        analyzer_version=ANALYZER_PCM_V1,
                        availability=AvailabilityStatus.PARTIAL,
                        energy_profile=energy_profile,
                        intro_segment=_build_segment_metadata(
                            "intro", intro_start, intro_end, silence_trimmed=(intro_start > 0)
                        ),
                        outro_segment=_build_segment_metadata(
                            "outro", outro_start, outro_end, silence_trimmed=(outro_end < duration_ms)
                        ),
                    )
        except Exception:
            pass

    return AudioAnalysisResult(
        track_id=track_id,
        asset_version=asset_version,
        analyzer_version=ANALYZER_METADATA_V1,
        availability=AvailabilityStatus.UNAVAILABLE,
    )
