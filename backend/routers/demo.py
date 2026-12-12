"""P1-A: Guest Demo router (/api/v1/demo)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.db import get_db
from backend.schemas.library import GuestDemoResponse
from backend.services.library_service import ensure_demo_seeded

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("", response_model=GuestDemoResponse)
def get_guest_demo(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GuestDemoResponse:
    """Return the curated Guest Demo playlist, seeding demo assets automatically on first request."""
    return ensure_demo_seeded(db, settings, force_reset=False)


@router.post("/seed", response_model=GuestDemoResponse)
def seed_guest_demo(
    reset: bool = Query(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GuestDemoResponse:
    """Explicitly seed (or reset) the Guest Demo playlist and pre-warmed Bridges."""
    return ensure_demo_seeded(db, settings, force_reset=reset)
