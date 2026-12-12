# Bridge

> **Two songs. One continuous musical experience.**

Bridge is a browser-first music player that analyzes consecutive tracks (`Song A` and `Song B`), builds a deterministic musical transition plan, and generates an original instrumental Bridge (`Song A → Bridge → Song B`) via a hosted AI music provider—with a local MIDI/FluidSynth fallback on the primary node so playback never stalls.

## Repository Structure

```text
bridge/
├── docs/          # Unified Project Specification & checklists
├── infra/         # Dockerfiles, Docker Compose (local, VPS 1, VPS 2), Caddyfile, VPS setup
├── engine/        # Shared audio intelligence, planner, AI provider, normalizer & MIDI fallback
├── backend/       # FastAPI core API, SQLAlchemy models, job orchestrator, storage streaming
├── worker/        # VPS 2 worker HTTP service (/health + job runner)
└── frontend/      # React + Vite + TypeScript + Tailwind + Zustand + TanStack Query
```

## Quick Start (Local Development)

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
2. Start local stack (PostgreSQL + Backend + Worker):
   ```bash
   docker compose -f infra/docker-compose.local.yml up --build
   ```
3. Run Frontend locally:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
4. Health checks:
   - Backend API: `http://localhost:8000/health`
   - Worker API: `http://localhost:8001/health`
   - Frontend: `http://localhost:5173`

## Documentation

- [Project Specification](docs/PROJECT_SPECIFICATION.md)
- [Phase 0 Acceptance & Demo Baseline](docs/ACCEPTANCE_CHECKLIST.md)
