"""Real-FFmpeg integration tests for P1-B normalizer, validator, and worker runner."""

from __future__ import annotations

import asyncio
import math
import shutil
import struct
import wave
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest

from backend.core.config import Settings, get_settings
from backend.main import app as backend_app
from engine.contracts import BridgeStyle, EnergyDirection, GeneratorSource, TransitionPlanPayload
from engine.normalizer import (
    AudioValidationError,
    _detect_max_volume_db,
    normalize_and_validate_audio,
)
from worker.config import WorkerSettings
from worker.runner import WorkerJobRunner

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed on host",
)


def _write_test_wav(
    path: Path,
    duration_seconds: float,
    sample_rate: int = 22050,
    amplitude: float = 0.08,
) -> Path:
    """Synthesize a real mono chord WAV file for testing resampling + loudnorm."""
    total_frames = int(duration_seconds * sample_rate)
    freqs = (220.0, 277.18, 329.63)  # A major triad
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(total_frames):
            t = i / sample_rate
            sample = sum(math.sin(2.0 * math.pi * f * t) for f in freqs) / len(freqs)
            pcm = int(max(-1.0, min(1.0, sample * amplitude)) * 32767)
            frames.extend(struct.pack("<h", pcm))
        wf.writeframes(bytes(frames))
    return path


def test_real_ffmpeg_resamples_loudnorms_and_trims(tmp_path: Path) -> None:
    raw_wav = _write_test_wav(tmp_path / "quiet_22k_mono.wav", duration_seconds=14.0, amplitude=0.06)
    before_peak = _detect_max_volume_db(raw_wav)

    out_mp3 = tmp_path / "normalized.mp3"
    result = normalize_and_validate_audio(
        input_path=raw_wav,
        output_path=out_mp3,
        generator_source=GeneratorSource.HOSTED_AI,
        target_duration_seconds=12.0,
    )

    after_peak = _detect_max_volume_db(out_mp3)
    print(
        f"\n[REAL FFMPEG] before_peak={before_peak} dB -> after_peak={after_peak} dB, "
        f"duration={result.duration_seconds}s, size={out_mp3.stat().st_size} bytes"
    )

    assert result.is_valid is True
    assert result.sample_rate == 44100
    assert result.channels == 2
    assert result.bitrate_kbps == 192
    assert 11.8 <= result.duration_seconds <= 12.2
    assert out_mp3.stat().st_size > 10_000
    assert before_peak is not None and after_peak is not None
    # Quiet input (~ -24 dB) should be boosted cleanly by loudnorm without clipping
    assert after_peak > before_peak
    assert after_peak < 0.0


def test_real_ffmpeg_rejects_silent_audio(tmp_path: Path) -> None:
    silent_wav = _write_test_wav(tmp_path / "silent.wav", duration_seconds=8.0, amplitude=0.0)
    with pytest.raises(AudioValidationError, match="effectively silent"):
        normalize_and_validate_audio(
            input_path=silent_wav,
            output_path=tmp_path / "silent.mp3",
            generator_source=GeneratorSource.HOSTED_AI,
            target_duration_seconds=8.0,
        )


def test_real_ffmpeg_rejects_too_short_audio(tmp_path: Path) -> None:
    short_wav = _write_test_wav(tmp_path / "short.wav", duration_seconds=1.5, amplitude=0.2)
    with pytest.raises(AudioValidationError, match="outside permitted bounds"):
        normalize_and_validate_audio(
            input_path=short_wav,
            output_path=tmp_path / "short.mp3",
            generator_source=GeneratorSource.HOSTED_AI,
        )


def test_real_worker_runner_with_real_ffmpeg_and_internal_upload(tmp_path: Path) -> None:
    raw_wav = _write_test_wav(tmp_path / "provider_raw.wav", duration_seconds=13.0, amplitude=0.15)
    raw_bytes = raw_wav.read_bytes()

    class _FakeProvider:
        async def generate(self, plan: TransitionPlanPayload) -> str:
            return "fake-job-1"

        async def get_status(self, provider_job_id: str) -> str:
            return "completed"

        async def cancel(self, provider_job_id: str) -> bool:
            return True

        async def get_result(self, provider_job_id: str, output_path: Path) -> Path:
            output_path.write_bytes(raw_bytes)
            return output_path

    storage_dir = tmp_path / "storage"
    backend_app.dependency_overrides[get_settings] = lambda: Settings(
        worker_secret="test-secret",
        storage_root=storage_dir,
    )

    job_id = uuid4()
    plan = TransitionPlanPayload(
        source_track_id="song-a",
        target_track_id="song-b",
        source_asset_version="v1",
        target_asset_version="v1",
        source_bpm=112.0,
        target_bpm=122.0,
        bridge_bpm=117.0,
        source_key="A",
        target_key="C",
        bridge_key="A",
        bridge_scale="minor",
        energy_direction=EnergyDirection.LOW_TO_HIGH,
        duration_seconds=12,
        style=BridgeStyle.AMBIENT,
        instruments=["piano", "pad"],
    )

    try:
        runner = WorkerJobRunner(WorkerSettings(worker_secret="test-secret"))
        real_async_client = httpx.AsyncClient

        def asgi_client_factory(*args, **kwargs):
            return real_async_client(
                transport=httpx.ASGITransport(app=backend_app),
                base_url="http://testserver",
                timeout=kwargs.get("timeout", 30.0),
            )

        with (
            patch.object(runner, "_get_provider", return_value=_FakeProvider()),
            patch("worker.runner.httpx.AsyncClient", side_effect=asgi_client_factory),
        ):
            output = asyncio.run(
                runner.execute_job(
                    job_id=job_id,
                    plan=plan,
                    upload_url="/api/v1/internal/bridges/upload",
                )
            )

        print(
            f"\n[E2E WORKER] duration={output['normalized']['duration_seconds']}s, "
            f"sr={output['normalized']['sample_rate']}Hz, ch={output['normalized']['channels']}, "
            f"norm_ms={output['metrics']['normalization_ms']}, "
            f"saved_bytes={output['upload']['file_size']}"
        )
        assert output["status"] == "completed"
        assert output["normalized"]["sample_rate"] == 44100
        assert output["normalized"]["channels"] == 2
        assert output["metrics"]["normalization_ms"] >= 0
        saved_file = Path(output["upload"]["storage_path"])
        assert saved_file.exists() and saved_file.stat().st_size > 10_000
    finally:
        backend_app.dependency_overrides.clear()
