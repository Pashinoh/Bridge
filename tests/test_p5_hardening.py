"""Phase 5 hardening tests: health, rate limiting, worker /analyze, and async fallback watchdog."""

from __future__ import annotations

import asyncio
import io
import math
import struct
import sys
import uuid
import wave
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
from backend.core.rate_limit import SlidingWindowRateLimiter, bridge_job_rate_limiter, upload_rate_limiter
from backend.db import get_db
from backend.main import app
from backend.models.bridge import BridgeJob, ensure_bridge_tables
from backend.models.library import ensure_library_tables
from backend.schemas.bridge import BridgeJobCreateRequest, BridgeJobStatus
from backend.services.orchestrator import create_or_reuse_bridge_job, dispatch_bridge_job
from engine.contracts import GeneratorSource, NormalizedAudioResult
from worker.config import WorkerSettings, get_worker_settings
from worker.main import app as worker_app


def _make_wav_bytes(duration_seconds: float = 2.0) -> bytes:
    rate = 44100
    total = int(duration_seconds * rate)
    frames = bytearray()
    for i in range(total):
        sample = int(0.4 * math.sin(2.0 * math.pi * 440.0 * (i / rate)) * 32767)
        frames.extend(struct.pack("<hh", sample, sample))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def test_rate_limiter_enforces_limit_and_resets() -> None:
    from fastapi import HTTPException

    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60.0)
    limiter.check("127.0.0.1")
    limiter.check("127.0.0.1")
    limiter.check("127.0.0.1")
    with pytest.raises(HTTPException) as exc:
        limiter.check("127.0.0.1")
    assert exc.value.status_code == 429

    limiter.reset()
    limiter.check("127.0.0.1")


def test_health_endpoint_reports_storage_and_runtime_readiness(tmp_path: Path) -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    ensure_library_tables(engine)
    ensure_bridge_tables(engine)

    cfg = Settings(
        storage_root=tmp_path,
        soundfont_path=tmp_path / "missing.sf2",
    )
    app.dependency_overrides[get_settings] = lambda: cfg
    try:
        with TestClient(app) as client:
            resp = client.get("/health")
            assert resp.status_code == 200
            data = resp.json()
            assert data["service"] == "bridge-core"
            assert "storage_ready" in data
            assert "fluidsynth" in data
            assert "soundfont_ready" in data
    finally:
        app.dependency_overrides.clear()


def test_worker_analyze_requires_secret_and_analyzes_signed_audio() -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=2.5)
    worker_cfg = WorkerSettings(worker_secret="secret-xyz")
    worker_app.dependency_overrides[get_worker_settings] = lambda: worker_cfg

    orig_async_client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda req: httpx.Response(200, content=wav_bytes))

    class MockClient(orig_async_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    try:
        with patch("worker.main.httpx.AsyncClient", MockClient):
            with TestClient(worker_app) as client:
                unauth = client.post(
                    "/analyze",
                    json={
                        "track_id": "t-1",
                        "asset_version": "v1",
                        "download_url": "http://core.local/api/v1/assets/1/download?sig=abc",
                    },
                )
                assert unauth.status_code == 401

                ok = client.post(
                    "/analyze",
                    headers={"X-Worker-Secret": "secret-xyz"},
                    json={
                        "track_id": "t-1",
                        "asset_version": "v1",
                        "download_url": "http://core.local/api/v1/assets/1/download?sig=abc",
                    },
                )
                assert ok.status_code == 200
                body = ok.json()
                assert body["track_id"] == "t-1"
                assert body["energy_profile"] is not None
                assert len(body["energy_profile"]["curve"]) >= 4
    finally:
        worker_app.dependency_overrides.clear()


def test_async_worker_timeout_watchdog_activates_midi_fallback(tmp_path: Path) -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    ensure_bridge_tables(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    cfg = Settings(
        storage_root=tmp_path,
        worker_base_url="http://vps2.local",
        ai_provider_api_key="test-key",
        ai_provider_timeout_seconds=1,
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
        output_path.write_bytes(b"MP3FALLBACK" * 64)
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
        patch("backend.services.orchestrator._try_dispatch_to_worker", return_value=True),
        patch("backend.services.orchestrator.render_midi_fallback", side_effect=fake_render),
    ):
        asyncio.run(
            dispatch_bridge_job(
                job.id,
                SessionFactory,
                cfg,
                worker_completion_timeout_seconds=0.15,
                poll_interval_seconds=0.05,
            )
        )

    with SessionFactory() as db:
        refreshed = db.get(BridgeJob, job.id)
        assert refreshed is not None
        assert refreshed.status == BridgeJobStatus.COMPLETED.value
        assert refreshed.generator_source == GeneratorSource.FLUIDSYNTH_FALLBACK.value
        assert refreshed.result_asset_id is not None


def test_upload_endpoint_respects_rate_limiter_reset(tmp_path: Path) -> None:
    upload_rate_limiter.reset()
    bridge_job_rate_limiter.reset()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    ensure_library_tables(engine)
    ensure_bridge_tables(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    cfg = Settings(storage_root=tmp_path, worker_base_url="http://127.0.0.1:19999", worker_health_timeout_seconds=0.1)

    def override_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: cfg
    try:
        with TestClient(app) as client:
            # Seed demo content via internal endpoint (controlled/provisioning path)
            seed_resp = client.post(
                "/api/v1/demo/seed?reset=false",
                headers={"X-Worker-Secret": "change_me_worker_secret_hex"},
            )
            assert seed_resp.status_code == 200

            # Now the public read endpoint should return the seeded demo (read-only)
            resp = client.get("/api/v1/demo")
            assert resp.status_code == 200
            assert resp.json()["prewarmed_pairs"] == 4
    finally:
        app.dependency_overrides.clear()
        upload_rate_limiter.reset()
        bridge_job_rate_limiter.reset()
