"""Batch importer for pre-warmed ACE-Step / Colab Bridge audio assets.

Usage:
    python -m infra.import_colab_cache --manifest colab_bridges.json

Manifest JSON format (list of entries):
[
  {
    "source_track_id": "00000000-0000-0000-0000-000000000001",
    "target_track_id": "00000000-0000-0000-0000-000000000002",
    "audio_path": "/tmp/colab_out/a_to_b.wav",
    "duration_seconds": 12,
    "style": "ambient",
    "energy_direction": "stable",
    "instruments": ["piano", "pad"],
    "source_asset_version": "v1",
    "target_asset_version": "v1",
    "provider": "colab_ace_step"
  }
]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.db import SessionLocal
from backend.models.bridge import BridgeAsset, BridgeJob, TransitionPlan, init_bridge_schema
from engine.contracts import (
    BridgeStyle,
    EnergyDirection,
    GeneratorSource,
    compute_bridge_cache_key,
)
from engine.normalizer import normalize_and_validate_audio


def import_manifest_entries(
    entries: list[dict],
    db: Session,
    storage_root: Path,
) -> list[dict[str, str]]:
    """Normalize Colab audio files and register them as pre-warmed Hosted AI cache assets."""
    init_bridge_schema()
    results: list[dict[str, str]] = []

    for idx, entry in enumerate(entries, start=1):
        src_id = UUID(str(entry["source_track_id"]))
        tgt_id = UUID(str(entry["target_track_id"]))
        input_path = Path(str(entry["audio_path"]))
        src_ver = str(entry.get("source_asset_version", "v1"))
        tgt_ver = str(entry.get("target_asset_version", "v1"))
        duration = int(entry.get("duration_seconds", 12))
        style = BridgeStyle(str(entry.get("style", "ambient")))
        energy = EnergyDirection(str(entry.get("energy_direction", "stable")))
        instruments = list(entry.get("instruments", ["piano", "pad"]))
        provider = str(entry.get("provider", "colab_ace_step"))

        cache_hash = compute_bridge_cache_key(
            source_track_id=str(src_id),
            target_track_id=str(tgt_id),
            source_asset_version=src_ver,
            target_asset_version=tgt_ver,
            duration_seconds=duration,
            style=style.value,
            energy_direction=energy.value,
            instruments=instruments,
        )

        existing = db.scalars(
            select(BridgeAsset).where(BridgeAsset.generation_parameters_hash == cache_hash)
        ).first()
        if existing is not None:
            results.append(
                {
                    "index": str(idx),
                    "status": "skipped_existing",
                    "asset_id": str(existing.id),
                    "cache_hash": cache_hash,
                }
            )
            continue

        asset_id = uuid4()
        relative_path = f"bridges/{asset_id}.mp3"
        dest_path = (storage_root / relative_path).resolve()

        normalized = normalize_and_validate_audio(
            input_path=input_path,
            output_path=dest_path,
            generator_source=GeneratorSource.HOSTED_AI,
            target_duration_seconds=float(duration),
        )

        plan = TransitionPlan(
            source_track_id=src_id,
            target_track_id=tgt_id,
            source_asset_version=src_ver,
            target_asset_version=tgt_ver,
            duration_seconds=duration,
            style=style.value,
            energy_curve=energy.value,
            instruments=instruments,
            plan_payload={
                "source_track_id": str(src_id),
                "target_track_id": str(tgt_id),
                "duration_seconds": duration,
                "style": style.value,
                "energy_direction": energy.value,
                "instruments": instruments,
                "prewarmed_provider": provider,
            },
        )
        db.add(plan)
        db.flush()

        job = BridgeJob(
            transition_plan_id=plan.id,
            source_track_id=src_id,
            target_track_id=tgt_id,
            generation_parameters_hash=cache_hash,
            provider=provider,
            generator_source=GeneratorSource.HOSTED_AI.value,
            status="completed",
            progress=100,
            cached=False,
        )
        db.add(job)
        db.flush()

        asset = BridgeAsset(
            id=asset_id,
            source_track_id=src_id,
            target_track_id=tgt_id,
            job_id=job.id,
            storage_path=relative_path,
            duration_seconds=normalized.duration_seconds,
            mime_type=normalized.mime_type,
            generator_source=GeneratorSource.HOSTED_AI.value,
            generation_parameters_hash=cache_hash,
        )
        db.add(asset)
        db.flush()

        job.result_asset_id = asset.id
        db.commit()

        results.append(
            {
                "index": str(idx),
                "status": "imported",
                "asset_id": str(asset.id),
                "cache_hash": cache_hash,
            }
        )

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Colab ACE-Step bridges into Bridge cache.")
    parser.add_argument("--manifest", required=True, help="Path to manifest JSON file.")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    settings = get_settings()

    with SessionLocal() as db:
        summary = import_manifest_entries(entries, db=db, storage_root=settings.storage_root)

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
