"""Unit and integration tests for Yordan's P1-C modules: MIDI fallback, orchestrator, and bridge router."""

from __future__ import annotations

import asyncio
import struct
import sys
import uuid
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.config import Settings, get_settings
from backend.db import get_db
from backend.main import app
from backend.models.bridge import BridgeAsset, BridgeJob, ensure_bridge_tables
from backend.schemas.bridge import BridgeJobCreateRequest, BridgeJobStatus
from backend.services.orchestrator import (
    claim_next_bridge_job,
    complete_job_with_local_asset,
    create_or_reuse_bridge_job,
    dispatch_bridge_job,
    probe_worker_health,
)
from engine.contracts import (
    BridgeStyle,
    EnergyDirection,
    GeneratorSource,
    NormalizedAudioResult,
    TransitionPlanPayload,
)
from engine.midi_fallback import build_midi_bytes, render_midi_fallback, resolve_soundfont_path


def _sample_plan(
    *,
    bpm: float = 120.0,
    duration: int = 12,
    energy: EnergyDirection = EnergyDirection.LOW_TO_HIGH,
    style: BridgeStyle = BridgeStyle.AMBIENT,
) -> TransitionPlanPayload:
    return TransitionPlanPayload(
        source_track_id=str(uuid.uuid4()),
        target_track_id=str(uuid.uuid4()),
        source_asset_version="v1",
        target_asset_version="v1",
        source_bpm=118.0,
        target_bpm=122.0,
        bridge_bpm=bpm,
        source_key="C",
        target_key="G",
        bridge_key="G",
        bridge_scale="major",
        energy_direction=energy,
        duration_seconds=duration,
        style=style,
        instruments=["piano", "pad"],
        prompt="Test bridge",
    )


def test_build_midi_bytes_generates_valid_smf_format_1() -> None:
    plan = _sample_plan(bpm=128.0, duration=12, energy=EnergyDirection.LOW_TO_HIGH)
    midi = build_midi_bytes(plan)

    assert midi[:4] == b"MThd"
    header_len, fmt, n_tracks, ppqn = struct.unpack(">IHHH", midi[4:14])
    assert header_len == 6
    assert fmt == 1
    assert n_tracks == 4
    assert ppqn == 480

    # Verify tempo meta event matches 128 BPM (60_000_000 / 128 = 468750 us)
    expected_tempo = b"\xFF\x51\x03" + struct.pack(">I", round(60_000_000 / 128.0))[1:]
    assert expected_tempo in midi
    assert midi.count(b"MTrk") == 4


def test_resolve_soundfont_path_raises_when_missing(tmp_path: Path) -> None:
    missing = tmp_path / "missing.sf2"
    with pytest.raises(FileNotFoundError):
        resolve_soundfont_path(missing)


def test_render_midi_fallback_invokes_fluidsynth_and_normalizer(tmp_path: Path) -> None:
    sf2 = tmp_path / "test.sf2"
    sf2.write_bytes(b"SF2-DUMMY")
    out_mp3 = tmp_path / "bridges" / "out.mp3"
    plan = _sample_plan()

    def fake_which(name: str) -> str | None:
        return f"/usr/bin/{name}" if name in {"fluidsynth", "ffmpeg", "ffprobe"} else None

    def fake_run(cmd: list[str], **kwargs: object):
        class Proc:
            returncode = 0
            stdout = ""
            stderr = ""

        # FluidSynth outputs rendered.wav as argument after -F
        if "fluidsynth" in cmd[0]:
            wav_idx = cmd.index("-F") + 1
            Path(cmd[wav_idx]).write_bytes(b"RIFF" + b"\x00" * 1024)
        return Proc()

    expected_result = NormalizedAudioResult(
        file_path=str(out_mp3),
        mime_type="audio/mpeg",
        duration_seconds=12.0,
        sample_rate=44100,
        channels=2,
        bitrate_kbps=192,
        generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK,
    )

    with (
        patch("engine.midi_fallback.shutil.which", side_effect=fake_which),
        patch("engine.midi_fallback.subprocess.run", side_effect=fake_run) as run_mock,
        patch("engine.midi_fallback.normalize_and_validate_audio", return_value=expected_result) as norm_mock,
    ):
        result = render_midi_fallback(plan, out_mp3, soundfont_path=sf2)

    assert result.generator_source == GeneratorSource.FLUIDSYNTH_FALLBACK
    assert result.sample_rate == 44100
    assert run_mock.called
    assert norm_mock.called


def test_render_midi_fallback_uses_ffmpeg_when_normalizer_not_implemented(tmp_path: Path) -> None:
    sf2 = tmp_path / "test.sf2"
    sf2.write_bytes(b"SF2-DUMMY")
    out_mp3 = tmp_path / "bridges" / "fallback.mp3"
    plan = _sample_plan(duration=10)

    def fake_which(name: str) -> str | None:
        return f"/usr/bin/{name}" if name in {"fluidsynth", "ffmpeg", "ffprobe"} else None

    def fake_run(cmd: list[str], **kwargs: object):
        class Proc:
            returncode = 0
            stdout = ""
            stderr = ""

        proc = Proc()
        exe = Path(cmd[0]).name
        if exe == "fluidsynth":
            wav_idx = cmd.index("-F") + 1
            Path(cmd[wav_idx]).write_bytes(b"RIFF" + b"\x00" * 1024)
        elif exe == "ffmpeg":
            out_file = Path(cmd[-1])
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_bytes(b"ID3" + b"\x00" * 512)
        elif exe == "ffprobe":
            proc.stdout = (
                '{"streams":[{"codec_type":"audio","sample_rate":"44100","channels":2}],'
                '"format":{"duration":"10.0"}}'
            )
        return proc

    with (
        patch("engine.midi_fallback.shutil.which", side_effect=fake_which),
        patch("engine.midi_fallback.subprocess.run", side_effect=fake_run),
        patch("engine.midi_fallback.normalize_and_validate_audio", side_effect=NotImplementedError),
    ):
        result = render_midi_fallback(plan, out_mp3, soundfont_path=sf2)

    assert result.generator_source == GeneratorSource.FLUIDSYNTH_FALLBACK
    assert result.sample_rate == 44100
    assert result.channels == 2
    assert result.duration_seconds == 10.0
    assert out_mp3.is_file()


def _make_test_db():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    ensure_bridge_tables(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return engine, SessionFactory


def test_orchestrator_cache_reuse_and_latest_target_wins(tmp_path: Path) -> None:
    _, SessionFactory = _make_test_db()
    cfg = Settings(
        storage_root=tmp_path,
        worker_base_url="http://127.0.0.1:19999",
        ai_provider_api_key="",
        soundfont_path=tmp_path / "dummy.sf2",
    )
    track_a = uuid.uuid4()
    track_b = uuid.uuid4()
    track_c = uuid.uuid4()

    with SessionFactory() as db:
        job1, dispatch1 = create_or_reuse_bridge_job(
            db,
            BridgeJobCreateRequest(source_track_id=track_a, target_track_id=track_b),
            cfg,
        )
        assert dispatch1 is True
        assert job1.status == BridgeJobStatus.QUEUED.value

        # Identical in-flight request is deduplicated rather than duplicating work
        job1_dup, dispatch1_dup = create_or_reuse_bridge_job(
            db,
            BridgeJobCreateRequest(source_track_id=track_a, target_track_id=track_b),
            cfg,
        )
        assert dispatch1_dup is False
        assert job1_dup.id == job1.id

        # Changing target from B -> C cancels job1 (Latest Target Wins)
        job2, dispatch2 = create_or_reuse_bridge_job(
            db,
            BridgeJobCreateRequest(source_track_id=track_a, target_track_id=track_c),
            cfg,
        )
        assert dispatch2 is True
        db.expire_all()
        reloaded_job1 = db.get(BridgeJob, job1.id)
        assert reloaded_job1 is not None
        assert reloaded_job1.status == BridgeJobStatus.CANCELLED.value

        # Attempting to attach a stale result to cancelled job1 deletes the stale file and refuses completion
        stale_rel = "bridges/stale.mp3"
        stale_abs = tmp_path / stale_rel
        stale_abs.parent.mkdir(parents=True, exist_ok=True)
        stale_abs.write_bytes(b"STALE-AUDIO")
        complete_job_with_local_asset(
            db,
            job_id=job1.id,
            asset_id=uuid.uuid4(),
            relative_path=stale_rel,
            duration_seconds=12.0,
            mime_type="audio/mpeg",
            generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK,
            storage_root=tmp_path,
        )
        assert not stale_abs.exists()
        assert db.get(BridgeJob, job1.id).result_asset_id is None  # type: ignore[union-attr]

        # Claim and complete job2 with a valid audio asset
        claimed = claim_next_bridge_job(db, worker_id="test-worker", job_id=job2.id)
        assert claimed is not None
        assert claimed.status == BridgeJobStatus.PROCESSING.value

        asset_id = uuid.uuid4()
        rel_path = f"bridges/{asset_id}.mp3"
        abs_path = tmp_path / rel_path
        abs_path.write_bytes(b"ID3" + b"\x00" * 512)
        completed = complete_job_with_local_asset(
            db,
            job_id=job2.id,
            asset_id=asset_id,
            relative_path=rel_path,
            duration_seconds=12.0,
            mime_type="audio/mpeg",
            generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK,
            storage_root=tmp_path,
        )
        assert completed is not None
        assert completed.status == BridgeJobStatus.COMPLETED.value

        # Subsequent request for exact same (A -> C) reuses cache without dispatching
        job2_cached, dispatch_cached = create_or_reuse_bridge_job(
            db,
            BridgeJobCreateRequest(source_track_id=track_a, target_track_id=track_c),
            cfg,
        )
        assert dispatch_cached is False
        assert job2_cached.cached is True
        assert job2_cached.result_asset is not None
        assert job2_cached.result_asset.id == asset_id


def test_probe_worker_health_fast_fails_on_timeout_and_error() -> None:
    async def run_checks():
        def timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timeout", request=request)

        transport_timeout = httpx.MockTransport(timeout_handler)
        orig_async_client = httpx.AsyncClient

        class MockClientTimeout(orig_async_client):
            def __init__(self, *args, **kwargs):
                kwargs["transport"] = transport_timeout
                super().__init__(*args, **kwargs)

        with patch("backend.services.orchestrator.httpx.AsyncClient", MockClientTimeout):
            assert await probe_worker_health("http://vps2.local", 0.5) is False

        ok_transport = httpx.MockTransport(
            lambda req: httpx.Response(200, json={"status": "ok"})
        )

        class MockClientOk(orig_async_client):
            def __init__(self, *args, **kwargs):
                kwargs["transport"] = ok_transport
                super().__init__(*args, **kwargs)

        with patch("backend.services.orchestrator.httpx.AsyncClient", MockClientOk):
            assert await probe_worker_health("http://vps2.local", 0.5) is True

    asyncio.run(run_checks())


def test_dispatch_bridge_job_falls_back_to_midi_when_worker_unavailable(tmp_path: Path) -> None:
    _, SessionFactory = _make_test_db()
    cfg = Settings(
        storage_root=tmp_path,
        worker_base_url="http://127.0.0.1:19999",
        worker_health_timeout_seconds=0.2,
        ai_provider_api_key="test-key",
        soundfont_path=tmp_path / "dummy.sf2",
    )

    with SessionFactory() as db:
        job, _ = create_or_reuse_bridge_job(
            db,
            BridgeJobCreateRequest(source_track_id=uuid.uuid4(), target_track_id=uuid.uuid4()),
            cfg,
        )

    def fake_render(plan, output_path: Path, soundfont_path=None) -> NormalizedAudioResult:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"MP3DATA" * 100)
        return NormalizedAudioResult(
            file_path=str(output_path),
            mime_type="audio/mpeg",
            duration_seconds=float(plan.duration_seconds),
            sample_rate=44100,
            channels=2,
            bitrate_kbps=192,
            generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK,
        )

    with (
        patch("backend.services.orchestrator.probe_worker_health", return_value=False),
        patch("backend.services.orchestrator.render_midi_fallback", side_effect=fake_render),
    ):
        asyncio.run(dispatch_bridge_job(job.id, SessionFactory, cfg))

    with SessionFactory() as db:
        refreshed = db.get(BridgeJob, job.id)
        assert refreshed is not None
        assert refreshed.status == BridgeJobStatus.COMPLETED.value
        assert refreshed.generator_source == GeneratorSource.FLUIDSYNTH_FALLBACK.value
        assert refreshed.result_asset_id is not None


def test_bridge_router_endpoints_and_http_range_streaming(tmp_path: Path) -> None:
    _, SessionFactory = _make_test_db()
    cfg = Settings(
        storage_root=tmp_path,
        worker_base_url="http://127.0.0.1:19999",
        worker_health_timeout_seconds=0.2,
        ai_provider_api_key="",
        soundfont_path=tmp_path / "dummy.sf2",
    )

    def override_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: cfg

    def fake_render(plan, output_path: Path, soundfont_path=None) -> NormalizedAudioResult:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        return NormalizedAudioResult(
            file_path=str(output_path),
            mime_type="audio/mpeg",
            duration_seconds=12.0,
            sample_rate=44100,
            channels=2,
            bitrate_kbps=192,
            generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK,
        )

    try:
        with patch("backend.services.orchestrator.render_midi_fallback", side_effect=fake_render):
            with TestClient(app) as client:
                same_id = str(uuid.uuid4())
                bad_resp = client.post(
                    "/api/v1/bridge/jobs",
                    json={"source_track_id": same_id, "target_track_id": same_id},
                )
                assert bad_resp.status_code == 422

                track_a = client.post(
                    "/api/v1/library/tracks",
                    json={"title": "Bridge Source", "duration_ms": 1000},
                ).json()["id"]
                track_b = client.post(
                    "/api/v1/library/tracks",
                    json={"title": "Bridge Target", "duration_ms": 1000},
                ).json()["id"]
                create_resp = client.post(
                    "/api/v1/bridge/jobs",
                    json={"source_track_id": track_a, "target_track_id": track_b},
                )
                assert create_resp.status_code == 200
                job_id = create_resp.json()["id"]

                status_resp = client.get(f"/api/v1/bridge/jobs/{job_id}")
                assert status_resp.status_code == 200
                job_data = status_resp.json()
                assert job_data["status"] == "completed"
                assert job_data["generator_source"] == "fluidsynth_fallback"
                asset_id = job_data["result_asset"]["id"]

                # Full stream (200)
                full_audio = client.get(f"/api/v1/bridge/assets/{asset_id}")
                assert full_audio.status_code == 200
                assert full_audio.headers["accept-ranges"] == "bytes"
                assert full_audio.content == b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

                # HTTP Range stream (206 Partial Content)
                range_audio = client.get(
                    f"/api/v1/bridge/assets/{asset_id}",
                    headers={"Range": "bytes=0-9"},
                )
                assert range_audio.status_code == 206
                assert range_audio.headers["content-range"] == "bytes 0-9/36"
                assert range_audio.content == b"0123456789"

                # Invalid Range (416)
                bad_range = client.get(
                    f"/api/v1/bridge/assets/{asset_id}",
                    headers={"Range": "bytes=500-900"},
                )
                assert bad_range.status_code == 416

                # History list & delete (204)
                assets_list = client.get("/api/v1/bridge/assets")
                assert assets_list.status_code == 200
                assert len(assets_list.json()) == 1

                del_resp = client.delete(f"/api/v1/bridge/assets/{asset_id}")
                assert del_resp.status_code == 204
                assert client.get(f"/api/v1/bridge/assets/{asset_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()
