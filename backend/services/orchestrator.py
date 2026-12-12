"""P1-C: Bridge job orchestration (SKIP LOCKED, cache reuse, stale invalidation, 3s fast-fail)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import desc, inspect, select
from sqlalchemy.orm import Session, joinedload

from backend.core.config import Settings, get_settings
from backend.models.bridge import BridgeAsset, BridgeJob, TransitionPlan
from backend.models.library import AudioAnalysis, TrackAsset
from backend.schemas.bridge import (
    BridgeAssetResponse,
    BridgeJobCreateRequest,
    BridgeJobResponse,
    BridgeJobStatus,
)
from backend.services.storage import resolve_storage_path, sign_asset_download_url
from engine.contracts import (
    AudioAnalysisResult,
    AudioSegmentMetadata,
    AvailabilityStatus,
    BridgeStyle,
    EnergyDirection,
    EnergyProfile,
    GeneratorSource,
    TransitionPlanPayload,
    compute_bridge_cache_key,
)
from engine.midi_fallback import render_midi_fallback
from engine.planner import build_transition_plan

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def asset_to_response(asset: BridgeAsset, *, cached: bool = False) -> BridgeAssetResponse:
    """Convert ORM BridgeAsset to frozen BridgeAssetResponse schema."""
    return BridgeAssetResponse(
        id=asset.id,
        source_track_id=asset.source_track_id,
        target_track_id=asset.target_track_id,
        job_id=asset.job_id,
        duration_seconds=asset.duration_seconds,
        mime_type=asset.mime_type,
        generator_source=GeneratorSource(asset.generator_source),
        generation_parameters_hash=asset.generation_parameters_hash,
        audio_url=f"/api/v1/bridge/assets/{asset.id}",
        cached=cached,
        created_at=asset.created_at,
    )


def job_to_response(job: BridgeJob) -> BridgeJobResponse:
    """Convert ORM BridgeJob to frozen BridgeJobResponse schema."""
    plan_payload: TransitionPlanPayload | None = None
    if job.transition_plan is not None and job.transition_plan.plan_payload:
        plan_payload = TransitionPlanPayload.model_validate(job.transition_plan.plan_payload)

    result_asset: BridgeAssetResponse | None = None
    if job.result_asset is not None:
        result_asset = asset_to_response(job.result_asset, cached=job.cached)

    generator_source = (
        GeneratorSource(job.generator_source) if job.generator_source else None
    )

    return BridgeJobResponse(
        id=job.id,
        transition_plan_id=job.transition_plan_id,
        source_track_id=job.source_track_id,
        target_track_id=job.target_track_id,
        status=BridgeJobStatus(job.status),
        progress=job.progress,
        provider=job.provider,
        generator_source=generator_source,
        cached=job.cached,
        error_code=job.error_code,
        error_message=job.error_message,
        plan=plan_payload,
        result_asset=result_asset,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _lookup_track_analysis(
    db: Session,
    track_id: uuid.UUID,
    settings: Settings,
) -> tuple[AudioAnalysisResult | None, str | None]:
    """Safely inspect P1-A tables if present and load latest analysis + signed segment ref."""
    bind = db.get_bind()
    inspector = inspect(bind)
    analysis_result: AudioAnalysisResult | None = None
    signed_ref: str | None = None
    asset_version = "v1"

    if inspector.has_table("track_assets"):
        asset_row = db.scalars(
            select(TrackAsset)
            .where(TrackAsset.track_id == track_id)
            .order_by(desc(TrackAsset.created_at))
            .limit(1)
        ).first()
        if asset_row is not None:
            if asset_row.checksum:
                asset_version = asset_row.checksum[:16]
            signed_ref, _ = sign_asset_download_url(asset_row.id, settings)

    if inspector.has_table("audio_analyses"):
        row = db.scalars(
            select(AudioAnalysis)
            .where(AudioAnalysis.track_id == track_id)
            .order_by(desc(AudioAnalysis.created_at))
            .limit(1)
        ).first()
        if row is not None:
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
            analysis_result = AudioAnalysisResult(
                track_id=str(track_id),
                asset_version=row.asset_version or asset_version,
                analyzer_version=row.analyzer_version or "librosa-v1",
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

    return analysis_result, signed_ref


def build_or_fallback_transition_plan(
    db: Session,
    request: BridgeJobCreateRequest,
    settings: Settings | None = None,
) -> TransitionPlanPayload:
    """Resolve Song A/B analyses when available and build a deterministic TransitionPlanPayload."""
    cfg = settings or get_settings()
    song_a_analysis, source_ref = _lookup_track_analysis(db, request.source_track_id, cfg)
    song_b_analysis, target_ref = _lookup_track_analysis(db, request.target_track_id, cfg)

    a_model = song_a_analysis or AudioAnalysisResult(
        track_id=str(request.source_track_id),
        asset_version="v1",
        availability=AvailabilityStatus.UNAVAILABLE,
    )
    b_model = song_b_analysis or AudioAnalysisResult(
        track_id=str(request.target_track_id),
        asset_version="v1",
        availability=AvailabilityStatus.UNAVAILABLE,
    )

    try:
        plan = build_transition_plan(
            song_a=a_model,
            song_b=b_model,
            duration_seconds=request.duration_seconds,
            style=request.style,
            energy_direction=request.energy_direction,
            instruments=request.instruments,
        )
        if source_ref and not plan.source_segment_ref:
            plan.source_segment_ref = source_ref
        if target_ref and not plan.target_segment_ref:
            plan.target_segment_ref = target_ref
        return plan
    except NotImplementedError:
        pass

    # Deterministic standalone planner fallback while P1-A engine/planner.py is still stubbed.
    bpms = [v for v in (a_model.bpm, b_model.bpm) if v is not None and v > 0]
    bridge_bpm = round(sum(bpms) / len(bpms), 2) if bpms else 120.0

    energy_dir = request.energy_direction
    if energy_dir is None:
        a_outro = a_model.energy_profile.outro_energy if a_model.energy_profile else None
        b_intro = b_model.energy_profile.intro_energy if b_model.energy_profile else None
        if a_outro is not None and b_intro is not None:
            delta = b_intro - a_outro
            if delta > 0.12:
                energy_dir = EnergyDirection.LOW_TO_HIGH
            elif delta < -0.12:
                energy_dir = EnergyDirection.HIGH_TO_LOW
            else:
                energy_dir = EnergyDirection.STABLE
        else:
            energy_dir = EnergyDirection.STABLE

    bridge_key = b_model.key or a_model.key or "C"
    bridge_scale = b_model.scale or a_model.scale or "major"
    instruments = request.instruments or ["piano", "pad"]
    prompt = (
        f"Instrumental {request.style.value} bridge at {bridge_bpm} BPM in {bridge_key} {bridge_scale}, "
        f"{energy_dir.value.replace('_', ' ')} energy, using {', '.join(instruments)}, "
        f"{request.duration_seconds} seconds, seamless transition without vocals."
    )

    return TransitionPlanPayload(
        source_track_id=str(request.source_track_id),
        target_track_id=str(request.target_track_id),
        source_asset_version=a_model.asset_version,
        target_asset_version=b_model.asset_version,
        source_segment_ref=source_ref,
        target_segment_ref=target_ref,
        source_bpm=a_model.bpm,
        target_bpm=b_model.bpm,
        bridge_bpm=bridge_bpm,
        source_key=a_model.key,
        target_key=b_model.key,
        bridge_key=bridge_key,
        bridge_scale=bridge_scale,
        energy_direction=energy_dir,
        duration_seconds=request.duration_seconds,
        style=request.style,
        instruments=instruments,
        prompt=prompt,
        generation_parameters={
            "duration_seconds": request.duration_seconds,
            "style": request.style.value,
            "energy_direction": energy_dir.value,
            "instruments": sorted(instruments),
        },
        planner_version="planner-v1",
    )


def compute_plan_cache_hash(plan: TransitionPlanPayload) -> str:
    """Compute canonical cache key from a TransitionPlanPayload."""
    return compute_bridge_cache_key(
        source_track_id=plan.source_track_id,
        target_track_id=plan.target_track_id,
        source_asset_version=plan.source_asset_version,
        target_asset_version=plan.target_asset_version,
        duration_seconds=plan.duration_seconds,
        style=plan.style.value,
        energy_direction=plan.energy_direction.value,
        instruments=plan.instruments,
        planner_version=plan.planner_version,
    )


def find_valid_cached_asset(
    db: Session,
    source_track_id: uuid.UUID,
    target_track_id: uuid.UUID,
    cache_hash: str,
    storage_root: Path,
) -> BridgeAsset | None:
    """Find newest cached BridgeAsset matching exact pair/hash whose file still exists on disk."""
    stmt = (
        select(BridgeAsset)
        .where(
            BridgeAsset.source_track_id == source_track_id,
            BridgeAsset.target_track_id == target_track_id,
            BridgeAsset.generation_parameters_hash == cache_hash,
        )
        .order_by(desc(BridgeAsset.created_at))
    )
    candidates = db.scalars(stmt).all()
    # Prefer hosted_ai over fluidsynth_fallback when both exist for the same hash.
    prioritized = sorted(
        candidates,
        key=lambda item: (0 if item.generator_source == GeneratorSource.HOSTED_AI.value else 1),
    )
    for asset in prioritized:
        try:
            full_path = resolve_storage_path(storage_root, asset.storage_path)
        except ValueError:
            continue
        if full_path.is_file() and full_path.stat().st_size > 0:
            return asset
    return None


def find_active_matching_job(
    db: Session,
    source_track_id: uuid.UUID,
    target_track_id: uuid.UUID,
    cache_hash: str,
) -> BridgeJob | None:
    """Return an existing queued/processing job for the exact same pair and parameters."""
    stmt = (
        select(BridgeJob)
        .options(
            joinedload(BridgeJob.transition_plan),
            joinedload(BridgeJob.result_asset),
        )
        .where(
            BridgeJob.source_track_id == source_track_id,
            BridgeJob.target_track_id == target_track_id,
            BridgeJob.generation_parameters_hash == cache_hash,
            BridgeJob.status.in_([BridgeJobStatus.QUEUED.value, BridgeJobStatus.PROCESSING.value]),
        )
        .order_by(desc(BridgeJob.created_at))
        .limit(1)
    )
    return db.scalars(stmt).first()


def invalidate_stale_jobs(
    db: Session,
    source_track_id: uuid.UUID,
    active_target_track_id: uuid.UUID | None = None,
    *,
    exclude_job_id: uuid.UUID | None = None,
    cancel_same_target: bool = True,
) -> list[BridgeJob]:
    """Cancel obsolete queued/processing jobs for `source_track_id` (Latest Target Wins)."""
    stmt = select(BridgeJob).where(
        BridgeJob.source_track_id == source_track_id,
        BridgeJob.status.in_([BridgeJobStatus.QUEUED.value, BridgeJobStatus.PROCESSING.value]),
    )
    if exclude_job_id is not None:
        stmt = stmt.where(BridgeJob.id != exclude_job_id)

    if not cancel_same_target and active_target_track_id is not None:
        stmt = stmt.where(BridgeJob.target_track_id != active_target_track_id)

    stale_jobs = list(db.scalars(stmt).all())
    now = _utcnow()
    for stale in stale_jobs:
        stale.status = BridgeJobStatus.CANCELLED.value
        stale.error_code = "superseded_by_newer_target"
        stale.error_message = "Job cancelled because queue target or generation request changed."
        stale.updated_at = now
    return stale_jobs


def _persist_transition_plan(
    db: Session,
    request: BridgeJobCreateRequest,
    plan_payload: TransitionPlanPayload,
) -> TransitionPlan:
    plan_row = TransitionPlan(
        source_track_id=request.source_track_id,
        target_track_id=request.target_track_id,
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
    return plan_row


def create_or_reuse_bridge_job(
    db: Session,
    request: BridgeJobCreateRequest,
    settings: Settings | None = None,
) -> tuple[BridgeJob, bool]:
    """Create a BridgeJob (reusing valid cache or identical in-flight job unless `force_regenerate`).

    Returns `(job, should_dispatch_async)`.
    """
    cfg = settings or get_settings()
    plan_payload = build_or_fallback_transition_plan(db, request, cfg)
    cache_hash = compute_plan_cache_hash(plan_payload)

    if not request.force_regenerate:
        # Cancel jobs aimed at any outdated next track first (Latest Target Wins).
        invalidate_stale_jobs(
            db,
            source_track_id=request.source_track_id,
            active_target_track_id=request.target_track_id,
            cancel_same_target=False,
        )

        # Avoid duplicate generation if an identical job is already queued/processing.
        existing_active = find_active_matching_job(
            db,
            source_track_id=request.source_track_id,
            target_track_id=request.target_track_id,
            cache_hash=cache_hash,
        )
        if existing_active is not None:
            db.commit()
            return existing_active, False

        cached_asset = find_valid_cached_asset(
            db,
            source_track_id=request.source_track_id,
            target_track_id=request.target_track_id,
            cache_hash=cache_hash,
            storage_root=cfg.storage_root,
        )
        if cached_asset is not None:
            # Cancel any remaining queued/processing jobs for this source track before returning cache.
            invalidate_stale_jobs(
                db,
                source_track_id=request.source_track_id,
                active_target_track_id=request.target_track_id,
                cancel_same_target=True,
            )
            plan_row = _persist_transition_plan(db, request, plan_payload)
            job = BridgeJob(
                transition_plan_id=plan_row.id,
                source_track_id=request.source_track_id,
                target_track_id=request.target_track_id,
                generation_parameters_hash=cache_hash,
                provider=cached_asset.generator_source,
                generator_source=cached_asset.generator_source,
                status=BridgeJobStatus.COMPLETED.value,
                progress=100,
                cached=True,
                result_asset_id=cached_asset.id,
            )
            db.add(job)
            db.commit()
            return get_job_with_relations(db, job.id) or job, False

    # Force regenerate or cache miss: invalidate all existing active jobs for this source track.
    invalidate_stale_jobs(
        db,
        source_track_id=request.source_track_id,
        active_target_track_id=request.target_track_id,
        cancel_same_target=True,
    )
    plan_row = _persist_transition_plan(db, request, plan_payload)

    job = BridgeJob(
        transition_plan_id=plan_row.id,
        source_track_id=request.source_track_id,
        target_track_id=request.target_track_id,
        generation_parameters_hash=cache_hash,
        provider=cfg.ai_provider if cfg.ai_provider_api_key.strip() else GeneratorSource.FLUIDSYNTH_FALLBACK.value,
        status=BridgeJobStatus.QUEUED.value,
        progress=0,
        cached=False,
    )
    db.add(job)
    db.commit()
    return get_job_with_relations(db, job.id) or job, True


def get_job_with_relations(db: Session, job_id: uuid.UUID) -> BridgeJob | None:
    """Load BridgeJob with eager transition_plan and result_asset relationships."""
    stmt = (
        select(BridgeJob)
        .options(
            joinedload(BridgeJob.transition_plan),
            joinedload(BridgeJob.result_asset),
        )
        .where(BridgeJob.id == job_id)
    )
    return db.scalars(stmt).first()


def claim_next_bridge_job(
    db: Session,
    *,
    worker_id: str = "vps1-orchestrator",
    job_id: uuid.UUID | None = None,
) -> BridgeJob | None:
    """Atomically claim a queued job using PostgreSQL `FOR UPDATE SKIP LOCKED`."""
    stmt = (
        select(BridgeJob)
        .where(BridgeJob.status == BridgeJobStatus.QUEUED.value)
        .order_by(BridgeJob.created_at.asc())
        .limit(1)
    )
    if job_id is not None:
        stmt = stmt.where(BridgeJob.id == job_id)

    dialect_name = db.get_bind().dialect.name
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = db.scalars(stmt).first()
    if job is None:
        return None

    now = _utcnow()
    job.status = BridgeJobStatus.PROCESSING.value
    job.claimed_by = worker_id
    job.claimed_at = now
    job.progress = max(job.progress, 15)
    job.updated_at = now
    db.commit()
    return get_job_with_relations(db, job.id)


def cancel_bridge_job(db: Session, job_id: uuid.UUID) -> BridgeJob | None:
    """Cancel a queued or processing BridgeJob."""
    job = get_job_with_relations(db, job_id)
    if job is None:
        return None

    if job.status in {BridgeJobStatus.QUEUED.value, BridgeJobStatus.PROCESSING.value}:
        job.status = BridgeJobStatus.CANCELLED.value
        job.error_code = "cancelled_by_user"
        job.error_message = "Job cancelled before completion."
        job.updated_at = _utcnow()
        db.commit()
        return get_job_with_relations(db, job_id)

    return job


async def probe_worker_health(
    worker_base_url: str,
    timeout_seconds: float = 3.0,
) -> bool:
    """Probe VPS 2 `/health` with strict timeout (default 3 seconds fast-fail)."""
    url = f"{worker_base_url.rstrip('/')}/health"
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return False
            data = resp.json()
            return data.get("status") == "ok"
    except (httpx.HTTPError, ValueError):
        return False


async def _try_dispatch_to_worker(
    job: BridgeJob,
    plan_payload: TransitionPlanPayload,
    settings: Settings,
) -> bool:
    """Attempt to dispatch job to VPS 2 worker if healthy & configured.

    Returns True only when VPS 2 explicitly accepts async execution; otherwise returns False
    so orchestrator falls back immediately to local FluidSynth on VPS 1.
    """
    if not settings.ai_provider_api_key.strip():
        return False

    worker_healthy = await probe_worker_health(
        settings.worker_base_url,
        timeout_seconds=settings.worker_health_timeout_seconds,
    )
    if not worker_healthy:
        logger.info("VPS 2 worker unavailable or timed out (>%.1fs); routing job %s to MIDI fallback.", settings.worker_health_timeout_seconds, job.id)
        return False

    trigger_url = f"{settings.worker_base_url.rstrip('/')}/jobs/run"
    callback_url = f"{settings.api_public_url.rstrip('/')}/api/v1/internal/bridges/upload"
    payload = {
        "job_id": str(job.id),
        "plan": plan_payload.model_dump(mode="json"),
        "upload_url": callback_url,
        "source_segment_url": plan_payload.source_segment_ref,
        "target_segment_url": plan_payload.target_segment_ref,
    }
    try:
        async with httpx.AsyncClient(timeout=max(5.0, settings.worker_health_timeout_seconds * 2)) as client:
            resp = await client.post(
                trigger_url,
                json=payload,
                headers={"X-Worker-Secret": settings.worker_secret},
            )
            if resp.status_code in (200, 202):
                return True
            logger.warning(
                "Worker rejected job %s with HTTP %s; falling back to local FluidSynth.",
                job.id,
                resp.status_code,
            )
            return False
    except httpx.HTTPError as exc:
        logger.warning("Worker dispatch error for job %s (%s); falling back to local FluidSynth.", job.id, exc)
        return False


def complete_job_with_local_asset(
    db: Session,
    *,
    job_id: uuid.UUID,
    asset_id: uuid.UUID,
    relative_path: str,
    duration_seconds: float,
    mime_type: str,
    generator_source: GeneratorSource,
    storage_root: Path,
) -> BridgeJob | None:
    """Persist BridgeAsset and mark job completed only if job was not cancelled/expired."""
    stmt = select(BridgeJob).where(BridgeJob.id == job_id)
    if db.get_bind().dialect.name == "postgresql":
        stmt = stmt.with_for_update()

    job = db.scalars(stmt).first()
    if job is None:
        return None

    # Stale-result protection: never attach output to a cancelled or expired job.
    if job.status in {BridgeJobStatus.CANCELLED.value, BridgeJobStatus.EXPIRED.value}:
        try:
            stale_file = resolve_storage_path(storage_root, relative_path)
            if stale_file.is_file():
                stale_file.unlink(missing_ok=True)
        except Exception:
            pass
        return job

    asset = BridgeAsset(
        id=asset_id,
        source_track_id=job.source_track_id,
        target_track_id=job.target_track_id,
        job_id=job.id,
        storage_path=relative_path,
        duration_seconds=duration_seconds,
        mime_type=mime_type,
        generator_source=generator_source.value,
        generation_parameters_hash=job.generation_parameters_hash,
    )
    db.add(asset)
    db.flush()

    job.status = BridgeJobStatus.COMPLETED.value
    job.progress = 100
    job.provider = generator_source.value
    job.generator_source = generator_source.value
    job.result_asset_id = asset.id
    job.error_code = None
    job.error_message = None
    job.updated_at = _utcnow()
    db.commit()
    return get_job_with_relations(db, job.id)


async def _execute_local_midi_fallback(
    job_id: uuid.UUID,
    plan_payload: TransitionPlanPayload,
    session_factory: Any,
    cfg: Settings,
) -> None:
    """Render MIDI/FluidSynth fallback locally on VPS 1 and record completed asset."""
    asset_id = uuid.uuid4()
    relative_path = f"bridges/{asset_id}.mp3"
    output_path = resolve_storage_path(cfg.storage_root, relative_path)

    try:
        rendered = await asyncio.to_thread(
            render_midi_fallback,
            plan_payload,
            output_path,
            cfg.soundfont_path,
        )
    except Exception as exc:
        logger.exception("Local MIDI fallback failed for job %s", job_id)
        output_path.unlink(missing_ok=True)
        with session_factory() as db:
            job = db.get(BridgeJob, job_id)
            if job and job.status not in {
                BridgeJobStatus.CANCELLED.value,
                BridgeJobStatus.EXPIRED.value,
                BridgeJobStatus.COMPLETED.value,
            }:
                job.status = BridgeJobStatus.FAILED.value
                job.provider = GeneratorSource.FLUIDSYNTH_FALLBACK.value
                job.generator_source = GeneratorSource.FLUIDSYNTH_FALLBACK.value
                job.error_code = "midi_fallback_failed"
                job.error_message = str(exc)[:500]
                job.updated_at = _utcnow()
                db.commit()
        return

    with session_factory() as db:
        complete_job_with_local_asset(
            db,
            job_id=job_id,
            asset_id=asset_id,
            relative_path=relative_path,
            duration_seconds=rendered.duration_seconds,
            mime_type=rendered.mime_type,
            generator_source=rendered.generator_source,
            storage_root=cfg.storage_root,
        )


async def dispatch_bridge_job(
    job_id: uuid.UUID,
    session_factory: Any,
    settings: Settings | None = None,
    *,
    worker_completion_timeout_seconds: float | None = None,
    poll_interval_seconds: float = 1.5,
) -> None:
    """Claim a queued BridgeJob, probe VPS 2 (3s fast-fail), or render MIDI fallback on VPS 1."""
    cfg = settings or get_settings()

    with session_factory() as db:
        claimed = claim_next_bridge_job(db, job_id=job_id)
        if claimed is None or claimed.transition_plan is None:
            return
        plan_payload = TransitionPlanPayload.model_validate(claimed.transition_plan.plan_payload)
        job_snapshot = claimed

    accepted_by_worker = await _try_dispatch_to_worker(job_snapshot, plan_payload, cfg)
    if accepted_by_worker:
        with session_factory() as db:
            job = db.get(BridgeJob, job_id)
            if job and job.status == BridgeJobStatus.PROCESSING.value:
                job.provider = cfg.ai_provider
                job.progress = 45
                job.updated_at = _utcnow()
                db.commit()

        # Watchdog: ensure playback is never stranded if VPS 2 fails asynchronously after 202.
        max_wait = (
            worker_completion_timeout_seconds
            if worker_completion_timeout_seconds is not None
            else max(15.0, float(cfg.ai_provider_timeout_seconds) + 5.0)
        )
        deadline = asyncio.get_running_loop().time() + max_wait
        while asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(poll_interval_seconds)
            with session_factory() as db:
                current = db.get(BridgeJob, job_id)
                if current is None or current.status in {
                    BridgeJobStatus.COMPLETED.value,
                    BridgeJobStatus.CANCELLED.value,
                    BridgeJobStatus.EXPIRED.value,
                }:
                    return
                if current.status == BridgeJobStatus.FAILED.value:
                    break

        logger.warning(
            "Worker job %s did not upload within %.1fs; activating MIDI fallback.",
            job_id,
            max_wait,
        )
        await _execute_local_midi_fallback(job_id, plan_payload, session_factory, cfg)
        return

    # Fast-fail fallback to deterministic MIDI + FluidSynth on VPS 1.
    await _execute_local_midi_fallback(job_id, plan_payload, session_factory, cfg)
