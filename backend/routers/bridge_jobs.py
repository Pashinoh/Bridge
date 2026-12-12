"""P1-C: Bridge jobs and assets router (/api/v1/bridge)."""

from fastapi import APIRouter

router = APIRouter(prefix="/bridge", tags=["bridge"])
