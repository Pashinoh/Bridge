"""Unit tests for P1-B (normalizer, AI provider, worker auth, internal upload)."""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings, get_settings
from backend.main import app as backend_app
from engine.ai_provider import (
    HuggingFaceMusicProvider,
    ProviderError,
    _build_prompt,
    create_music_provider,
)
from engine.contracts import BridgeStyle, EnergyDirection, GeneratorSource, TransitionPlanPayload
from engine.deepseek_composer import (
    compose_with_deepseek,
    render_composition_soft_epiano_wav,
)
from engine.midi_fallback import build_midi_bytes_from_deepseek
from engine.normalizer import AudioValidationError, normalize_and_validate_audio
from worker.config import WorkerSettings, get_worker_settings
from worker.main import app as worker_app


def _sample_plan() -> TransitionPlanPayload:
    return TransitionPlanPayload(
        source_track_id="track-a",
        target_track_id="track-b",
        source_asset_version="v1",
        target_asset_version="v1",
        bridge_bpm=118.0,
        bridge_key="A",
        bridge_scale="minor",
        energy_direction=EnergyDirection.LOW_TO_HIGH,
        duration_seconds=12,
        style=BridgeStyle.AMBIENT,
        instruments=["piano", "pad"],
    )


def test_normalizer_rejects_missing_input(tmp_path: Path) -> None:
    with pytest.raises(AudioValidationError, match="missing or empty"):
        normalize_and_validate_audio(
            input_path=tmp_path / "does_not_exist.wav",
            output_path=tmp_path / "out.mp3",
            generator_source=GeneratorSource.HOSTED_AI,
        )


def test_normalizer_success_with_mocked_ffmpeg(tmp_path: Path) -> None:
    raw_input = tmp_path / "raw.wav"
    raw_input.write_bytes(b"RIFFfakewavbytes")
    out_mp3 = tmp_path / "out.mp3"
    seen_cmds: list[list[str]] = []

    def fake_run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        seen_cmds.append(cmd)
        if cmd[0] == "ffmpeg" and "volumedetect" not in cmd:
            out_mp3.write_bytes(b"ID3fakemp3")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd[0] == "ffprobe":
            probe_json = json.dumps(
                {
                    "format": {"duration": "12.0"},
                    "streams": [{"codec_type": "audio", "sample_rate": "44100", "channels": 2}],
                }
            )
            return subprocess.CompletedProcess(cmd, 0, stdout=probe_json, stderr="")
        if cmd[0] == "ffmpeg" and "volumedetect" in cmd:
            return subprocess.CompletedProcess(
                cmd, 0, stdout="", stderr="[Parsed_volumedetect] max_volume: -3.2 dB"
            )
        raise AssertionError(f"Unexpected command: {cmd}")

    with patch("engine.normalizer._run_command", side_effect=fake_run):
        res = normalize_and_validate_audio(
            raw_input,
            out_mp3,
            GeneratorSource.HOSTED_AI,
            target_duration_seconds=12.0,
        )

    assert res.is_valid is True
    assert res.sample_rate == 44100
    assert res.channels == 2
    assert res.bitrate_kbps == 192
    assert res.duration_seconds == 12.0
    assert res.generator_source == GeneratorSource.HOSTED_AI
    encode_cmd = seen_cmds[0]
    af_idx = encode_cmd.index("-af")
    af_value = encode_cmd[af_idx + 1]
    assert "loudnorm=I=-14:TP=-1.5:LRA=11" in af_value
    assert "afade=t=in" in af_value
    assert "afade=t=out" in af_value


def test_normalizer_rejects_out_of_bounds_duration(tmp_path: Path) -> None:
    raw_input = tmp_path / "raw.wav"
    raw_input.write_bytes(b"RIFFfakewavbytes")
    out_mp3 = tmp_path / "out.mp3"

    def fake_run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "ffmpeg":
            out_mp3.write_bytes(b"ID3fakemp3")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        probe_json = json.dumps(
            {
                "format": {"duration": "1.2"},
                "streams": [{"codec_type": "audio", "sample_rate": "44100", "channels": 2}],
            }
        )
        return subprocess.CompletedProcess(cmd, 0, stdout=probe_json, stderr="")

    with patch("engine.normalizer._run_command", side_effect=fake_run):
        with pytest.raises(AudioValidationError, match="outside permitted bounds"):
            normalize_and_validate_audio(raw_input, out_mp3, GeneratorSource.HOSTED_AI)


def test_ai_provider_requires_key() -> None:
    with pytest.raises(ProviderError, match="AI_PROVIDER_API_KEY"):
        create_music_provider("huggingface", "", "facebook/musicgen-small")


def test_build_prompt_conditions_on_pair_transition() -> None:
    plan = _sample_plan().model_copy(
        update={
            "source_bpm": 110.0,
            "target_bpm": 124.0,
            "source_key": "G",
            "target_key": "Am",
        }
    )
    prompt = _build_prompt(plan)
    assert "110 BPM" in prompt
    assert "124 BPM" in prompt
    assert "G to Am" in prompt
    assert "no vocals" in prompt


def test_huggingface_provider_lifecycle(tmp_path: Path) -> None:
    async def run_test() -> Path:
        provider = HuggingFaceMusicProvider(api_key="hf_test_secret", max_retries=0)
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"FAKE_AUDIO_BYTES"

        mock_client = MagicMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None

        async def fake_post(*args, **kwargs):
            return mock_resp

        mock_client.post = fake_post

        with patch("engine.ai_provider.httpx.AsyncClient", return_value=mock_client):
            job_id = await provider.generate(_sample_plan())
            out = await provider.get_result(job_id, tmp_path / "ai.bin")
        return out

    out_path = asyncio.run(run_test())
    assert out_path.read_bytes() == b"FAKE_AUDIO_BYTES"


def test_worker_health_and_secret_guard() -> None:
    worker_app.dependency_overrides[get_worker_settings] = lambda: WorkerSettings(
        worker_secret="top-secret"
    )
    try:
        client = TestClient(worker_app)
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["service"] == "bridge-worker"

        unauth = client.post(
            "/jobs/execute",
            json={
                "job_id": str(uuid4()),
                "plan": _sample_plan().model_dump(),
                "upload_url": "http://localhost:8000/api/v1/internal/bridges/upload",
            },
        )
        assert unauth.status_code == 401

        async_accepted = client.post(
            "/jobs/run",
            headers={"X-Worker-Secret": "top-secret"},
            json={
                "job_id": str(uuid4()),
                "plan": _sample_plan().model_dump(),
                "upload_url": "http://localhost:8000/api/v1/internal/bridges/upload",
            },
        )
        assert async_accepted.status_code == 202
        assert async_accepted.json()["status"] == "accepted"
    finally:
        worker_app.dependency_overrides.clear()


def test_internal_bridge_upload_auth_and_save(tmp_path: Path) -> None:
    backend_app.dependency_overrides[get_settings] = lambda: Settings(
        worker_secret="internal-secret",
        storage_root=tmp_path,
    )
    try:
        client = TestClient(backend_app)
        job_id = str(uuid4())

        bad = client.post(
            "/api/v1/internal/bridges/upload",
            headers={"X-Worker-Secret": "wrong"},
            data={
                "job_id": job_id,
                "generator_source": "hosted_ai",
                "duration_seconds": "12.0",
                "mime_type": "audio/mpeg",
            },
            files={"file": ("bridge.mp3", b"MP3BYTES", "audio/mpeg")},
        )
        assert bad.status_code == 401

        good = client.post(
            "/api/v1/internal/bridges/upload",
            headers={"X-Worker-Secret": "internal-secret"},
            data={
                "job_id": job_id,
                "generator_source": "hosted_ai",
                "duration_seconds": "12.0",
                "mime_type": "audio/mpeg",
            },
            files={"file": ("bridge.mp3", b"MP3BYTES", "audio/mpeg")},
        )
        assert good.status_code == 200
        body = good.json()
        assert body["job_id"] == job_id
        assert body["generator_source"] == "hosted_ai"
        assert Path(body["storage_path"]).read_bytes() == b"MP3BYTES"
    finally:
        backend_app.dependency_overrides.clear()


def test_deepseek_composer_parses_and_renders_midi_and_wav(tmp_path: Path) -> None:
    fake_json = json.dumps(
        {
            "description": "Smooth Am7 to Fmaj7 transition",
            "chords_program": 0,
            "pad_program": 89,
            "notes": [
                {"channel": 0, "pitch": 60, "start_beat": 0.0, "duration_beats": 2.0, "velocity": 66},
                {"channel": 0, "pitch": 64, "start_beat": 1.0, "duration_beats": 2.0, "velocity": 64},
                {"channel": 1, "pitch": 45, "start_beat": 0.0, "duration_beats": 4.0, "velocity": 55},
            ],
        }
    )
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"choices": [{"message": {"content": fake_json}}]}

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = None
    mock_client.post.return_value = mock_resp

    with patch("engine.deepseek_composer.httpx.Client", return_value=mock_client):
        comp = compose_with_deepseek(_sample_plan(), api_key="sk-test-deepseek")

    # The parsed phrase is tiled so the bridge has no silent tail (see _ensure_full_coverage).
    assert len(comp.notes) > 3
    assert max(n.start_beat + n.duration_beats for n in comp.notes) >= comp.total_beats - 0.5
    midi_bytes = build_midi_bytes_from_deepseek(comp)
    assert midi_bytes.startswith(b"MThd")

    wav_out = render_composition_soft_epiano_wav(comp, tmp_path / "epiano.wav", duration_seconds=4.0)
    assert wav_out.exists() and wav_out.stat().st_size > 10_000
