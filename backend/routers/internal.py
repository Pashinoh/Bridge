"""P1-B: Protected internal worker endpoints (/api/v1/internal)."""

from fastapi import APIRouter

router = APIRouter(prefix="/internal", tags=["internal"])
