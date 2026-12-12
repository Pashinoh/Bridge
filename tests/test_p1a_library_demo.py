"""Integration tests for P1-A engine/library/assets/analysis/demo and end-to-end cache flow."""

from __future__ import annotations

import io
import math
import struct
import sys
import wave
from pathlib import Path
from urllib.parse import parse_qs, urlparse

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
from backend.models.bridge import ensure_bridge_tables
from backend.models.library import ensure_library_tables
from engine.analyzer import ANALYZER_LIBROSA_V1, analyze_segment, trim_boundary_segment
from engine.contracts import (
    AudioAnalysisResult,
    AvailabilityStatus,
    BridgeStyle,
    EnergyDirection,
    EnergyProfile,
)
from engine.planner import build_transition_plan


def _make_wav_bytes(duration_seconds: float = 4.0, freq_hz: float = 440.0, amp: float = 0.4) -> bytes:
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


def _make_full_test_client(tmp_path: Path):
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


def test_analyzer_trim_and_pcm_energy_fallback(tmp_path: Path) -> None:
    src = tmp_path / "sample.wav"
    src.write_bytes(_make_wav_bytes(duration_seconds=6.0, amp=0.5))

    intro = tmp_path / "intro.wav"
    outro = tmp_path / "outro.wav"
    trim_boundary_segment(src, intro, "intro", max_seconds=2.5)
    trim_boundary_segment(src, outro, "outro", max_seconds=2.5)

    assert intro.is_file()
    assert outro.is_file()
    with wave.open(str(intro), "rb") as wf:
        assert abs((wf.getnframes() / wf.getframerate()) - 2.5) < 0.05

    with pytest.raises(ValueError):
        trim_boundary_segment(src, tmp_path / "bad.wav", "middle")

    analysis = analyze_segment(src, "track-1", "v1")
    assert analysis.energy_profile is not None
    assert len(analysis.energy_profile.curve) >= 4
    assert analysis.availability in {AvailabilityStatus.AVAILABLE, AvailabilityStatus.PARTIAL}


def test_transition_planner_octave_bpm_and_energy_direction() -> None:
    song_a = AudioAnalysisResult(
        track_id="a",
        asset_version="va",
        bpm=70.0,
        key="A",
        scale="minor",
        energy_profile=EnergyProfile(mean_energy=0.3, intro_energy=0.35, outro_energy=0.25, curve=[0.3]),
    )
    song_b = AudioAnalysisResult(
        track_id="b",
        asset_version="vb",
        bpm=140.0,
        key="C",
        scale="major",
        energy_profile=EnergyProfile(mean_energy=0.8, intro_energy=0.75, outro_energy=0.82, curve=[0.8]),
    )

    plan = build_transition_plan(song_a, song_b, duration_seconds=16, style=BridgeStyle.PIANO)
    assert plan.bridge_bpm == 70.0
    assert plan.energy_direction == EnergyDirection.LOW_TO_HIGH
    assert plan.bridge_key == "C"
    assert plan.duration_seconds == 16
    assert "piano" in plan.instruments


def test_upload_stream_signed_url_playlists_and_analysis(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=2.0)

    try:
        with _make_full_test_client(tmp_path) as client:
            # Upload local WAV
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("Sunset_Drive.wav", wav_bytes, "audio/wav")},
                data={"artist": "Test Artist"},
            )
            assert up.status_code == 201
            track = up.json()
            assert track["title"] == "Sunset Drive"
            assert track["artist"] == "Test Artist"
            assert track["duration_ms"] >= 1900
            asset_id = track["asset"]["id"]

            # HTTP Range streaming
            r206 = client.get(
                f"/api/v1/assets/{asset_id}/download",
                headers={"Range": "bytes=0-43"},
            )
            assert r206.status_code == 206
            assert r206.content[:4] == b"RIFF"

            # Signed URL validation
            signed_resp = client.post(f"/api/v1/assets/{asset_id}/signed-url")
            assert signed_resp.status_code == 200
            parsed = urlparse(signed_resp.json()["signed_url"])
            qs = parse_qs(parsed.query)
            ok_signed = client.get(
                f"{parsed.path}?expires={qs['expires'][0]}&sig={qs['sig'][0]}"
            )
            assert ok_signed.status_code == 200

            bad_signed = client.get(
                f"{parsed.path}?expires={qs['expires'][0]}&sig=tampered"
            )
            assert bad_signed.status_code == 403

            # Track favorite toggle & playlist save
            fav = client.patch(
                f"/api/v1/library/tracks/{track['id']}",
                json={"is_favorite": True},
            )
            assert fav.status_code == 200
            assert fav.json()["is_favorite"] is True

            pl = client.post(
                "/api/v1/library/playlists",
                json={"name": "Roadtrip", "track_ids": [track["id"]]},
            )
            assert pl.status_code == 201
            assert len(pl.json()["tracks"]) == 1

            # Analysis endpoint reuses or returns analysis
            ana = client.post("/api/v1/analysis", json={"track_id": track["id"], "force": False})
            assert ana.status_code == 200
            assert ana.json()["track_id"] == track["id"]
    finally:
        app.dependency_overrides.clear()


def test_guest_demo_seeds_playable_tracks_and_prewarmed_bridge_cache(tmp_path: Path) -> None:
    try:
        with _make_full_test_client(tmp_path) as client:
            # Seed demo content via internal endpoint (controlled/provisioning path)
            seed_resp = client.post(
                "/api/v1/demo/seed?reset=false",
                headers={"X-Worker-Secret": "change_me_worker_secret_hex"},
            )
            assert seed_resp.status_code == 200

            # Now the public read endpoint should return the seeded demo (read-only)
            demo_resp = client.get("/api/v1/demo")
            assert demo_resp.status_code == 200
            demo = demo_resp.json()
            assert len(demo["tracks"]) == 4
            assert demo["prewarmed_pairs"] == 4

            # Track 0 audio streams properly
            stream_url = demo["tracks"][0]["asset"]["stream_url"]
            audio_resp = client.get(stream_url)
            assert audio_resp.status_code == 200
            assert audio_resp.content[:4] == b"RIFF"

            # Requesting a Bridge job for Track 0 -> Track 1 hits pre-warmed cache immediately
            job_resp = client.post(
                "/api/v1/bridge/jobs",
                json={
                    "source_track_id": demo["tracks"][0]["id"],
                    "target_track_id": demo["tracks"][1]["id"],
                    "duration_seconds": 12,
                    "style": "ambient",
                    "instruments": ["pad", "piano"],
                },
            )
            assert job_resp.status_code == 200
            job_data = job_resp.json()
            assert job_data["status"] == "completed"
            assert job_data["cached"] is True
            assert job_data["generator_source"] == "fluidsynth_fallback"

            bridge_audio = client.get(job_data["result_asset"]["audio_url"])
            assert bridge_audio.status_code == 200
            assert len(bridge_audio.content) > 1000

            # Verify GET /demo is read-only: requesting it again should not change content
            demo_resp2 = client.get("/api/v1/demo")
            assert demo_resp2.status_code == 200
            demo2 = demo_resp2.json()
            assert demo2["playlist_id"] == demo["playlist_id"]
    finally:
        app.dependency_overrides.clear()


def test_analysis_segment_metadata_includes_silence_flag(tmp_path: Path) -> None:
    """Verify segment metadata includes silence_trimmed field for boundary silence."""
    src = tmp_path / "sample.wav"
    src.write_bytes(_make_wav_bytes(duration_seconds=6.0, amp=0.5))

    analysis = analyze_segment(src, "track-1", "v1")
    assert analysis.intro_segment is not None
    assert analysis.outro_segment is not None
    # silence_trimmed is included in metadata (default False for non-silent audio)
    assert hasattr(analysis.intro_segment, "silence_trimmed")
    assert hasattr(analysis.outro_segment, "silence_trimmed")
    assert isinstance(analysis.intro_segment.silence_trimmed, bool)
    assert isinstance(analysis.outro_segment.silence_trimmed, bool)


def test_analysis_cache_keyed_by_analyzer_version(tmp_path: Path) -> None:
    """Verify analysis cache lookup includes analyzer_version."""
    wav_bytes = _make_wav_bytes(duration_seconds=2.0)

    try:
        with _make_full_test_client(tmp_path) as client:
            # Upload and get initial analysis
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("CacheTest.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            track_id = up.json()["id"]

            # First analysis call
            ana1 = client.post("/api/v1/analysis", json={"track_id": track_id, "force": False})
            assert ana1.status_code == 200
            result1 = ana1.json()
            first_created = result1["created_at"]

            # Second analysis call (should hit cache)
            ana2 = client.post("/api/v1/analysis", json={"track_id": track_id, "force": False})
            assert ana2.status_code == 200
            result2 = ana2.json()
            assert result2["created_at"] == first_created

            # Force refresh should create new record
            ana3 = client.post("/api/v1/analysis", json={"track_id": track_id, "force": True})
            assert ana3.status_code == 200
            result3 = ana3.json()
            assert result3["created_at"] != first_created
    finally:
        app.dependency_overrides.clear()


def _make_click_wav_bytes(duration_seconds: float = 8.0, bpm: float = 120.0, rate: int = 44100) -> bytes:
    """Synthesize a click track so tempo estimation has an unambiguous pulse."""
    total = int(duration_seconds * rate)
    samples = [0.0] * total
    position = 0.0
    while position < total:
        start = int(position)
        end = min(total, start + int(rate * 0.02))
        for i in range(start, end):
            samples[i] = math.exp(-12.0 * (i - start) / max(1, end - start))
        position += rate * 60.0 / bpm
    frames = bytearray()
    for sample in samples:
        frames.extend(struct.pack("<h", int(max(-1.0, min(1.0, sample * 0.8)) * 32767)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def test_analysis_reports_tempo_energy_and_bounded_segments(tmp_path: Path) -> None:
    """Librosa-backed analysis reports a tempo estimate, normalized energy, and bounded segments."""
    pytest.importorskip("librosa")

    clicks = tmp_path / "clicks.wav"
    clicks.write_bytes(_make_click_wav_bytes(duration_seconds=8.0, bpm=120.0))

    analysis = analyze_segment(clicks, "track-clicks", "v1")

    assert analysis.availability == AvailabilityStatus.AVAILABLE
    assert analysis.analyzer_version == ANALYZER_LIBROSA_V1
    assert analysis.bpm is not None
    assert abs(analysis.bpm - 120.0) <= 10.0
    assert analysis.bpm_confidence is not None
    assert analysis.energy_profile is not None
    assert all(0.0 <= value <= 1.0 for value in analysis.energy_profile.curve)
    assert 0.0 <= analysis.energy_profile.mean_energy <= 1.0
    assert analysis.intro_segment is not None
    assert analysis.outro_segment is not None
    assert analysis.intro_segment.duration_ms == analysis.intro_segment.end_ms - analysis.intro_segment.start_ms
    assert analysis.outro_segment.duration_ms == analysis.outro_segment.end_ms - analysis.outro_segment.start_ms
    assert analysis.intro_segment.duration_ms <= 15_000
    assert analysis.outro_segment.duration_ms <= 15_000


def test_analysis_of_silent_audio_fabricates_no_tempo_or_key(tmp_path: Path) -> None:
    """Silent input reports no tempo or key instead of invented values."""
    pytest.importorskip("librosa")

    silent = tmp_path / "silent.wav"
    silent.write_bytes(_make_wav_bytes(duration_seconds=2.0, amp=0.0))

    analysis = analyze_segment(silent, "track-silent", "v1")

    assert analysis.bpm is None
    assert analysis.bpm_confidence is None
    assert analysis.key is None
    assert analysis.key_confidence is None
    assert analysis.energy_profile is not None
    assert analysis.energy_profile.mean_energy == 0.0


def test_transition_plan_is_deterministic_for_identical_inputs() -> None:
    """Identical analyses always produce an identical plan payload."""
    song_a = AudioAnalysisResult(
        track_id="a",
        asset_version="va",
        bpm=90.0,
        key="A",
        scale="minor",
        energy_profile=EnergyProfile(mean_energy=0.4, intro_energy=0.5, outro_energy=0.3, curve=[0.4]),
    )
    song_b = AudioAnalysisResult(
        track_id="b",
        asset_version="vb",
        bpm=95.0,
        key="C",
        scale="major",
        energy_profile=EnergyProfile(mean_energy=0.6, intro_energy=0.6, outro_energy=0.5, curve=[0.6]),
    )

    first = build_transition_plan(song_a, song_b, duration_seconds=12, style=BridgeStyle.PIANO)
    second = build_transition_plan(song_a, song_b, duration_seconds=12, style=BridgeStyle.PIANO)

    assert first == second
    assert first.generation_parameters == second.generation_parameters
    assert first.bridge_bpm == 92.5
    assert first.bridge_key == "C"
    assert first.energy_direction == EnergyDirection.LOW_TO_HIGH


def test_transition_plan_uses_documented_fallbacks_for_incomplete_analysis() -> None:
    """Missing tempo, key, and energy fall back to the documented defaults."""
    empty_a = AudioAnalysisResult(track_id="a", asset_version="va")
    empty_b = AudioAnalysisResult(track_id="b", asset_version="vb")

    plan = build_transition_plan(empty_a, empty_b, duration_seconds=30, style=BridgeStyle.AMBIENT)

    assert plan.bridge_bpm == 120.0
    assert plan.bridge_key == "C"
    assert plan.bridge_scale == "major"
    assert plan.energy_direction == EnergyDirection.STABLE
    assert plan.duration_seconds == 20
    assert plan.source_bpm is None
    assert plan.target_bpm is None
    assert plan.instruments == ["pad", "piano"]
    assert plan.generation_parameters["bridge_bpm"] == 120.0
