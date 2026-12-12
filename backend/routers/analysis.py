"""P1-A: Audio analysis router (/api/v1/analysis)."""

from fastapi import APIRouter

router = APIRouter(prefix="/analysis", tags=["analysis"])
