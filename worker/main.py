"""VPS 2 Trial Worker HTTP service (/health and job trigger)."""

from fastapi import FastAPI

app = FastAPI(title="Bridge Trial Worker", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    """Worker availability endpoint probed by VPS 1 (3s fast-fail) and keep-alive cron."""
    return {"status": "ok", "service": "bridge-worker"}
