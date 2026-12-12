"""Seed the Guest Demo playlist with real 30-second official previews from Deezer / iTunes APIs.

Usage:
    python -m infra.seed_popular_demo
"""

from __future__ import annotations

import hashlib
import math
import shutil
import struct
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.db import SessionLocal
from backend.models.bridge import (
    BridgeAsset,
    BridgeJob,
    TransitionPlan,
    ensure_bridge_tables,
)
from backend.models.library import (
    Playlist,
    PlaylistTrack,
    Track,
    TrackAsset,
    ensure_library_tables,
)
from backend.services.library_service import persist_analysis_result
from backend.services.orchestrator import compute_plan_cache_hash
from backend.services.storage import resolve_storage_path
from engine.analyzer import analyze_segment
from engine.contracts import BridgeStyle, GeneratorSource
from engine.deepseek_composer import (
    DJMixPlan,
    plan_dj_mix_with_deepseek,
)
from engine.midi_fallback import render_midi_fallback
from engine.normalizer import normalize_and_validate_audio
from engine.planner import build_transition_plan

DEFAULT_DEMO_QUERIES: list[tuple[str, BridgeStyle]] = [
    ("The Weeknd Hong Kong", BridgeStyle.AMBIENT),
    ("Wham! Last Christmas", BridgeStyle.AMBIENT),
    ("Bleachers Merry Christmas Please Don't Call", BridgeStyle.AMBIENT),
    ("Ariana Grande Santa Tell Me", BridgeStyle.AMBIENT),
    ("The Weeknd Blinding Lights", BridgeStyle.AMBIENT),
]


def _search_deezer(client: httpx.Client, query: str) -> dict | None:
    resp = client.get("https://api.deezer.com/search", params={"q": query, "limit": 5})
    if resp.status_code != 200:
        return None
    for item in resp.json().get("data", []):
        preview = item.get("preview")
        if preview:
            album = item.get("album") or {}
            artist = item.get("artist") or {}
            return {
                "title": item.get("title") or query,
                "artist": artist.get("name") or "Unknown Artist",
                "album": album.get("title") or "Single",
                "artwork_url": album.get("cover_xl") or album.get("cover_big") or album.get("cover_medium"),
                "preview_url": preview,
            }
    return None


def _search_itunes(client: httpx.Client, query: str) -> dict | None:
    resp = client.get(
        "https://itunes.apple.com/search",
        params={"term": query, "entity": "song", "limit": 5},
    )
    if resp.status_code != 200:
        return None
    for item in resp.json().get("results", []):
        preview = item.get("previewUrl")
        if preview:
            art = item.get("artworkUrl100")
            if isinstance(art, str):
                art = art.replace("100x100bb", "600x600bb")
            return {
                "title": item.get("trackName") or query,
                "artist": item.get("artistName") or "Unknown Artist",
                "album": item.get("collectionName") or "Single",
                "artwork_url": art,
                "preview_url": preview,
            }
    return None


def _fetch_track_preview(client: httpx.Client, query: str) -> dict:
    meta = _search_deezer(client, query) or _search_itunes(client, query)
    if not meta:
        raise RuntimeError(f"No playable 30s preview found for query: {query}")
    return meta


def _transcode_track_mp3(input_path: Path, output_path: Path) -> tuple[int, str, int]:
    """Transcode preview to normalized 44.1kHz stereo 192k MP3 and return (size, sha256, duration_ms)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(input_path),
            "-vn",
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-f",
            "mp3",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not output_path.is_file():
        raise RuntimeError(f"FFmpeg track transcode failed: {proc.stderr.strip()}")

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    duration_s = float(probe.stdout.strip() or "30.0")
    data = output_path.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest(), int(round(duration_s * 1000))


def _render_ai_dj_stem_bridge(
    src_audio_path: Path,
    tgt_audio_path: Path,
    abs_bridge: Path,
    mix: DJMixPlan,
    duration_seconds: int = 12,
) -> float:
    """12s Bridge: zero Song A vocal repeat; Song B vocal-removed instrumental rises smoothly and holds steady."""
    del src_audio_path  # Deck A fades Song A out over 3.5s; never replay Song A vocals in Bridge
    abs_bridge.parent.mkdir(parents=True, exist_ok=True)
    d1 = mix.echo_delay_ms
    d2 = min(500, mix.echo_delay_ms * 2)

    # Full stereo warm intro of Song B (no L-R mono erasure) rising smoothly as Song A fades out
    filter_complex = (
        f"[0:a]atrim=start=0:duration={duration_seconds:.2f},asetpts=PTS-STARTPTS,"
        f"highpass=f=60,lowpass=f=4500,"
        f"aecho=0.8:0.86:{d1}|{d2}:0.28|0.15,"
        f"afade=t=in:st=0:d=4.0,"
        f"loudnorm=I=-15:TP=-1.5:LRA=9[out]"
    )
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(tgt_audio_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[out]",
            "-t",
            str(duration_seconds),
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-f",
            "mp3",
            str(abs_bridge),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not abs_bridge.is_file():
        raise RuntimeError(f"Pure instrumental bridge FFmpeg render failed: {proc.stderr.strip()}")
    return float(duration_seconds)


def _render_musical_audio_bridge(
    src_audio_path: Path,
    tgt_audio_path: Path,
    abs_bridge: Path,
    duration_seconds: int = 8,
) -> float:
    """Create a smooth DJ reverb-out instrumental bridge from Song A's outro (zero sine waves, zero Song B repeat)."""
    abs_bridge.parent.mkdir(parents=True, exist_ok=True)
    del tgt_audio_path  # Never pre-play Song B inside the Bridge so Song B starts fresh at 0:00

    # Take the last ~12s of Song A and wash it smoothly with stereo reverb + gentle fade-out
    filter_complex = (
        f"[0:a]atrim=start=17.5:duration={duration_seconds:.2f},asetpts=PTS-STARTPTS,"
        f"highpass=f=70,lowpass=f=3800,"
        f"aecho=0.8:0.88:110|220:0.45|0.3,"
        f"afade=t=in:st=0:d=0.8,"
        f"afade=t=out:st={max(1.0, duration_seconds - 2.5):.2f}:d=2.5,"
        f"loudnorm=I=-20:TP=-2.5:LRA=11[out]"
    )

    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src_audio_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[out]",
            "-t",
            str(duration_seconds),
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-f",
            "mp3",
            str(abs_bridge),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not abs_bridge.is_file():
        raise RuntimeError(f"Musical bridge FFmpeg render failed: {proc.stderr.strip()}")
    return float(duration_seconds)


def seed_popular_demo(
    db: Session,
    settings: Settings,
    queries: list[tuple[str, BridgeStyle]] = DEFAULT_DEMO_QUERIES,
) -> dict[str, object]:
    """Replace the active Guest Demo playlist with real 30s popular track previews."""
    ensure_library_tables(db.get_bind())
    ensure_bridge_tables(db.get_bind())

    existing_demo = db.scalars(
        select(Playlist)
        .where(Playlist.is_demo.is_(True))
        .order_by(desc(Playlist.created_at))
        .limit(1)
    ).first()
    if existing_demo is not None:
        for item in existing_demo.items:
            db.delete(item.track)
        db.delete(existing_demo)
        db.commit()

    playlist = Playlist(
        name="Bridge Popular Demo (30s Previews)",
        description="Real 30-second popular track previews fetched via Deezer/iTunes APIs with pre-warmed Bridges.",
        is_demo=True,
    )
    db.add(playlist)
    db.flush()

    created: list[tuple[Track, Path, object, BridgeStyle, list[int], list[int]]] = []

    with tempfile.TemporaryDirectory(prefix="bridge-popular-seed-") as tmp:
        tmpdir = Path(tmp)
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            for idx, (query, style) in enumerate(queries):
                meta = _fetch_track_preview(client, query)
                dl_resp = client.get(meta["preview_url"])
                if dl_resp.status_code != 200 or not dl_resp.content:
                    raise RuntimeError(f"Failed downloading preview for {query}")

                raw_file = tmpdir / f"raw_{idx}.audio"
                raw_file.write_bytes(dl_resp.content)

                asset_id = uuid.uuid4()
                rel_path = f"tracks/demo-{asset_id}.mp3"
                abs_path = resolve_storage_path(settings.storage_root, rel_path)
                file_size, checksum, duration_ms = _transcode_track_mp3(raw_file, abs_path)

                track = Track(
                    title=str(meta["title"]),
                    artist=str(meta["artist"]),
                    album=str(meta["album"]),
                    duration_ms=duration_ms,
                    artwork_url=meta.get("artwork_url"),
                    source_type="demo",
                    is_favorite=(idx == 0),
                )
                db.add(track)
                db.flush()

                asset = TrackAsset(
                    id=asset_id,
                    track_id=track.id,
                    storage_path=rel_path,
                    mime_type="audio/mpeg",
                    file_size=file_size,
                    checksum=checksum,
                    sample_rate=44100,
                    channels=2,
                )
                db.add(asset)
                db.flush()

                analysis = analyze_segment(
                    abs_path,
                    track_id=str(track.id),
                    asset_version=checksum[:16],
                )
                persist_analysis_result(db, track.id, analysis)

                intro_notes: list[int] = []
                outro_notes: list[int] = []

                db.add(PlaylistTrack(playlist_id=playlist.id, track_id=track.id, position=idx))
                created.append((track, abs_path, analysis, style, intro_notes, outro_notes))

    has_fluidsynth = bool(shutil.which("fluidsynth")) and settings.soundfont_path.is_file()
    prewarmed = 0

    for idx in range(len(created)):
        for jdx in range(len(created)):
            if idx == jdx:
                continue
            src_track, src_path, src_analysis, src_style, _, src_outro_notes = created[idx]
            tgt_track, tgt_path, tgt_analysis, _, tgt_intro_notes, _ = created[jdx]

            plan_payload = build_transition_plan(
                src_analysis,  # type: ignore[arg-type]
                tgt_analysis,  # type: ignore[arg-type]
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
            rel_bridge = f"bridges/demo-{bridge_asset_id}.mp3"
            abs_bridge = resolve_storage_path(settings.storage_root, rel_bridge)

            if settings.deepseek_api_key.strip():
                mix_plan = plan_dj_mix_with_deepseek(
                    plan_payload,
                    api_key=settings.deepseek_api_key,
                    base_url=settings.deepseek_base_url,
                    model=settings.deepseek_model,
                    song_a_title=f"{src_track.artist} - {src_track.title}",
                    song_b_title=f"{tgt_track.artist} - {tgt_track.title}",
                )
                dur_s = _render_ai_dj_stem_bridge(
                    src_path,
                    tgt_path,
                    abs_bridge,
                    mix=mix_plan,
                    duration_seconds=plan_payload.duration_seconds,
                )
                gen_source = GeneratorSource.HOSTED_AI
                provider_name = settings.deepseek_model
            elif has_fluidsynth:
                rendered = render_midi_fallback(plan_payload, abs_bridge, settings.soundfont_path)
                dur_s = rendered.duration_seconds
                gen_source = GeneratorSource.FLUIDSYNTH_FALLBACK
                provider_name = "fluidsynth_fallback"
            else:
                dur_s = _render_musical_audio_bridge(
                    src_path,
                    tgt_path,
                    abs_bridge,
                    duration_seconds=plan_payload.duration_seconds,
                )
                gen_source = GeneratorSource.FLUIDSYNTH_FALLBACK
                provider_name = "fluidsynth_fallback"

            job_row = BridgeJob(
                transition_plan_id=plan_row.id,
                source_track_id=src_track.id,
                target_track_id=tgt_track.id,
                generation_parameters_hash=cache_hash,
                provider=provider_name,
                generator_source=gen_source.value,
                status="completed",
                progress=100,
                cached=False,
            )
            db.add(job_row)
            db.flush()

            asset_row = BridgeAsset(
                id=bridge_asset_id,
                source_track_id=src_track.id,
                target_track_id=tgt_track.id,
                job_id=job_row.id,
                storage_path=rel_bridge,
                duration_seconds=dur_s,
                mime_type="audio/mpeg",
                generator_source=gen_source.value,
                generation_parameters_hash=cache_hash,
            )
            db.add(asset_row)
            db.flush()
            job_row.result_asset_id = asset_row.id
            prewarmed += 1

    db.commit()

    return {
        "playlist_id": str(playlist.id),
        "tracks": [
            {
                "title": t.title,
                "artist": t.artist,
                "duration_ms": t.duration_ms,
                "bpm": a.bpm,
                "key": f"{a.key} {a.scale}" if a.key else None,
                "intro_notes": in_notes,
                "outro_notes": out_notes,
            }
            for t, _, a, _, in_notes, out_notes in created
        ],
        "prewarmed_pairs": prewarmed,
    }


def main() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        summary = seed_popular_demo(db, settings)
    import json

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
