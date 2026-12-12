# Bridge

> **Two songs. One continuous musical experience.**

Bridge is a browser-first music player that analyzes consecutive tracks (`Song A` and `Song B`), builds a deterministic musical transition plan, and generates an original instrumental Bridge (`Song A → Bridge → Song B`) via a hosted AI music provider—with a local MIDI/FluidSynth fallback on the primary node so playback never stalls.

## Repository Structure

```text
bridge/
├── docs/          # Unified Project Specification (v1.2) & checklists
├── infra/         # Dockerfiles, Docker Compose (local, VPS 1, VPS 2), Caddyfile, VPS setup
├── engine/        # Audio analyzer, transition planner, AI provider, -14 LUFS normalizer & MIDI fallback
├── backend/       # FastAPI core API, SQLAlchemy models, job orchestrator, storage & HTTP Range streaming
├── worker/        # VPS 2 worker HTTP service (/health, /jobs/run, /jobs/execute, /analyze)
├── frontend/      # React + Vite + TypeScript + Tailwind + Zustand + TanStack Query
└── tests/         # Unit, integration, and hardening tests
```

## Quick Start (Docker Compose — Recommended)

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
2. Start local stack (PostgreSQL 16 + Backend with FFmpeg/FluidSynth + Worker with Librosa):
   ```bash
   docker compose -f infra/docker-compose.local.yml up --build
   ```
3. Run Frontend locally:
   ```bash
   cd frontend
   npm ci
   npm run dev
   ```
4. Open the app & health checks:
   - Web App: `http://localhost:5173` (click **Start Guest Demo** for 4 pre-warmed tracks & Bridges)
   - Backend API: `http://localhost:8000/health` (OpenAPI docs: `http://localhost:8000/api/docs`)
   - Worker API: `http://localhost:8001/health`

## Quick Start (Local Python + SQLite without Docker)

1. From `Bridge/`, run the FastAPI backend:
   ```powershell
   $env:DATABASE_URL="sqlite+pysqlite:///./bridge_local.db"
   $env:STORAGE_ROOT="./storage_local"
   .\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
   ```
2. In another terminal from `Bridge/frontend/`, run Vite:
   ```powershell
   npm ci
   npm run dev
   ```

## Verification & Tests

- **Backend & Engine (`pytest`):**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v tests
  ```
- **Frontend Build & Typecheck:**
  ```powershell
  cd frontend
  npm run build
  ```
- **Frontend Playback Rules Unit Tests:**
  ```powershell
  cd frontend
  node --test tests/playbackRules.test.mjs
  ```

## Key Playback & Safety Guarantees

- **Natural End vs Manual Skip:** Bridges trigger only after a natural track end with Autoplay ON and a different next track; Manual Next/Previous, Repeat One, Autoplay OFF, and Seek ≥99% always bypass Bridge playback.
- **Latest Target Wins:** Editing the queue, toggling shuffle/repeat, or pressing Next during a Bridge immediately invalidates obsolete jobs and ignores stale results.
- **3-Second Fast-Fail & Watchdog:** If the VPS 2 worker is asleep, unreachable, or fails asynchronously, the orchestrator automatically routes generation to the local MIDI/FluidSynth fallback on VPS 1 and labels the generator source honestly (`Hosted AI` vs `MIDI / FluidSynth fallback`).

## Documentation

- [Project Specification](docs/PROJECT_SPECIFICATION.md)
- [Phase 0 Acceptance & Demo Baseline](docs/ACCEPTANCE_CHECKLIST.md)
