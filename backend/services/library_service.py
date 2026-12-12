"""P1-A: Library serialization, local analysis orchestration, and Guest Demo seeder."""

from __future__ import annotations

import hashlib
import math
import shutil
import struct
import uuid
import wave
from pathlib import Path

import httpx
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from backend.core.config import Settings, get_settings
from backend.models.bridge import BridgeAsset, BridgeJob, TransitionPlan, ensure_bridge_tables
from backend.models.library import (
    AudioAnalysis,
    Playlist,
    PlaylistTrack,
    Track,
    TrackAsset,
    ensure_library_tables,
)
from backend.schemas.bridge import BridgeJobStatus
from backend.schemas.library import (
    AnalysisResponse,
    GuestDemoResponse,
    TrackAssetResponse,
    TrackResponse,
)
from backend.services.orchestrator import compute_plan_cache_hash
from backend.services.storage import resolve_storage_path, sign_asset_download_url
from engine.analyzer import (
    ANALYZER_METADATA_V1,
    analyze_segment,
    resolve_analyzer_version,
)
from engine.contracts import (
    AudioAnalysisResult,
    AudioSegmentMetadata,
    AvailabilityStatus,
    BridgeStyle,
    EnergyDirection,
    EnergyProfile,
    GeneratorSource,
)
from engine.midi_fallback import render_midi_fallback
from engine.planner import build_transition_plan


class TrackExtendedResponse(TrackResponse):
    """Backward-compatible TrackResponse adding favorite & play count telemetry."""

    is_favorite: bool = False
    play_count: int = 0


class PlaylistTrackItemResponse(TrackExtendedResponse):
    position: int = 0


class PlaylistResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    is_demo: bool
    tracks: list[PlaylistTrackItemResponse] = []


def analysis_row_to_contract(row: AudioAnalysis) -> AudioAnalysisResult:
    """Convert ORM AudioAnalysis row into frozen AudioAnalysisResult contract."""
    energy_profile = None
    if isinstance(row.energy_data, dict) and "mean_energy" in row.energy_data:
        energy_profile = EnergyProfile.model_validate(row.energy_data)

    intro_seg = None
    outro_seg = None
    if isinstance(row.segment_metadata, dict):
        if isinstance(row.segment_metadata.get("intro"), dict):
            intro_seg = AudioSegmentMetadata.model_validate(row.segment_metadata["intro"])
        if isinstance(row.segment_metadata.get("outro"), dict):
            outro_seg = AudioSegmentMetadata.model_validate(row.segment_metadata["outro"])

    return AudioAnalysisResult(
        track_id=str(row.track_id),
        asset_version=row.asset_version,
        analyzer_version=row.analyzer_version,
        availability=AvailabilityStatus(row.availability),
        bpm=row.bpm,
        bpm_confidence=row.bpm_confidence,
        key=row.key,
        scale=row.scale,
        key_confidence=row.key_confidence,
        energy_profile=energy_profile,
        intro_segment=intro_seg,
        outro_segment=outro_seg,
    )


def analysis_row_to_response(row: AudioAnalysis) -> AnalysisResponse:
    return AnalysisResponse(
        id=row.id,
        track_id=row.track_id,
        result=analysis_row_to_contract(row),
        created_at=row.created_at,
    )


def track_to_response(track: Track) -> TrackExtendedResponse:
    """Convert Track ORM with latest asset & analysis to API response."""
    asset_resp: TrackAssetResponse | None = None
    if track.assets:
        latest_asset = track.assets[0]
        asset_resp = TrackAssetResponse(
            id=latest_asset.id,
            track_id=latest_asset.track_id,
            mime_type=latest_asset.mime_type,
            file_size=latest_asset.file_size,
            checksum=latest_asset.checksum,
            sample_rate=latest_asset.sample_rate,
            channels=latest_asset.channels,
            stream_url=f"/api/v1/assets/{latest_asset.id}/download",
            created_at=latest_asset.created_at,
        )

    analysis_resp: AudioAnalysisResult | None = None
    if track.analyses:
        analysis_resp = analysis_row_to_contract(track.analyses[0])

    return TrackExtendedResponse(
        id=track.id,
        title=track.title,
        artist=track.artist,
        album=track.album,
        duration_ms=track.duration_ms,
        artwork_url=track.artwork_url,
        source_type=track.source_type,
        asset=asset_resp,
        analysis=analysis_resp,
        created_at=track.created_at,
        updated_at=track.updated_at,
        is_favorite=track.is_favorite,
        play_count=track.play_count,
    )


def read_demo_playlist(db: Session, settings: Settings) -> GuestDemoResponse | None:
    """Read-only helper to load a valid demo playlist for the public GET endpoint.

    Validates that the demo playlist exists, all tracks have assets, and files exist on disk.
    Must not be used for seeding or mutation. Returns None if demo is unavailable.
    """
    cfg = settings
    ensure_library_tables(db.get_bind())
    ensure_bridge_tables(db.get_bind())

    demo_playlist = db.scalars(
        select(Playlist)
        .options(
            joinedload(Playlist.items)
            .joinedload(PlaylistTrack.track)
            .options(joinedload(Track.assets), joinedload(Track.analyses)),
        )
        .where(Playlist.is_demo.is_(True))
        .order_by(desc(Playlist.created_at))
        .limit(1)
    ).first()

    if demo_playlist is None:
        return None

    tracks_out: list[TrackExtendedResponse] = []
    valid_files = True

    for item in sorted(demo_playlist.items, key=lambda x: x.position):
        track = item.track
        if track is None or not track.assets:
            valid_files = False
            break
        asset_path = resolve_storage_path(cfg.storage_root, track.assets[0].storage_path)
        if not asset_path.is_file():
            valid_files = False
            break
        tracks_out.append(track_to_response(track))

    if not valid_files:
        return None

    # Count pre-warmed transition pairs (including last->first wrap-around)
    track_ids = [t.id for t in tracks_out if t.id is not None]
    ready_pairs: set[tuple[uuid.UUID, uuid.UUID]] = set()
    if track_ids:
        for asset in db.scalars(
            select(BridgeAsset).where(BridgeAsset.source_track_id.in_(track_ids))
        ).all():
            if asset.target_track_id is None:
                continue
            try:
                if resolve_storage_path(cfg.storage_root, asset.storage_path).is_file():
                    ready_pairs.add((asset.source_track_id, asset.target_track_id))
            except ValueError:
                continue

    pair_count = 0
    for idx in range(len(tracks_out)):
        a = tracks_out[idx]
        b = tracks_out[(idx + 1) % len(tracks_out)]
        if a.id is None or b.id is None:
            continue
        if (a.id, b.id) in ready_pairs:
            pair_count += 1

    return GuestDemoResponse(
        playlist_id=demo_playlist.id,
        name=demo_playlist.name,
        tracks=tracks_out,
        prewarmed_pairs=pair_count,
    )


def persist_analysis_result(
    db: Session,
    track_id: uuid.UUID,
    result: AudioAnalysisResult,
) -> AudioAnalysis:
    """Store AudioAnalysis row from an AudioAnalysisResult contract."""
    seg_meta: dict[str, object] = {}
    if result.intro_segment is not None:
        seg_meta["intro"] = result.intro_segment.model_dump(mode="json")
    if result.outro_segment is not None:
        seg_meta["outro"] = result.outro_segment.model_dump(mode="json")

    row = AudioAnalysis(
        track_id=track_id,
        asset_version=result.asset_version,
        analyzer_version=result.analyzer_version,
        availability=result.availability.value,
        bpm=result.bpm,
        bpm_confidence=result.bpm_confidence,
        key=result.key,
        scale=result.scale,
        key_confidence=result.key_confidence,
        energy_data=result.energy_profile.model_dump(mode="json") if result.energy_profile else None,
        segment_metadata=seg_meta or None,
    )
    db.add(row)
    db.flush()
    return row


def _try_remote_worker_analysis(
    track_id: uuid.UUID,
    asset: TrackAsset,
    asset_version: str,
    settings: Settings,
) -> AudioAnalysisResult | None:
    """Delegate audio analysis to VPS 2 (Librosa) when healthy within fast-fail timeout."""
    base = settings.worker_base_url.rstrip("/")
    if not base:
        return None
    try:
        health = httpx.get(
            f"{base}/health",
            timeout=min(3.0, settings.worker_health_timeout_seconds),
        )
        if health.status_code != 200:
            return None
        signed_url, _ = sign_asset_download_url(asset.id, settings)
        resp = httpx.post(
            f"{base}/analyze",
            json={
                "track_id": str(track_id),
                "asset_version": asset_version,
                "download_url": signed_url,
            },
            headers={"X-Worker-Secret": settings.worker_secret},
            timeout=20.0,
        )
        if resp.status_code == 200:
            return AudioAnalysisResult.model_validate(resp.json())
    except (httpx.HTTPError, ValueError):
        return None
    return None


def run_or_reuse_track_analysis(
    db: Session,
    track: Track,
    asset: TrackAsset,
    settings: Settings,
    *,
    force: bool = False,
    analyzer_version: str | None = None,
) -> AudioAnalysis:
    """Return cached AudioAnalysis matching track ID, asset version, and analyzer version.

    The analyzer_version is resolved at runtime based on the asset's file path availability
    (Librosa > WAV PCM > FFmpeg PCM > metadata-only). Use an explicit override only when
    forcing a specific analyzer version.
    """
    asset_version = asset.checksum[:16] if asset.checksum else "v1"
    file_path = resolve_storage_path(settings.storage_root, asset.storage_path)

    # Resolve the analyzer version that will actually be used for this asset
    if analyzer_version is None:
        analyzer_version = resolve_analyzer_version(file_path if file_path.is_file() else None)

    if not force:
        cached = db.scalars(
            select(AudioAnalysis)
            .where(
                AudioAnalysis.track_id == track.id,
                AudioAnalysis.asset_version == asset_version,
                AudioAnalysis.analyzer_version == analyzer_version,
            )
            .order_by(desc(AudioAnalysis.created_at))
            .limit(1)
        ).first()
        if cached is not None:
            return cached

    result = _try_remote_worker_analysis(track.id, asset, asset_version, settings)
    if result is None:
        result = analyze_segment(file_path, str(track.id), asset_version)

    row = persist_analysis_result(db, track.id, result)
    db.commit()
    db.refresh(row)
    return row


def _midi_note_to_hz(midi_note: int) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69) / 12.0))


def _synthesize_musical_wav(
    output_path: Path,
    *,
    duration_seconds: float,
    bpm: float,
    chord_roots: tuple[int, ...],
    minor: bool,
    energy_curve: tuple[float, float],
) -> tuple[int, str]:
    """Generate a warm license-safe stereo 44.1 kHz WAV track with harmonic pads and gentle melody."""
    sample_rate = 44100
    total_frames = int(round(duration_seconds * sample_rate))
    beat_seconds = 60.0 / max(50.0, bpm)
    bar_seconds = beat_seconds * 4.0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    third = 3 if minor else 4
    buf = bytearray()

    # Precompute phase increments per bar for speed
    fade_samples = min(int(0.6 * sample_rate), total_frames // 6)
    e_start, e_end = energy_curve

    for i in range(total_frames):
        t = i / sample_rate
        progress = i / max(1, total_frames - 1)
        bar_idx = int(t / bar_seconds) % len(chord_roots)
        root = chord_roots[bar_idx]
        chord_freqs = (
            _midi_note_to_hz(root - 12),
            _midi_note_to_hz(root),
            _midi_note_to_hz(root + third),
            _midi_note_to_hz(root + 7),
        )
        # Gentle arpeggio note on eighth/quarter grid
        beat_step = int(t / (beat_seconds * 0.5)) % 4
        melody_hz = _midi_note_to_hz(root + 12 + (0, third, 7, 12)[beat_step])

        # Soft beat pulse envelope
        beat_phase = (t % beat_seconds) / beat_seconds
        pulse = 0.72 + 0.28 * math.exp(-beat_phase * 3.5)

        pad_l = (
            0.35 * math.sin(2.0 * math.pi * chord_freqs[0] * t)
            + 0.28 * math.sin(2.0 * math.pi * chord_freqs[1] * t)
            + 0.22 * math.sin(2.0 * math.pi * chord_freqs[2] * t + 0.15)
            + 0.18 * math.sin(2.0 * math.pi * chord_freqs[3] * t)
        )
        pad_r = (
            0.35 * math.sin(2.0 * math.pi * chord_freqs[0] * t + 0.08)
            + 0.28 * math.sin(2.0 * math.pi * chord_freqs[1] * t + 0.35)
            + 0.22 * math.sin(2.0 * math.pi * chord_freqs[2] * t)
            + 0.18 * math.sin(2.0 * math.pi * chord_freqs[3] * t + 0.25)
        )
        arp = 0.22 * math.sin(2.0 * math.pi * melody_hz * t) * math.exp(-((t % (beat_seconds * 0.5)) / (beat_seconds * 0.5)) * 4.0)

        env = e_start + (e_end - e_start) * progress
        if i < fade_samples:
            env *= i / max(1, fade_samples)
        elif i > total_frames - fade_samples:
            env *= (total_frames - i) / max(1, fade_samples)

        left = max(-0.92, min(0.92, (pad_l + arp * 0.8) * pulse * env * 0.55))
        right = max(-0.92, min(0.92, (pad_r + arp * 1.1) * pulse * env * 0.55))
        buf.extend(struct.pack("<hh", int(left * 32767), int(right * 32767)))

    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(buf))

    raw_bytes = output_path.read_bytes()
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    return len(raw_bytes), checksum


_DEMO_TRACK_SPECS = (
    {
        "title": "Midnight Horizon",
        "artist": "Bridge Studio Ensemble",
        "album": "Hackday Demo Session",
        "bpm": 92.0,
        "key": "A",
        "scale": "minor",
        "minor": True,
        "roots": (57, 53, 60, 55),  # Am - F - C - G
        "style": BridgeStyle.AMBIENT,
        "energy": (0.45, 0.55),
        "duration_s": 24.0,
    },
    {
        "title": "Glass Shoreline",
        "artist": "Bridge Studio Ensemble",
        "album": "Hackday Demo Session",
        "bpm": 104.0,
        "key": "C",
        "scale": "major",
        "minor": False,
        "roots": (60, 55, 57, 53),  # C - G - Am - F
        "style": BridgeStyle.PIANO,
        "energy": (0.52, 0.70),
        "duration_s": 24.0,
    },
    {
        "title": "Neon Pulse",
        "artist": "Bridge Studio Ensemble",
        "album": "Hackday Demo Session",
        "bpm": 120.0,
        "key": "E",
        "scale": "minor",
        "minor": True,
        "roots": (64, 60, 62, 59),  # Em - C - D - Bm
        "style": BridgeStyle.ELECTRONIC,
        "energy": (0.72, 0.85),
        "duration_s": 24.0,
    },
    {
        "title": "Morning Ember",
        "artist": "Bridge Studio Ensemble",
        "album": "Hackday Demo Session",
        "bpm": 108.0,
        "key": "G",
        "scale": "major",
        "minor": False,
        "roots": (55, 62, 64, 60),  # G - D - Em - C
        "style": BridgeStyle.CINEMATIC,
        "energy": (0.68, 0.42),
        "duration_s": 24.0,
    },
)


def _create_artwork_svg_data_url(title: str, idx: int) -> str:
    palettes = (
        ("#1e1b4b", "#f43f5e"),
        ("#0f172a", "#06b6d4"),
        ("#18181b", "#8b5cf6"),
        ("#1f2937", "#f59e0b"),
    )
    bg, accent = palettes[idx % len(palettes)]
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 240">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{bg}"/><stop offset="100%" stop-color="{accent}"/>'
        f'</linearGradient></defs>'
        f'<rect width="240" height="240" rx="24" fill="url(#g)"/>'
        f'<circle cx="120" cy="112" r="54" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="6"/>'
        f'<text x="20" y="210" fill="white" font-family="sans-serif" font-size="16" font-weight="600">{title[:20]}</text>'
        f'</svg>'
    )
    from urllib.parse import quote

    return f"data:image/svg+xml;utf8,{quote(svg)}"


def ensure_demo_seeded(
    db: Session,
    settings: Settings | None = None,
    *,
    force_reset: bool = False,
) -> GuestDemoResponse:
    """Idempotently seed the 4-track Guest Demo playlist and pre-warm consecutive Bridges."""
    cfg = settings or get_settings()
    ensure_library_tables(db.get_bind())
    ensure_bridge_tables(db.get_bind())

    existing_demo = db.scalars(
        select(Playlist)
        .options(joinedload(Playlist.items).joinedload(PlaylistTrack.track).joinedload(Track.assets))
        .where(Playlist.is_demo.is_(True))
        .order_by(desc(Playlist.created_at))
        .limit(1)
    ).first()

    if existing_demo is not None and not force_reset and len(existing_demo.items) >= 4:
        tracks_out: list[TrackResponse] = []
        valid_files = True
        for item in sorted(existing_demo.items, key=lambda x: x.position):
            if not item.track.assets:
                valid_files = False
                break
            asset_path = resolve_storage_path(cfg.storage_root, item.track.assets[0].storage_path)
            if not asset_path.is_file():
                valid_files = False
                break
            tracks_out.append(track_to_response(item.track))

        if valid_files:
            pair_count = 0
            for idx in range(len(tracks_out)):
                a = tracks_out[idx]
                b = tracks_out[(idx + 1) % len(tracks_out)]
                ready = db.scalars(
                    select(BridgeAsset)
                    .where(
                        BridgeAsset.source_track_id == a.id,
                        BridgeAsset.target_track_id == b.id,
                    )
                    .limit(1)
                ).first()
                if ready is not None:
                    try:
                        if resolve_storage_path(cfg.storage_root, ready.storage_path).is_file():
                            pair_count += 1
                    except ValueError:
                        pass
            if pair_count >= len(tracks_out):
                return GuestDemoResponse(
                    playlist_id=existing_demo.id,
                    name=existing_demo.name,
                    tracks=tracks_out,
                    prewarmed_pairs=pair_count,
                )

    if existing_demo is not None:
        for item in existing_demo.items:
            db.delete(item.track)
        db.delete(existing_demo)
        db.commit()

    playlist = Playlist(
        name="Bridge Hackday Demo",
        description="Curated 4-track continuous demo playlist with pre-warmed Bridges.",
        is_demo=True,
    )
    db.add(playlist)
    db.flush()

    created_tracks: list[tuple[Track, TrackAsset, AudioAnalysisResult, BridgeStyle]] = []
    for idx, spec in enumerate(_DEMO_TRACK_SPECS):
        track = Track(
            title=str(spec["title"]),
            artist=str(spec["artist"]),
            album=str(spec["album"]),
            duration_ms=int(float(spec["duration_s"]) * 1000),
            artwork_url=_create_artwork_svg_data_url(str(spec["title"]), idx),
            source_type="demo",
            is_favorite=(idx == 0),
        )
        db.add(track)
        db.flush()

        asset_id = uuid.uuid4()
        rel_path = f"tracks/demo-{asset_id}.wav"
        abs_path = resolve_storage_path(cfg.storage_root, rel_path)
        file_size, checksum = _synthesize_musical_wav(
            abs_path,
            duration_seconds=float(spec["duration_s"]),
            bpm=float(spec["bpm"]),
            chord_roots=spec["roots"],  # type: ignore[arg-type]
            minor=bool(spec["minor"]),
            energy_curve=spec["energy"],  # type: ignore[arg-type]
        )

        asset = TrackAsset(
            id=asset_id,
            track_id=track.id,
            storage_path=rel_path,
            mime_type="audio/wav",
            file_size=file_size,
            checksum=checksum,
            sample_rate=44100,
            channels=2,
        )
        db.add(asset)
        db.flush()

        e0, e1 = spec["energy"]  # type: ignore[misc]
        mean_e = round((e0 + e1) / 2.0, 3)
        analysis_contract = AudioAnalysisResult(
            track_id=str(track.id),
            asset_version=checksum[:16],
            analyzer_version=ANALYZER_METADATA_V1,  # demo values come from the synthesis spec
            availability=AvailabilityStatus.AVAILABLE,
            bpm=float(spec["bpm"]),
            bpm_confidence=0.98,
            key=str(spec["key"]),
            scale=str(spec["scale"]),
            key_confidence=0.95,
            energy_profile=EnergyProfile(
                mean_energy=mean_e,
                intro_energy=float(e0),
                outro_energy=float(e1),
                curve=[
                    round(e0 + (e1 - e0) * (step / 7.0), 3)
                    for step in range(8)
                ],
            ),
            intro_segment=_build_segment_metadata_for_demo("intro", 0, 15000),
            outro_segment=_build_segment_metadata_for_demo("outro", 9000, 24000),
        )
        persist_analysis_result(db, track.id, analysis_contract)

        db.add(PlaylistTrack(playlist_id=playlist.id, track_id=track.id, position=idx))
        created_tracks.append((track, asset, analysis_contract, spec["style"]))  # type: ignore[arg-type]

    # Pre-warm consecutive transitions (including Repeat-All last->first)
    prewarmed = 0
    has_fluidsynth = bool(shutil.which("fluidsynth")) and cfg.soundfont_path.is_file()
    for idx in range(len(created_tracks)):
        src_track, _, src_analysis, src_style = created_tracks[idx]
        tgt_track, _, tgt_analysis, _ = created_tracks[(idx + 1) % len(created_tracks)]

        plan_payload = build_transition_plan(
            src_analysis,
            tgt_analysis,
            duration_seconds=12,
            style=src_style,
        )
        cache_hash = compute_plan_cache_hash(plan_payload)

        plan_row = TransitionPlan(
            source_track_id=src_track.id,
            target_track_id=tgt_track.id,
            source_asset_version=plan_payload.source_asset_version,
            target_asset_version=plan_payload.target_asset_version,
            duration_seconds=plan_payload.duration_seconds,
            style=plan_payload.style.value,
            energy_curve=plan_payload.energy_direction.value,
            instruments=plan_payload.instruments,
            plan_payload=plan_payload.model_dump(mode="json"),
            planner_version=plan_payload.planner_version,
        )
        db.add(plan_row)
        db.flush()

        bridge_asset_id = uuid.uuid4()
        if has_fluidsynth:
            rel_bridge = f"bridges/demo-{bridge_asset_id}.mp3"
            abs_bridge = resolve_storage_path(cfg.storage_root, rel_bridge)
            rendered = render_midi_fallback(plan_payload, abs_bridge, cfg.soundfont_path)
            mime_type = rendered.mime_type
            dur_s = rendered.duration_seconds
        else:
            rel_bridge = f"bridges/demo-{bridge_asset_id}.wav"
            abs_bridge = resolve_storage_path(cfg.storage_root, rel_bridge)
            is_minor = "minor" in plan_payload.bridge_scale.lower()
            e_curve = (
                (0.38, 0.78)
                if plan_payload.energy_direction == EnergyDirection.LOW_TO_HIGH
                else (0.76, 0.38)
                if plan_payload.energy_direction == EnergyDirection.HIGH_TO_LOW
                else (0.55, 0.58)
            )
            _synthesize_musical_wav(
                abs_bridge,
                duration_seconds=float(plan_payload.duration_seconds),
                bpm=float(plan_payload.bridge_bpm),
                chord_roots=(60, 55, 57, 60),
                minor=is_minor,
                energy_curve=e_curve,
            )
            mime_type = "audio/wav"
            dur_s = float(plan_payload.duration_seconds)

        job_id = uuid.uuid4()
        job = BridgeJob(
            id=job_id,
            transition_plan_id=plan_row.id,
            source_track_id=src_track.id,
            target_track_id=tgt_track.id,
            generation_parameters_hash=cache_hash,
            provider=GeneratorSource.FLUIDSYNTH_FALLBACK.value,
            generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK.value,
            status=BridgeJobStatus.COMPLETED.value,
            progress=100,
            cached=False,
        )
        db.add(job)
        db.flush()

        bridge_asset = BridgeAsset(
            id=bridge_asset_id,
            source_track_id=src_track.id,
            target_track_id=tgt_track.id,
            job_id=job.id,
            storage_path=rel_bridge,
            duration_seconds=dur_s,
            mime_type=mime_type,
            generator_source=GeneratorSource.FLUIDSYNTH_FALLBACK.value,
            generation_parameters_hash=cache_hash,
        )
        db.add(bridge_asset)
        db.flush()
        job.result_asset_id = bridge_asset.id
        prewarmed += 1

    db.commit()

    refreshed_tracks: list[TrackResponse] = [
        track_to_response(
            db.scalars(
                select(Track)
                .options(joinedload(Track.assets), joinedload(Track.analyses))
                .where(Track.id == item[0].id)
            ).first()
            or item[0]
        )
        for item in created_tracks
    ]

    return GuestDemoResponse(
        playlist_id=playlist.id,
        name=playlist.name,
        tracks=refreshed_tracks,
        prewarmed_pairs=prewarmed,
    )


def _build_segment_metadata_for_demo(
    segment_type: str,
    start_ms: int,
    end_ms: int,
) -> AudioSegmentMetadata:
    """Build AudioSegmentMetadata for demo tracks (no silence detection needed - pre-generated)."""
    return AudioSegmentMetadata(
        segment_type=segment_type,
        start_ms=start_ms,
        end_ms=end_ms,
        duration_ms=max(0, end_ms - start_ms),
        silence_trimmed=False,
    )
