"""Bridge Core FastAPI application entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.core.config import get_settings
from backend.db import check_db_health
from backend.routers import (
    analysis,
    assets,
    bridge_jobs,
    demo,
    internal,
    library,
)

settings = get_settings()

app = FastAPI(
    title="Bridge Core API",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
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
    db_ok = check_db_health()
    return {
        "status": "ok" if db_ok else "degraded",
        "service": "bridge-core",
        "database": "connected" if db_ok else "unreachable",
    }


API_V1_PREFIX = "/api/v1"
app.include_router(library.router, prefix=API_V1_PREFIX)
app.include_router(assets.router, prefix=API_V1_PREFIX)
app.include_router(analysis.router, prefix=API_V1_PREFIX)
app.include_router(demo.router, prefix=API_V1_PREFIX)
app.include_router(bridge_jobs.router, prefix=API_V1_PREFIX)
app.include_router(internal.router, prefix=API_V1_PREFIX)
