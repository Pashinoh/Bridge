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
  uv run --python 3.11 --with-requirements backend/requirements.txt --with-requirements worker/requirements.txt pytest tests -q
  ```
- **Frontend Build & Typecheck:**
  ```powershell
  cd frontend
  npm run build
  ```
- **Frontend Unit Tests (Node's built-in runner, no extra dependency):**
  ```powershell
  cd frontend
  node --test tests/*.test.mjs
  ```

## Library & Playlists

- **Import local audio** — `POST /api/v1/assets/upload` accepts `.mp3 .wav .flac .ogg .m4a .aac .webm .opus` up to `MAX_UPLOAD_MB` (default 50 MB). The browser reports real byte progress through `XMLHttpRequest`; the Library view keeps the selected file and the current route while an upload runs.
- **Browse & manage** — `GET /api/v1/library/tracks` supports `q`, `sort` (`recent|title|artist`), `favorites_only`, and `limit`. `PATCH /api/v1/library/tracks/{track_id}` updates title/artist/album/favorite/played; `DELETE` removes the track together with its audio asset.
- **Playlists** — `GET|POST /api/v1/library/playlists`, `PATCH|DELETE /api/v1/library/playlists/{playlist_id}`. Membership keeps the submitted order, so "Save Queue" persists the shared queue as a playlist.

## Audio Analysis

- `POST /api/v1/analysis` with `{ "track_id": "<uuid>", "force": false }` runs or reuses an analysis; `GET /api/v1/analysis/track/{track_id}` returns the latest stored result.
- Analysis is derived from signal processing and deterministic rules (FFmpeg/stdlib PCM energy, Librosa in the worker) — there is no training step and no learned model artifact.
- A cached result is reused only when the track, the asset version, **and** the analyzer version are unchanged. The analyzer version is resolved from the runtime that will actually analyse the file (`librosa-v1`, `pcm-energy-v1`, or `metadata-v1`), so a cache entry can never be served under a different analyzer identity.
- Results carry honest availability metadata (`available`, `partial`, `unavailable`) plus confidence per estimate. Boundary silence is detected and excluded from the energy profile, and `silence_trimmed` is reported on the segment metadata.

## Signed Asset Access

- `POST /api/v1/assets/{asset_id}/signed-url` returns a short-lived URL (`SIGNED_URL_TTL_SECONDS`, default 300 s) built as `?expires=<unix_ts>&sig=<hmac_sha256_hex>`, where the HMAC is computed over `<asset_id>:<expires>` with `SIGNED_URL_SECRET`.
- `GET /api/v1/assets/{asset_id}/download` accepts either a signed URL or a `Range` header. Valid ranges return `206` with `accept-ranges: bytes`; malformed or unsatisfiable ranges are rejected without serving corrupted audio.
- A signature is bound to one asset: reusing it for a different asset id, altering it, or presenting it after `expires` returns `403` and never reveals the on-disk path.

## Guest Demo

- **One click, no account** — the Home view and the app shell expose a Guest Demo entry that loads the curated playlist into the shared queue and starts the first track through the existing playback controller. The browser never calls a provisioning endpoint.
- **Read-only public path** — `GET /api/v1/demo` only reads. It never creates, updates, or deletes tracks, playlists, analyses, or assets. When the demo is not provisioned it returns `404` with `Guest Demo unavailable: demo content has not been provisioned.` instead of fabricating tracks.
- **Curated content** — the demo is four deterministic, license-safe application-generated WAV tracks plus four pre-warmed transition assets stored as real files under `STORAGE_ROOT`. The response reports the real `prewarmed_pairs` count (the number of consecutive pairs, including the last→first wrap-around, whose bridge file exists on disk).
- **Provisioning prerequisites** — demo content is provisioned by the application lifespan at startup, or explicitly by an operator:
  ```powershell
  curl -X POST "http://localhost:8000/api/v1/demo/seed?reset=false" -H "X-Worker-Secret: $env:WORKER_SECRET"
  ```
  `POST /api/v1/demo/seed` requires the `X-Worker-Secret` header and returns `401` without it. `?reset=true` recreates the demo playlist and its assets. The frontend has no worker secret, so it can only use the public read path.
- **Honest states** — the UI distinguishes loading, unavailable (`404`), error, and populated states, and reports the recorded generator source of a pre-warmed pair instead of claiming a hosted-AI result.

## API Route List

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Service, database, storage and FluidSynth status |
| GET, POST | `/api/v1/library/tracks` | List / create tracks |
| GET, PATCH, DELETE | `/api/v1/library/tracks/{track_id}` | Inspect / update / delete a track |
| GET, POST | `/api/v1/library/playlists` | List / create playlists |
| PATCH, DELETE | `/api/v1/library/playlists/{playlist_id}` | Rename / reorder / delete a playlist |
| POST | `/api/v1/assets/upload` | Import local audio |
| GET, DELETE | `/api/v1/assets/{asset_id}` | Inspect / delete an asset |
| POST | `/api/v1/assets/{asset_id}/signed-url` | Mint a time-limited signed URL |
| GET | `/api/v1/assets/{asset_id}/download` | Serve audio (supports `Range` and signed URLs) |
| POST | `/api/v1/analysis` | Run or reuse an analysis |
| GET | `/api/v1/analysis/track/{track_id}` | Latest analysis for a track |
| GET | `/api/v1/analysis/{analysis_id}` | One stored analysis |
| GET | `/api/v1/demo` | Read-only Guest Demo playlist |
| POST | `/api/v1/demo/seed` | Provision or reset the demo (`X-Worker-Secret` required) |
| POST, GET | `/api/v1/bridge/jobs` | Create / list bridge jobs |
| GET | `/api/v1/bridge/jobs/{job_id}` | Job status |
| POST | `/api/v1/bridge/jobs/{job_id}/cancel` | Cancel a job |
| POST | `/api/v1/bridge/target` | Resolve the bridge target for a track |
| GET | `/api/v1/bridge/assets` | List bridge assets |
| GET, DELETE | `/api/v1/bridge/assets/{asset_id}` | Inspect / delete a bridge asset |
| POST | `/api/v1/internal/bridges/upload` | Worker → core bridge upload (`X-Worker-Secret` required) |

## Frontend Routes

The web app uses the browser History API (no router dependency): `/` (Home), `/library`, `/playlists`, `/demo`, `/player`, `/studio`, `/inspector`, `/history`, `/settings`. Direct navigation and Back/Forward are supported; the shared player state survives route changes.

## Key Playback & Safety Guarantees

- **Natural End vs Manual Skip:** Bridges trigger only after a natural track end with Autoplay ON and a different next track; Manual Next/Previous, Repeat One, Autoplay OFF, and Seek ≥99% always bypass Bridge playback.
- **Latest Target Wins:** Editing the queue, toggling shuffle/repeat, or pressing Next during a Bridge immediately invalidates obsolete jobs and ignores stale results.
- **3-Second Fast-Fail & Watchdog:** If the VPS 2 worker is asleep, unreachable, or fails asynchronously, the orchestrator automatically routes generation to the local MIDI/FluidSynth fallback on VPS 1 and labels the generator source honestly (`Hosted AI` vs `MIDI / FluidSynth fallback`).

## Documentation

- [Project Specification](docs/PROJECT_SPECIFICATION.md)
- [Phase 0 Acceptance & Demo Baseline](docs/ACCEPTANCE_CHECKLIST.md)
