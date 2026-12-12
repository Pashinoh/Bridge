"""P1-B: Hosted AI Music API provider adapter."""

from __future__ import annotations

import asyncio
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from engine.contracts import TransitionPlanPayload


class ProviderError(RuntimeError):
    """Sanitized error raised by a hosted AI music provider."""


class MusicGenerationProvider(ABC):
    """Abstract adapter for hosted AI music generation providers."""

    @abstractmethod
    async def generate(self, plan: TransitionPlanPayload) -> str:
        """Submit a generation job and return the provider job ID."""

    @abstractmethod
    async def get_status(self, provider_job_id: str) -> str:
        """Return normalized provider job status."""

    @abstractmethod
    async def cancel(self, provider_job_id: str) -> bool:
        """Cancel a running provider job where supported."""

    @abstractmethod
    async def get_result(self, provider_job_id: str, output_path: Path) -> Path:
        """Download the generated audio asset to `output_path`."""


def _build_prompt(plan: TransitionPlanPayload) -> str:
    if plan.prompt.strip():
        return plan.prompt.strip()
    instruments = ", ".join(plan.instruments) if plan.instruments else "piano, pad"

    if plan.source_bpm and plan.target_bpm:
        tempo_desc = (
            f"transitioning smoothly from {int(round(plan.source_bpm))} BPM "
            f"toward {int(round(plan.target_bpm))} BPM around {int(round(plan.bridge_bpm))} BPM"
        )
    else:
        tempo_desc = f"at {int(round(plan.bridge_bpm))} BPM"

    if plan.source_key and plan.target_key:
        key_desc = (
            f"harmonically bridging {plan.source_key} to {plan.target_key} "
            f"centered in {plan.bridge_key} {plan.bridge_scale}"
        )
    else:
        key_desc = f"in {plan.bridge_key} {plan.bridge_scale}"

    energy_map = {
        "low_to_high": "gradual swell and rising tension",
        "high_to_low": "gentle breakdown and warm release",
        "stable": "steady atmospheric groove",
    }
    energy_desc = energy_map.get(plan.energy_direction.value, "steady atmospheric groove")

    return (
        f"Instrumental {plan.style.value} musical transition bridge, "
        f"{tempo_desc}, {key_desc}, {energy_desc}, "
        f"featuring {instruments}, {plan.duration_seconds} seconds. "
        f"Strictly instrumental, no vocals, no spoken words, no abrupt silence, smooth ambient tail."
    )


@dataclass
class _InMemoryJob:
    status: str = "queued"
    audio_bytes: bytes | None = None
    error: str | None = None
    cancelled: bool = False
    task: asyncio.Task[None] | None = field(default=None, repr=False)


class HuggingFaceMusicProvider(MusicGenerationProvider):
    """Hugging Face Inference API adapter (e.g., facebook/musicgen-small)."""

    def __init__(
        self,
        api_key: str,
        model: str = "facebook/musicgen-small",
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        base_url: str = "https://router.huggingface.co/hf-inference/models",
    ) -> None:
        if not api_key.strip():
            raise ProviderError("AI_PROVIDER_API_KEY is not configured.")
        self._api_key = api_key.strip()
        self._model = model
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._base_url = base_url.rstrip("/")
        self._jobs: dict[str, _InMemoryJob] = {}

    async def _request_audio(self, prompt: str) -> bytes:
        url = f"{self._base_url}/{self._model}"
        headers = {"Authorization": f"Bearer {self._api_key}"}
        payload = {"inputs": prompt}

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            last_error = "Unknown Hugging Face error"
            for attempt in range(self._max_retries + 1):
                try:
                    resp = await client.post(url, headers=headers, json=payload)
                except httpx.TimeoutException as exc:
                    last_error = f"Provider request timed out: {exc}"
                    continue
                except httpx.HTTPError as exc:
                    raise ProviderError(f"Provider transport error: {exc}") from exc

                if resp.status_code == 200 and resp.content:
                    return resp.content
                if resp.status_code in (429, 503) and attempt < self._max_retries:
                    await asyncio.sleep(min(2.0 * (attempt + 1), 6.0))
                    last_error = f"Provider temporary status {resp.status_code}"
                    continue

                raise ProviderError(
                    f"Provider rejected request with status {resp.status_code}."
                )

        raise ProviderError(last_error)

    async def generate(self, plan: TransitionPlanPayload) -> str:
        job_id = f"hf-{uuid.uuid4().hex[:12]}"
        job = _InMemoryJob(status="processing")
        self._jobs[job_id] = job
        prompt = _build_prompt(plan)

        async def _run() -> None:
            try:
                audio = await self._request_audio(prompt)
                if job.cancelled:
                    job.status = "cancelled"
                    return
                job.audio_bytes = audio
                job.status = "completed"
            except Exception as exc:
                if not job.cancelled:
                    job.error = str(exc)
                    job.status = "failed"

        job.task = asyncio.create_task(_run())
        return job_id

    async def get_status(self, provider_job_id: str) -> str:
        job = self._jobs.get(provider_job_id)
        if not job:
            raise ProviderError(f"Unknown provider job: {provider_job_id}")
        if job.task and not job.task.done():
            return "processing"
        return job.status

    async def cancel(self, provider_job_id: str) -> bool:
        job = self._jobs.get(provider_job_id)
        if not job:
            return False
        job.cancelled = True
        job.status = "cancelled"
        if job.task and not job.task.done():
            job.task.cancel()
        return True

    async def get_result(self, provider_job_id: str, output_path: Path) -> Path:
        job = self._jobs.get(provider_job_id)
        if not job:
            raise ProviderError(f"Unknown provider job: {provider_job_id}")
        if job.task and not job.task.done():
            await job.task
        if job.status == "cancelled":
            raise ProviderError("Provider job was cancelled.")
        if job.status != "completed" or not job.audio_bytes:
            raise ProviderError(job.error or "Provider did not return audio.")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(job.audio_bytes)
        self._jobs.pop(provider_job_id, None)
        return output_path


class ReplicateMusicProvider(MusicGenerationProvider):
    """Replicate Predictions API adapter."""

    def __init__(
        self,
        api_key: str,
        model_version: str,
        timeout_seconds: float = 60.0,
        base_url: str = "https://api.replicate.com/v1",
    ) -> None:
        if not api_key.strip():
            raise ProviderError("AI_PROVIDER_API_KEY is not configured.")
        self._api_key = api_key.strip()
        self._model_version = model_version
        self._timeout = timeout_seconds
        self._base_url = base_url.rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    async def generate(self, plan: TransitionPlanPayload) -> str:
        payload = {
            "version": self._model_version,
            "input": {
                "prompt": _build_prompt(plan),
                "duration": plan.duration_seconds,
            },
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/predictions",
                headers=self._headers(),
                json=payload,
            )
            if resp.status_code not in (200, 201):
                raise ProviderError(f"Replicate submit failed ({resp.status_code}).")
            data = resp.json()
            pred_id = data.get("id")
            if not pred_id:
                raise ProviderError("Replicate response missing prediction id.")
            return str(pred_id)

    async def get_status(self, provider_job_id: str) -> str:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(
                f"{self._base_url}/predictions/{provider_job_id}",
                headers=self._headers(),
            )
            if resp.status_code != 200:
                raise ProviderError(f"Replicate status failed ({resp.status_code}).")
            status = str(resp.json().get("status", "failed")).lower()
            mapping = {
                "starting": "queued",
                "processing": "processing",
                "succeeded": "completed",
                "failed": "failed",
                "canceled": "cancelled",
            }
            return mapping.get(status, "failed")

    async def cancel(self, provider_job_id: str) -> bool:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/predictions/{provider_job_id}/cancel",
                headers=self._headers(),
            )
            return resp.status_code in (200, 201)

    async def get_result(self, provider_job_id: str, output_path: Path) -> Path:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(
                f"{self._base_url}/predictions/{provider_job_id}",
                headers=self._headers(),
            )
            if resp.status_code != 200:
                raise ProviderError(f"Replicate fetch failed ({resp.status_code}).")
            output = resp.json().get("output")
            audio_url = output[0] if isinstance(output, list) and output else output
            if not isinstance(audio_url, str) or not audio_url.startswith("http"):
                raise ProviderError("Replicate output URL missing or invalid.")

            audio_resp = await client.get(audio_url)
            if audio_resp.status_code != 200 or not audio_resp.content:
                raise ProviderError("Failed to download Replicate generated audio.")

            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(audio_resp.content)
            return output_path


def create_music_provider(
    provider_name: str,
    api_key: str,
    model: str,
    timeout_seconds: float = 60.0,
) -> MusicGenerationProvider:
    """Factory returning the configured MusicGenerationProvider."""
    normalized = provider_name.strip().lower()
    if normalized == "huggingface":
        return HuggingFaceMusicProvider(
            api_key=api_key,
            model=model,
            timeout_seconds=timeout_seconds,
        )
    if normalized == "replicate":
        return ReplicateMusicProvider(
            api_key=api_key,
            model_version=model,
            timeout_seconds=timeout_seconds,
        )
    raise ProviderError(f"Unsupported AI provider: {provider_name}")
