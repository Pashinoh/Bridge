# Phase 0 Baseline: Demo & Acceptance Checklist (P0-C)

## 1. Scope Separation (P0 vs P1/P2)
- **P0 (Required for Hackday Demo):**
  - One-click Guest Demo entry point without complicated login.
  - Local audio file import, playback, queue, shuffle, Repeat One, Repeat All.
  - Strict separation of natural completion vs manual Next/Previous/Seek-to-End (>=99%).
  - Hosted AI Bridge generation path + local MIDI/FluidSynth fallback on VPS 1.
  - 3-second worker health fast-fail + pre-warmed demo transitions + 15s Blob pre-buffering.
  - AI Transition Inspector showing BPM, key/scale, energy, job/cache state, and honest generator source (`Hosted AI` vs `MIDI/FluidSynth fallback`).
- **P1/P2 (Deferrable if time is tight):**
  - Library search/sort/favorites, metadata editing, full playlist CRUD, Bridge History management, native Android/Tauri wrappers.

## 2. Demo Asset & Tooling Baseline
- [ ] Prepare 4--5 license-safe audio tracks (CC0 / royalty-free) with varied BPM and keys.
- [ ] Verify SoundFont (`.sf2`, e.g., `FluidR3_GM.sf2`) is present on VPS 1.
- [ ] Verify `ffmpeg -version` and `fluidsynth --version` inside Docker images.
- [ ] Verify hosted AI provider credentials in server-side `.env` (never committed).

## 3. Verification Checklists
- **Unit:** Playback state machine, natural-end vs seek >=99%, Latest Target Wins, cache key hash, transition plan validation.
- **Integration:** Asset upload + HTTP Range `206`, FFmpeg 15s trim + normalization (`44.1 kHz / stereo / 192k`), Librosa analysis, `SKIP LOCKED` job claiming, `X-Worker-Secret` upload, signed URL expiry.
- **End-to-End:** Guest Demo playback, natural end -> Bridge -> Song B, manual Next/Prev bypass, Next during Bridge, queue edit invalidating stale jobs, VPS 2 outage -> MIDI fallback, mobile layout.
- **Listening Test:** Musical continuity, no audible gap, no clipping/loudness jump, appropriate duration.
