"""Production-readiness guards: upload concurrency, job validation, and rate-limit client identity."""

from __future__ import annotations

import concurrent.futures
import io
import math
import struct
import sys
import threading
import wave
from pathlib import Path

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
from backend.models.bridge import ensure_bridge_tables
from backend.models.library import ensure_library_tables
from backend.routers import assets as assets_router
from engine.analyzer import analyze_segment as real_analyze_segment


def _make_wav_bytes(duration_seconds: float = 0.2, freq_hz: float = 440.0, amp: float = 0.4) -> bytes:
    rate = 44100
    total = int(duration_seconds * rate)
    frames = bytearray()
    for i in range(total):
        sample = int(amp * math.sin(2.0 * math.pi * freq_hz * (i / rate)) * 32767)
        frames.extend(struct.pack("<hh", sample, sample))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _make_full_test_client(tmp_path: Path) -> TestClient:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    ensure_library_tables(engine)
    ensure_bridge_tables(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    cfg = Settings(
        storage_root=tmp_path,
        worker_base_url="http://127.0.0.1:19999",
        worker_health_timeout_seconds=0.2,
        ai_provider_api_key="",
        signed_url_secret="test_signed_secret_123",
        soundfont_path=tmp_path / "missing.sf2",
    )

    def override_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: cfg
    return TestClient(app)


def test_upload_analysis_does_not_block_the_event_loop(tmp_path: Path, monkeypatch) -> None:
    """A slow upload analysis must not stall other requests on the same server."""
    analysis_started = threading.Event()
    release_analysis = threading.Event()

    def slow_analyze(*args, **kwargs):
        analysis_started.set()
        release_analysis.wait(timeout=15)
        return real_analyze_segment(*args, **kwargs)

    monkeypatch.setattr(assets_router, "analyze_segment", slow_analyze)

    try:
        with _make_full_test_client(tmp_path) as client:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                upload = pool.submit(
                    client.post,
                    "/api/v1/assets/upload",
                    files={"file": ("Slow.wav", _make_wav_bytes(), "audio/wav")},
                )
                assert analysis_started.wait(timeout=15), "upload never reached the analysis step"

                health = pool.submit(client.get, "/health")
                try:
                    response = health.result(timeout=10)
                except concurrent.futures.TimeoutError as exc:
                    raise AssertionError(
                        "event loop was blocked while the upload analysis was running"
                    ) from exc
                assert response.status_code == 200

                release_analysis.set()
                created = upload.result(timeout=60)
                assert created.status_code == 201
                assert created.json()["analysis"] is not None
    finally:
        release_analysis.set()
        app.dependency_overrides.clear()


def test_bridge_job_rejects_unknown_tracks(tmp_path: Path) -> None:
    """A job for a track that does not exist is rejected instead of queued as a phantom job."""
    unknown = "11111111-1111-1111-1111-111111111111"
    other = "22222222-2222-2222-2222-222222222222"

    try:
        with _make_full_test_client(tmp_path) as client:
            response = client.post(
                "/api/v1/bridge/jobs",
                json={"source_track_id": unknown, "target_track_id": other},
            )
            assert response.status_code == 404
            assert client.get("/api/v1/bridge/jobs").json() == []

            source = client.post(
                "/api/v1/library/tracks",
                json={"title": "Known Source", "duration_ms": 1000},
            ).json()["id"]
            accepted = client.post(
                "/api/v1/bridge/jobs",
                json={"source_track_id": source, "target_track_id": other},
            )
            assert accepted.status_code == 404
            assert client.get("/api/v1/bridge/jobs").json() == []
    finally:
        app.dependency_overrides.clear()


def test_rate_limit_ignores_forwarded_header_from_untrusted_peer(monkeypatch) -> None:
    """X-Forwarded-For may only set the rate-limit key when the peer is a configured proxy."""
    from starlette.requests import Request

    from backend.core import rate_limit

    def make_request(peer: str, forwarded: str | None) -> Request:
        headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
        return Request(
            {
                "type": "http",
                "method": "GET",
                "path": "/",
                "headers": headers,
                "client": (peer, 1234),
            }
        )

    monkeypatch.delenv("TRUSTED_PROXY_HOSTS", raising=False)
    assert rate_limit._client_key(make_request("10.0.0.1", "203.0.113.9")) == "10.0.0.1"

    monkeypatch.setenv("TRUSTED_PROXY_HOSTS", "10.0.0.1")
    assert rate_limit._client_key(make_request("10.0.0.1", "203.0.113.9")) == "203.0.113.9"
    assert rate_limit._client_key(make_request("10.0.0.2", "203.0.113.9")) == "10.0.0.2"
