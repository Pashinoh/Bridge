"""P1-A: Guest Demo router (/api/v1/demo)."""

from fastapi import APIRouter

router = APIRouter(prefix="/demo", tags=["demo"])
