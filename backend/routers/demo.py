"""P1-A: Guest Demo router (/api/v1/demo).

The public GET /demo endpoint is read-only. Demo assets are provisioned at startup
or via the internal POST /demo/seed path, not through the public read endpoint.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.db import get_db
from backend.routers.internal import verify_internal_worker_secret
from backend.schemas.library import GuestDemoResponse
from backend.services.library_service import ensure_demo_seeded, read_demo_playlist

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("", response_model=GuestDemoResponse)
def get_guest_demo(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GuestDemoResponse:
    """Return the curated Guest Demo playlist (read-only, no seeding).

    Returns 404 if the demo is not provisioned or its assets are invalid.
    Does NOT seed or create demo content.
    """
    demo = read_demo_playlist(db, settings)
    if demo is None:
        raise HTTPException(
            status_code=404,
            detail="Guest Demo unavailable: demo content has not been provisioned.",
        )
    return demo


@router.post("/seed", dependencies=[Depends(verify_internal_worker_secret)])
def seed_demo(
    reset: bool = Query(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Internal endpoint to seed or reset demo content.

    Requires X-Worker-Secret authentication. Use for controlled provisioning
    at startup or for explicit demo reset operations.
    """
    result = ensure_demo_seeded(db, settings, force_reset=reset)
    return {
        "tracks_count": len(result.tracks),
        "prewarmed_pairs": result.prewarmed_pairs,
        "reset_performed": reset,
    }
