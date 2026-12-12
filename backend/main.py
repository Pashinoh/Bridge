"""Bridge Core FastAPI application entrypoint."""

from __future__ import annotations

import logging
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.core.config import get_settings
from backend.db import check_db_health, engine, SessionLocal
from backend.models.bridge import ensure_bridge_tables
from backend.models.library import ensure_library_tables
from backend.routers import (
    analysis,
    assets,
    bridge_jobs,
    demo,
    internal,
    library,
)
from backend.services.library_service import ensure_demo_seeded

logger = logging.getLogger("bridge.core")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize local storage directories, database schema, and demo content on startup."""
    try:
        (settings.storage_root / "tracks").mkdir(parents=True, exist_ok=True)
        (settings.storage_root / "bridges").mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("Could not initialize storage directories under %s: %s", settings.storage_root, exc)

    try:
        ensure_library_tables(engine)
        ensure_bridge_tables(engine)
    except Exception as exc:
        logger.warning("Skipping startup DB schema check (%s)", exc)

    # Provision demo content at startup (internal, controlled path)
    # This runs once at app startup, not on every demo read
    try:
        with SessionLocal() as db:
            demo_resp = ensure_demo_seeded(db, settings, force_reset=False)
            logger.info("Demo content provisioned at startup: %d tracks, %d pre-warmed pairs",
                       len(demo_resp.tracks), demo_resp.prewarmed_pairs)
    except Exception as exc:
        logger.warning("Could not provision demo content at startup: %s", exc)

    yield


app = FastAPI(
    title="Bridge Core API",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, object]:
    """Primary node health check."""
    cfg = get_settings()
    db_ok = check_db_health()
    storage_ok = cfg.storage_root.exists() or cfg.storage_root.parent.exists()
    return {
        "status": "ok" if db_ok else "degraded",
        "service": "bridge-core",
        "database": "connected" if db_ok else "unreachable",
        "storage_ready": storage_ok,
        "fluidsynth": shutil.which("fluidsynth") is not None,
        "soundfont_ready": cfg.soundfont_path.is_file(),
    }


API_V1_PREFIX = "/api/v1"
app.include_router(library.router, prefix=API_V1_PREFIX)
app.include_router(assets.router, prefix=API_V1_PREFIX)
app.include_router(analysis.router, prefix=API_V1_PREFIX)
app.include_router(demo.router, prefix=API_V1_PREFIX)
app.include_router(bridge_jobs.router, prefix=API_V1_PREFIX)
app.include_router(internal.router, prefix=API_V1_PREFIX)
