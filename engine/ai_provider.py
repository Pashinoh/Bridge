"""P1-B: Hosted AI Music API provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from engine.contracts import TransitionPlanPayload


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
