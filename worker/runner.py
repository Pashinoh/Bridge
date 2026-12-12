"""P1-B: VPS 2 worker job runner (segment fetch -> AI generate -> normalize -> upload -> cleanup)."""

from __future__ import annotations

import asyncio
import tempfile
import time
from pathlib import Path
from uuid import UUID

import httpx

from engine.ai_provider import (
    MusicGenerationProvider,
    ProviderError,
    create_music_provider,
)
from engine.contracts import GeneratorSource, NormalizedAudioResult, TransitionPlanPayload
from engine.normalizer import AudioValidationError, normalize_and_validate_audio
from worker.config import WorkerSettings


class WorkerExecutionError(RuntimeError):
    """Raised when a worker job fails during fetch, generation, normalization, or upload."""


async def _download_signed_segment(
    client: httpx.AsyncClient,
    url: str,
    dest: Path,
) -> Path:
    resp = await client.get(url)
    if resp.status_code != 200 or not resp.content:
        raise WorkerExecutionError(
            f"Failed to download signed segment (status={resp.status_code})."
        )
    dest.write_bytes(resp.content)
    return dest


async def _upload_bridge_asset(
    client: httpx.AsyncClient,
    upload_url: str,
    worker_secret: str,
    job_id: UUID,
    normalized: NormalizedAudioResult,
) -> dict:
    audio_path = Path(normalized.file_path)
    with audio_path.open("rb") as fh:
        files = {"file": (audio_path.name, fh, normalized.mime_type)}
        data = {
            "job_id": str(job_id),
            "generator_source": normalized.generator_source.value,
            "duration_seconds": str(normalized.duration_seconds),
            "mime_type": normalized.mime_type,
        }
        headers = {"X-Worker-Secret": worker_secret}
        resp = await client.post(upload_url, data=data, files=files, headers=headers)

    if resp.status_code not in (200, 201):
        raise WorkerExecutionError(
            f"Internal upload to primary node failed (status={resp.status_code})."
        )
    return resp.json()


class WorkerJobRunner:
    """Executes Bridge generation jobs inside isolated temporary directories."""

    def __init__(self, settings: WorkerSettings) -> None:
        self._settings = settings
        self._active_provider_jobs: dict[str, tuple[MusicGenerationProvider, str]] = {}

    def _get_provider(self) -> MusicGenerationProvider:
        return create_music_provider(
            provider_name=self._settings.ai_provider,
            api_key=self._settings.ai_provider_api_key,
            model=self._settings.ai_provider_model,
            timeout_seconds=self._settings.ai_provider_timeout_seconds,
        )

    async def execute_job(
        self,
        job_id: UUID,
        plan: TransitionPlanPayload,
        upload_url: str,
        source_segment_url: str | None = None,
        target_segment_url: str | None = None,
    ) -> dict:
        provider = self._get_provider()

        with tempfile.TemporaryDirectory(prefix=f"bridge-{job_id}-") as tmp:
            workdir = Path(tmp)
            raw_output = workdir / "raw_generated.audio"
            normalized_output = workdir / f"{job_id}.mp3"

            async with httpx.AsyncClient(
                timeout=self._settings.segment_download_timeout_seconds
            ) as dl_client:
                if source_segment_url:
                    await _download_signed_segment(
                        dl_client, source_segment_url, workdir / "source_outro"
                    )
                if target_segment_url:
                    await _download_signed_segment(
                        dl_client, target_segment_url, workdir / "target_intro"
                    )

            gen_start = time.perf_counter()
            try:
                provider_job_id = await provider.generate(plan)
                self._active_provider_jobs[str(job_id)] = (provider, provider_job_id)

                deadline = asyncio.get_running_loop().time() + self._settings.ai_provider_timeout_seconds
                while True:
                    status = await provider.get_status(provider_job_id)
                    if status == "completed":
                        break
                    if status in ("failed", "cancelled"):
                        raise WorkerExecutionError(
                            f"Hosted AI job ended with status '{status}'."
                        )
                    if asyncio.get_running_loop().time() >= deadline:
                        await provider.cancel(provider_job_id)
                        raise WorkerExecutionError("Hosted AI generation timed out.")
                    await asyncio.sleep(1.0)

                await provider.get_result(provider_job_id, raw_output)
            except ProviderError as exc:
                raise WorkerExecutionError(str(exc)) from exc
            finally:
                self._active_provider_jobs.pop(str(job_id), None)
            generation_ms = round((time.perf_counter() - gen_start) * 1000, 1)

            norm_start = time.perf_counter()
            try:
                normalized = normalize_and_validate_audio(
                    input_path=raw_output,
                    output_path=normalized_output,
                    generator_source=GeneratorSource.HOSTED_AI,
                    target_duration_seconds=float(plan.duration_seconds),
                )
            except AudioValidationError as exc:
                raise WorkerExecutionError(f"Audio validation failed: {exc}") from exc
            normalization_ms = round((time.perf_counter() - norm_start) * 1000, 1)

            async with httpx.AsyncClient(
                timeout=self._settings.upload_timeout_seconds
            ) as up_client:
                upload_resp = await _upload_bridge_asset(
                    client=up_client,
                    upload_url=upload_url,
                    worker_secret=self._settings.worker_secret,
                    job_id=job_id,
                    normalized=normalized,
                )

            return {
                "job_id": str(job_id),
                "status": "completed",
                "normalized": normalized.model_dump(),
                "upload": upload_resp,
                "metrics": {
                    "generation_ms": generation_ms,
                    "normalization_ms": normalization_ms,
                },
            }

    async def cancel_job(self, job_id: UUID) -> bool:
        entry = self._active_provider_jobs.get(str(job_id))
        if not entry:
            return False
        provider, provider_job_id = entry
        return await provider.cancel(provider_job_id)
