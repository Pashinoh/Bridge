"""P1-A: Audio assets upload & HTTP Range streaming router (/api/v1/assets)."""

from fastapi import APIRouter

router = APIRouter(prefix="/assets", tags=["assets"])
