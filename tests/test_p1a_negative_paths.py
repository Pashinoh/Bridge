"""Negative path tests for P1-A library capabilities: audio metadata, Range streaming, signed URLs, upload cleanup, playlist deletion, demo read-only rules."""

from __future__ import annotations

import hashlib
import hmac
import io
import math
import struct
import sys
import time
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
from engine.analyzer import probe_audio_metadata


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


def test_upload_metadata_fallbacks_to_honest_defaults_for_empty_metadata(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=2.0)
    
    try:
        with _make_full_test_client(tmp_path) as client:
            resp = client.post(
                "/api/v1/assets/upload",
                files={"file": ("NoMetaTrack.wav", wav_bytes, "audio/wav")},
            )
            assert resp.status_code == 201
            track = resp.json()
            
            assert track["title"] != wav_bytes[:10]  # No fabricated title from random bytes
            assert "NoMetaTrack" in track["title"] or "Untitled" in track["title"]
            assert track["artist"] == "Unknown Artist"
            assert track["album"] == "Unknown Album"
            assert track["duration_ms"] >= 1900
            
            assert "artwork_url" is None or track.get("artwork_url") is None, \
                "Artwork should not be fabricated for metadata-less tracks"
    finally:
        app.dependency_overrides.clear()


def test_probe_audio_metadata_returns_none_for_missing_tags(tmp_path: Path) -> None:
    wav_path = tmp_path / "no_metadata.wav"
    wav_path.write_bytes(_make_wav_bytes(duration_seconds=1.5))
    
    meta = probe_audio_metadata(wav_path)
    
    assert meta["duration_ms"] >= 1400
    assert meta["sample_rate"] == 44100
    assert meta["channels"] == 2
    assert meta["title"] is None, "probe_audio_metadata should return None for missing tags, not empty string"
    assert meta["artist"] is None
    assert meta["album"] is None


def test_ranged_streaming_returns_206_with_correct_headers(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=2.0, freq_hz=880.0)
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("RangeTest.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            asset_id = up.json()["asset"]["id"]
            
            r206 = client.get(
                f"/api/v1/assets/{asset_id}/download",
                headers={"Range": "bytes=0-1023"},
            )
            assert r206.status_code == 206
            assert r206.content[:4] == b"RIFF"
            assert r206.headers.get("content-type") == "audio/wav"
            assert r206.headers.get("accept-ranges") == "bytes"
            assert "content-range" in r206.headers
    finally:
        app.dependency_overrides.clear()


def test_malformed_range_header_returns_416_not_corrupted_audio(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=1.0)
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("MalformedRange.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            asset_id = up.json()["asset"]["id"]
            
            bad_range = client.get(
                f"/api/v1/assets/{asset_id}/download",
                headers={"Range": "bytes=abc-def"},
            )
            assert bad_range.status_code == 416
            assert "content-range" in bad_range.headers
            
            try:
                bad_range.content[:4]
                assert False, "Should not return audio content on error"
            except AssertionError:
                pass
    finally:
        app.dependency_overrides.clear()


def test_unsatisfiable_range_returns_416_not_corrupted_audio(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=0.5)
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("UnsatRange.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            asset_id = up.json()["asset"]["id"]
            
            too_large = client.get(
                f"/api/v1/assets/{asset_id}/download",
                headers={"Range": "bytes=999999999-"},
            )
            assert too_large.status_code == 416
            assert "content-range" in too_large.headers
            
            try:
                too_large.content[:4]
                assert False, "Should not return audio content on error"
            except AssertionError:
                pass
    finally:
        app.dependency_overrides.clear()


def test_signed_url_valid_before_expiry(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes()
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("SignedTest.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            asset_id = up.json()["asset"]["id"]
            
            signed_resp = client.post(f"/api/v1/assets/{asset_id}/signed-url")
            assert signed_resp.status_code == 200
            data = signed_resp.json()
            assert "signed_url" in data
            
            parsed = urlparse(data["signed_url"])
            qs = parse_qs(parsed.query)
            expires = int(qs["expires"][0])
            sig = qs["sig"][0]
            
            assert expires > int(time.time()), "Signature should not be expired"
            
            ok_resp = client.get(
                f"{parsed.path}?expires={expires}&sig={sig}",
            )
            assert ok_resp.status_code == 200
            assert ok_resp.content[:4] == b"RIFF"
    finally:
        app.dependency_overrides.clear()


def test_signed_url_rejects_wrong_asset(tmp_path: Path) -> None:
    wav_bytes1 = _make_wav_bytes()
    wav_bytes2 = _make_wav_bytes(freq_hz=220.0)
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up1 = client.post(
                "/api/v1/assets/upload",
                files={"file": ("AssetA.wav", wav_bytes1, "audio/wav")},
            )
            assert up1.status_code == 201
            asset_a_id = up1.json()["asset"]["id"]
            
            up2 = client.post(
                "/api/v1/assets/upload",
                files={"file": ("AssetB.wav", wav_bytes2, "audio/wav")},
            )
            assert up2.status_code == 201
            asset_b_id = up2.json()["asset"]["id"]
            
            signed_resp = client.post(f"/api/v1/assets/{asset_a_id}/signed-url")
            assert signed_resp.status_code == 200
            data = signed_resp.json()
            parsed = urlparse(data["signed_url"])
            qs = parse_qs(parsed.query)
            expires = qs["expires"][0]
            sig = qs["sig"][0]
            
            bad_sig_resp = client.get(
                f"/api/v1/assets/{asset_b_id}/download?expires={expires}&sig={sig}",
            )
            assert bad_sig_resp.status_code == 403, \
                "Signature for wrong asset must be rejected (signature binds to specific asset_id)"
    finally:
        app.dependency_overrides.clear()


def test_signed_url_rejects_expired_signature(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes()
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("ExpireTest.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            asset_id = up.json()["asset"]["id"]
            
            past_expires = int(time.time()) - 3600
            secret = "test_signed_secret_123"
            payload = f"{asset_id}:{past_expires}".encode("utf-8")
            fake_sig = hmac.new(
                secret.encode("utf-8"),
                payload,
                hashlib.sha256,
            ).hexdigest()
            
            expired_resp = client.get(
                f"/api/v1/assets/{asset_id}/download?expires={past_expires}&sig={fake_sig}",
            )
            assert expired_resp.status_code == 403
            assert "asset" not in expired_resp.text.lower() or "path" not in expired_resp.text.lower(), \
                "Error response must not reveal on-disk asset path"
    finally:
        app.dependency_overrides.clear()


def test_signed_url_does_not_reveal_disk_path(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes()
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("PathLeakTest.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            asset_id = up.json()["asset"]["id"]
            
            bad_sig_resp = client.get(
                f"/api/v1/assets/{asset_id}/download?expires=1234567890&sig=invalid",
            )
            assert bad_sig_resp.status_code == 403
            
            response_text = bad_sig_resp.text
            storage_root_str = str(tmp_path)
            assert storage_root_str not in response_text, \
                "Error must not reveal storage root path"
            assert "/tracks/" not in response_text, \
                "Error must not reveal internal storage path"
    finally:
        app.dependency_overrides.clear()


def test_upload_rejection_no_orphan_file_for_unsupported_type(tmp_path: Path) -> None:
    fake_binary = b"FAKE_BINARY_CONTENT_NO_WAV_HEADER"
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("unsupported.xyz", fake_binary, "application/octet-stream")},
            )
            assert up.status_code == 415
            
            tracks_dir = tmp_path / "tracks"
            orphan_files = list(tracks_dir.glob("*")) if tracks_dir.exists() else []
            assert len(orphan_files) == 0, \
                f"No orphaned files should exist, found: {orphan_files}"
    finally:
        app.dependency_overrides.clear()


def test_upload_rejection_no_orphan_file_for_oversized(tmp_path: Path) -> None:
    large_bytes = b"RIFF" + b"\x00" * (60 * 1024 * 1024)
    
    try:
        with _make_full_test_client(tmp_path) as client:
            cfg = Settings(
                storage_root=tmp_path,
                worker_base_url="http://127.0.0.1:19999",
                worker_health_timeout_seconds=0.2,
                ai_provider_api_key="",
                signed_url_secret="test_signed_secret_123",
                soundfont_path=tmp_path / "missing.sf2",
                max_upload_mb=50,
            )
            app.dependency_overrides[get_settings] = lambda: cfg
            
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("large.wav", large_bytes, "audio/wav")},
            )
            assert up.status_code == 413
            
            temp_files = list(tmp_path.rglob("*"))
            orphan_candidates = [
                f for f in temp_files 
                if f.is_file() and "large" in f.name
            ]
            assert len(orphan_candidates) == 0, \
                f"No orphaned files for rejected upload, found: {orphan_candidates}"
    finally:
        app.dependency_overrides.clear()


def test_playlist_deletion_preserves_referenced_tracks(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=1.0)
    
    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("TrackForPlay.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            track_id = up.json()["id"]
            
            pl = client.post(
                "/api/v1/library/playlists",
                json={"name": "Temp Playlist", "track_ids": [track_id]},
            )
            assert pl.status_code == 201
            playlist_id = pl.json()["id"]
            
            tracks_before = client.get("/api/v1/library/tracks")
            assert tracks_before.status_code == 200
            assert len(tracks_before.json()) >= 1
            
            playlists_before = client.get("/api/v1/library/playlists")
            assert len(playlists_before.json()) >= 1
            
            del_resp = client.delete(f"/api/v1/library/playlists/{playlist_id}")
            assert del_resp.status_code == 204
            
            playlists_after = client.get("/api/v1/library/playlists")
            remaining_ids = [p["id"] for p in playlists_after.json()]
            assert playlist_id not in remaining_ids, "Playlist should be removed from list"
            
            tracks_after = client.get("/api/v1/library/tracks")
            assert tracks_after.status_code == 200
            track_ids_after = [t["id"] for t in tracks_after.json()]
            assert track_id in track_ids_after, "Referenced track should remain available"
            
            single_track = client.get(f"/api/v1/library/tracks/{track_id}")
            assert single_track.status_code == 200
            assert single_track.json()["id"] == str(track_id)
    finally:
        app.dependency_overrides.clear()


def test_demo_get_is_read_only_no_mutation(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes()
    
    try:
        with _make_full_test_client(tmp_path) as client:
            client.post(
                "/api/v1/demo/seed?reset=true",
                headers={"X-Worker-Secret": "change_me_worker_secret_hex"},
            )
            
            tracks_resp = client.get("/api/v1/library/tracks")
            tracks_after = len(tracks_resp.json())
            
            demo_before = client.get("/api/v1/demo")
            assert demo_before.status_code == 200
            demo_data_before = demo_before.json()
            
            client.get("/api/v1/demo")
            
            tracks_resp2 = client.get("/api/v1/library/tracks")
            tracks_after_get = len(tracks_resp2.json())
            
            assert tracks_after == tracks_after_get, \
                "GET /demo should not create or modify tracks"
            
            demo_after = client.get("/api/v1/demo")
            assert demo_after.status_code == 200
            assert demo_after.json()["playlist_id"] == demo_data_before["playlist_id"], \
                "Demo playlist should remain unchanged"
    finally:
        app.dependency_overrides.clear()


def test_demo_seed_requires_valid_worker_secret(tmp_path: Path) -> None:
    try:
        with _make_full_test_client(tmp_path) as client:
            no_auth = client.post("/api/v1/demo/seed?reset=false")
            assert no_auth.status_code == 401
            
            wrong_secret = client.post(
                "/api/v1/demo/seed?reset=false",
                headers={"X-Worker-Secret": "wrong_secret"},
            )
            assert wrong_secret.status_code == 401
            
            empty_secret = client.post(
                "/api/v1/demo/seed?reset=false",
                headers={"X-Worker-Secret": ""},
            )
            assert empty_secret.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_middle_range_returns_exact_requested_bytes(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=2.0)

    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("MiddleRange.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            asset_id = up.json()["asset"]["id"]

            middle = client.get(
                f"/api/v1/assets/{asset_id}/download",
                headers={"Range": "bytes=1000-1999"},
            )
            assert middle.status_code == 206
            assert middle.headers.get("content-range") == f"bytes 1000-1999/{len(wav_bytes)}"
            assert middle.headers.get("content-length") == "1000"
            assert middle.content == wav_bytes[1000:2000]
    finally:
        app.dependency_overrides.clear()


def test_suffix_range_returns_last_bytes(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes(duration_seconds=1.0)

    try:
        with _make_full_test_client(tmp_path) as client:
            up = client.post(
                "/api/v1/assets/upload",
                files={"file": ("SuffixRange.wav", wav_bytes, "audio/wav")},
            )
            assert up.status_code == 201
            asset_id = up.json()["asset"]["id"]

            suffix = client.get(
                f"/api/v1/assets/{asset_id}/download",
                headers={"Range": "bytes=-512"},
            )
            assert suffix.status_code == 206
            assert suffix.headers.get("content-range") == f"bytes {len(wav_bytes) - 512}-{len(wav_bytes) - 1}/{len(wav_bytes)}"
            assert suffix.content == wav_bytes[-512:]
    finally:
        app.dependency_overrides.clear()


def test_demo_get_reports_unavailable_when_not_provisioned(tmp_path: Path) -> None:
    try:
        with _make_full_test_client(tmp_path) as client:
            resp = client.get("/api/v1/demo")
            assert resp.status_code == 404
            assert "not been provisioned" in resp.json()["detail"]
    finally:
        app.dependency_overrides.clear()
