"""P1-A: Library tracks router (/api/v1/library)."""

from fastapi import APIRouter

router = APIRouter(prefix="/library", tags=["library"])
