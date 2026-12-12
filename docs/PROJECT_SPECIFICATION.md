# PROJECT SPECIFICATION --- Bridge

> **Two songs. One continuous musical experience.**

  -----------------------------------------------------------------------
  Metadata                            Value
  ----------------------------------- -----------------------------------
  Product                             Bridge

  Document                            Unified Project Specification

  Version                             1.2

  Specification baseline              Hackday Dec Edition

  Target event                        Hackday Dec, 12 December 2026

  Demo window                         10:30--22:30 WIB

  Primary demo platform               Responsive Web App

  Infrastructure baseline             2 VPS × 2 GB RAM

  AI strategy                         Hosted AI Music API + deterministic
                                      MIDI/FluidSynth fallback

  Status                              Unfinished (Hackday Dec
                                      submission window missed;
                                      local prototype functional,
                                      VPS deployment aborted)
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## Document Purpose

This document consolidates the product, UX/UI, technical architecture,
and implementation requirements for Bridge into one source of truth.

It defines:

1.  Product vision, scope, users, and functional requirements.
2.  User experience, navigation, visual direction, and interaction
    behavior.
3.  System architecture, technology stack, data model, API contracts,
    audio pipeline, and infrastructure.
4.  Implementation phases, Hackday execution schedule, acceptance
    criteria, and known risks.

When a requirement conflicts with an older planning assumption, this
document uses the latest Hackday Dec operational direction: a
browser-first Web App, two 2 GB VPS nodes, hosted AI generation, and a
local MIDI/FluidSynth fallback on the primary node.

This specification distinguishes **product requirements**,
**implementation decisions**, and **assumptions requiring validation**.
Numeric resource estimates and latency targets are planning targets, not
verified guarantees.

## Table of Contents

1.  [Product Overview](#1-product-overview)
2.  [Goals, Non-Goals, and Success
    Criteria](#2-goals-non-goals-and-success-criteria)
3.  [Users and Core User Journey](#3-users-and-core-user-journey)
4.  [Functional Requirements](#4-functional-requirements)
5.  [Playback Rules and State
    Management](#5-playback-rules-and-state-management)
6.  [UX/UI Design Specification](#6-uxui-design-specification)
7.  [Technical Architecture](#7-technical-architecture)
8.  [Audio Intelligence and Bridge
    Generation](#8-audio-intelligence-and-bridge-generation)
9.  [Backend, Data Model, and API](#9-backend-data-model-and-api)
10. [Infrastructure and Deployment](#10-infrastructure-and-deployment)
11. [Security, Privacy, and Content
    Rights](#11-security-privacy-and-content-rights)
12. [Performance and Reliability](#12-performance-and-reliability)
13. [Implementation Plan](#13-implementation-plan)
14. [Hackday 12-Hour Execution Plan](#14-hackday-12-hour-execution-plan)
15. [Testing Strategy](#15-testing-strategy)
16. [Definition of Done](#16-definition-of-done)
17. [Risks, Constraints, and Validation
    Items](#17-risks-constraints-and-validation-items)
18. [Out of Scope and Future Work](#18-out-of-scope-and-future-work)
19. [Glossary](#19-glossary)

------------------------------------------------------------------------

# 1. Product Overview

## 1.1 Product Vision

Bridge is a music player that creates an original instrumental
transition between two consecutive songs. Instead of relying only on a
conventional crossfade, Bridge analyzes musical characteristics of the
outgoing and incoming tracks, creates a transition plan, and generates a
short musical segment intended to connect them.

The intended listening sequence is:

``` text
Song A → Generated Bridge → Song B
```

Bridge is designed to make consecutive tracks feel like parts of one
continuous listening experience.

## 1.2 Product Positioning

Bridge combines three capabilities:

-   **Music player:** local music playback, library, queue, playlists,
    and playback controls.
-   **Audio intelligence:** analysis of tempo, key/scale, energy, and
    relevant intro/outro segments.
-   **Musical transition generation:** an AI-generated instrumental
    bridge, with a deterministic MIDI/FluidSynth fallback when hosted
    generation is unavailable.

Bridge is not positioned as a full digital audio workstation,
professional DJ mixer, or music streaming catalog.

## 1.3 Core Differentiator

The differentiator is a music-aware transition workflow:

1.  Analyze the outgoing and incoming tracks.
2.  Derive a transition plan from their musical characteristics.
3.  Generate a short instrumental bridge using a hosted AI music
    provider.
4.  Validate and normalize the generated audio.
5.  Play the bridge between the two tracks when playback reaches a
    natural end.

A pleasant generated instrumental is not automatically a coherent
transition. The quality of musical continuity between both source tracks
is a core product hypothesis that must be tested with real audio
examples.

## 1.4 Product Principles

-   Playback must remain usable even when AI services are unavailable.
-   Manual user controls always take precedence over automatic
    transitions.
-   AI generation must happen ahead of playback, not block the end of a
    song.
-   The player must never play a stale bridge for an outdated queue
    target.
-   The demo must be understandable and testable directly in a browser.
-   The system must be conservative with memory and CPU on 2 GB VPS
    nodes.
-   AI output and fallback output must be identified honestly in the
    interface.

------------------------------------------------------------------------

# 2. Goals, Non-Goals, and Success Criteria

## 2.1 Product Goals

-   Play user-provided local audio files in a browser.
-   Provide a usable music library, queue, and playlist workflow.
-   Analyze consecutive tracks and expose relevant analysis information.
-   Produce a transition plan for a selected pair of tracks.
-   Generate a short instrumental bridge through a hosted AI music API.
-   Provide a deterministic MIDI/FluidSynth fallback when AI generation
    is unavailable or too slow.
-   Trigger a bridge only after natural track completion and when
    autoplay selects a different next track.
-   Support pre-generated demo assets so the main demonstration is not
    dependent on live generation latency.
-   Present a clear and polished responsive interface inspired by modern
    music-player conventions.

## 2.2 Hackday Goals

The 12-hour competition build prioritizes:

1.  A live, publicly accessible Web App.
2.  A working local music player and queue.
3.  Correct natural-end versus manual-skip behavior.
4.  At least one working hosted AI generation path.
5.  A working MIDI/FluidSynth fallback.
6.  A visible Song A → Bridge → Song B experience.
7.  A pre-warmed demo playlist with prepared transitions.
8.  A transparent AI Transition Inspector.
9.  A stable mobile-responsive layout.

## 2.3 Non-Goals for the Hackday Build

-   Native Android application packaging.
-   Native desktop application packaging.
-   Full cross-device account synchronization.
-   A public music catalog or streaming service.
-   Full DAW functionality, multitrack editing, or detailed waveform
    editing.
-   Training a new generative audio model during the 12-hour event.
-   Running a large generative audio model on either 2 GB VPS.
-   Unofficial extraction of audio from YouTube Music or other streaming
    services.
-   Guaranteeing professional DJ-grade harmonic mixing for every
    arbitrary song pair.

## 2.4 Success Criteria

The product demonstration is successful when a judge can:

-   Open the public application without a complicated login flow.
-   Start a prepared demo playlist.
-   Understand which track is playing and which track is next.
-   See the Bridge preparation or ready state.
-   Hear a transition after a natural song ending.
-   Manually skip a track without triggering a Bridge.
-   Inspect BPM, key, energy curve, and generator source.
-   Observe fallback behavior when the AI worker is unavailable.

------------------------------------------------------------------------

# 3. Users and Core User Journey

## 3.1 Primary User

A music listener who wants consecutive songs to transition more
naturally without manually mixing tracks.

## 3.2 Core User Journey

``` text
Open Bridge
    ↓
Import or select music
    ↓
Create or select a playlist
    ↓
Start playback
    ↓
Bridge analyzes the current and next track
    ↓
Transition plan is prepared
    ↓
AI Bridge generation starts or cached result is reused
    ↓
Bridge asset is pre-buffered
    ↓
Song A reaches natural end
    ↓
Song A → Bridge → Song B
    ↓
Continue listening
```

If generation is not ready, the player must use an available valid
fallback or proceed to the next song without blocking playback.

## 3.3 Demo Journey

The default demo should use a curated playlist of approximately 4--5
tracks for which transition assets have already been generated and
validated.

The demo should make the following sequence obvious:

1.  Song A is playing.
2.  Song B is the next target.
3.  The transition is ready or being prepared.
4.  Song A finishes naturally.
5.  The Bridge plays.
6.  Song B starts.
7.  The inspector identifies the transition source as Hosted AI or
    FluidSynth.

------------------------------------------------------------------------

# 4. Functional Requirements

Priority definitions:

-   **P0:** required for the Hackday demonstration.
-   **P1:** important product capability, but may be reduced or deferred
    during the event.
-   **P2:** future enhancement.

## 4.1 Music Library

### P0

-   Import local audio files through the browser file picker.
-   Display available tracks with title, artist, album, duration, and
    artwork when metadata exists.
-   Play an imported track.
-   Handle missing or incomplete metadata gracefully.
-   Allow the user to select tracks for the queue.

### P1

-   Search, filter, and sort the library.
-   Favorites.
-   Recently played and recently added sections.
-   Playlist management.
-   Duplicate detection.
-   Metadata editing.
-   Downloaded/cloud track indicators.

## 4.2 Player

### P0

-   Play and pause.
-   Previous and Next.
-   Seek.
-   Volume control.
-   Current track and next track display.
-   Queue display.
-   Shuffle and repeat controls.
-   Bridge readiness/status display.
-   Correct natural-end and manual-skip behavior.

### P1

-   Playback history.
-   Keyboard shortcuts.
-   Persistent playback preferences.
-   More detailed audio status and buffering indicators.

## 4.3 Queue and Playlists

### P0

-   Add and remove tracks from the queue.
-   Reorder queued tracks.
-   Select the next track.
-   Shuffle queue.
-   Repeat One and Repeat All.
-   Update the Bridge target whenever the effective next track changes.

### P1

-   Create, rename, and delete playlists.
-   Save the current queue as a playlist.
-   Add an entire playlist to the queue.
-   Persist playlists.

## 4.4 Bridge Studio

### P0

-   Display the selected Song A and Song B pair.
-   Display analysis and transition-plan information.
-   Allow the user to request or regenerate a Bridge.
-   Preview a completed Bridge.
-   Display generation status and errors.

### P1

Expose controlled generation parameters:

  Parameter      Initial options
  -------------- ---------------------------------------
  Duration       8, 12, 16, or 20 seconds
  Style          Ambient, Piano, Electronic, Cinematic
  Energy curve   Low → High, High → Low, Stable
  Instruments    Piano, Synth, Strings, Pad
  Content        Instrumental only

The Studio is a focused transition configuration interface, not a full
DAW.

## 4.5 Bridge History

### P1

-   List previously generated bridges.
-   Display source track pair.
-   Replay a bridge.
-   Regenerate a bridge.
-   Delete a bridge.
-   Identify the generator source.
-   Save a bridge locally where supported.

## 4.6 AI Transition Inspector

### P0

Display, where available:

-   Song A and Song B identity.
-   BPM of both tracks.
-   Key/scale analysis of both tracks.
-   Energy characteristics.
-   Planned transition direction.
-   Bridge duration.
-   Generation source: Hosted AI or FluidSynth.
-   Job status.
-   Whether the result was generated live or loaded from cache.

The inspector must not present estimated or unavailable analysis as
verified facts.

## 4.7 Guest Demo

### P0

-   Provide a one-click Guest Demo entry point.
-   Avoid a complicated registration flow during judging.
-   Restrict demo mode to curated assets and safe operations where
    appropriate.
-   Do not expose internal worker secrets or administrative endpoints.

------------------------------------------------------------------------

# 5. Playback Rules and State Management

Playback behavior is a critical product requirement.

## 5.1 Bridge Trigger Rules

A Bridge may play only when all conditions are true:

-   Song A reaches its natural end.
-   Autoplay is enabled.
-   The next queue target is a different track.
-   The transition is valid and belongs to the current queue target.
-   A valid Bridge asset or permitted fallback is ready.

## 5.2 Manual Controls

  -----------------------------------------------------------------------
  User action                         Required behavior
  ----------------------------------- -----------------------------------
  Manual Next / Skip                  Immediately move to the next queue
                                      target. Do not play a Bridge.

  Previous                            Immediately move to the previous
                                      track. Do not play a Bridge.

  Pause                               Pause the current playback deck.

  Resume                              Resume the current playback deck.

  Seek to the end                     Treat as a user seek; do not
                                      trigger a Bridge solely because of
                                      the seek.

  Autoplay off                        Stop at the end of the current
                                      track.

  Repeat One                          Repeat the same track without a
                                      Bridge.

  Repeat All                          Cycle the playlist; a Bridge may
                                      play between different tracks,
                                      including last-to-first.

  Shuffle                             Recompute the effective next target
                                      and invalidate obsolete generation
                                      work.

  Next during Bridge                  Stop the Bridge immediately and
                                      move according to the latest queue.
  -----------------------------------------------------------------------

## 5.3 Natural End Versus Seek

The player must distinguish a natural playback completion from a user
seeking near or to the end.

The revised Hackday plan proposes treating a slider drag to at least 99%
as `seek_to_end`, while a seek to 85--95% followed by actual natural
completion may still trigger a Bridge.

This threshold is a heuristic, not a universal rule. The implementation
should also track the user seek event and playback state. Do not rely
only on the final playback position to infer user intent.

## 5.4 Latest Target Wins

Whenever the effective next track changes:

1.  Update the active transition target.
2.  Invalidate jobs associated with the previous target.
3.  Cancel obsolete jobs when supported by the provider.
4.  Ignore any stale result that completes after the target changes.
5.  Reuse a cached asset only if its source pair and generation
    parameters match.

A stale Bridge must never play.

## 5.5 Playback State Model

Suggested states:

``` text
IDLE
  ↓
LOADING
  ↓
PLAYING_SONG
  ├── PAUSED
  ├── SEEKING
  └── NATURAL_END
          ↓
      CHECK_AUTOPLAY
          ↓
      CHECK_NEXT_TARGET
          ↓
      BRIDGE_READY?
       /         \
     YES          NO
      ↓            ↓
  PLAY_BRIDGE   FALLBACK_OR_SKIP
      ↓
  PLAY_NEXT_SONG
```

Manual Next and Previous are explicit user-intent transitions and bypass
the Bridge path.

## 5.6 Dual-Deck Playback

The Web App should use two logical playback decks:

-   Deck A: current song or current Bridge.
-   Deck B: preloaded next audio asset.

Use Web Audio API nodes such as `AudioContext` and `GainNode` for
controlled gain transitions. The revised plan proposes a 2-second
micro-crossfade between Song A and Bridge.

The exact crossfade curve and duration must be tuned by listening tests.
Avoid audible clipping, sudden gain jumps, or gaps between assets.

Pre-buffer the Bridge asset before Song A finishes. A Blob URL may be
used for browser playback, but object URLs and decoded audio buffers
must be released when no longer needed.

------------------------------------------------------------------------

# 6. UX/UI Design Specification

## 6.1 Visual Direction

The interface should be inspired by the clarity and polish of Apple
Music while maintaining an original Bridge identity.

Design characteristics:

-   Premium, modern music-player aesthetic.
-   Strong typography and clear hierarchy.
-   Large album artwork and focused Now Playing area.
-   Clean surfaces and restrained visual effects.
-   Responsive behavior across desktop and mobile browsers.
-   Dark and light themes.
-   Functional controls should remain visually obvious.
-   Avoid decorative complexity that competes with playback information.

Apple Music is a visual reference, not an instruction to reproduce
proprietary branding or exact layouts.

## 6.2 Layout Structure

### Desktop

-   Main navigation/sidebar.
-   Main content area.
-   Persistent bottom player.
-   Queue panel or drawer.
-   Bridge Inspector accessible without losing playback context.

Suggested navigation:

-   Home
-   Library
-   Playlists
-   Bridge History
-   Settings

### Mobile

-   Compact navigation.
-   Persistent mini-player.
-   Full-screen Now Playing view.
-   Queue as a bottom sheet or dedicated panel.
-   Bridge Studio optimized for narrow screens.

## 6.3 Primary Screens

### Home

-   Recently played.
-   Recently added.
-   Favorites.
-   Playlists.
-   Continue listening.
-   A clear route into the demo playlist.

### Library

-   Track list or responsive track cards.
-   Import action.
-   Search and sorting where implemented.
-   Track metadata and artwork.

### Now Playing

-   Artwork.
-   Track title, artist, and album.
-   Playback timeline.
-   Play/pause, previous, next.
-   Volume.
-   Shuffle and repeat.
-   Queue access.
-   Bridge status.

### Queue

-   Current track.
-   Next track.
-   Remaining queue.
-   Reorder and remove actions.
-   Clear queue.
-   Shuffle behavior.

### Bridge Studio

-   Song A and Song B.
-   Analysis summary.
-   Transition plan.
-   Duration/style/energy/instrument settings.
-   Generate or regenerate.
-   Preview.
-   Generation progress and error states.

### Bridge History

-   Source pair.
-   Generated bridge preview.
-   Date/status where available.
-   Generator source.
-   Replay, regenerate, and delete actions.

### Settings

-   Playback preferences.
-   AI generation preferences.
-   Library and cache management.
-   Appearance.
-   Privacy and cloud settings when cloud functionality exists.

## 6.4 Interaction Principles

-   Every interactive control must have hover, focus, active, disabled,
    and loading states where applicable.
-   Preserve playback while navigating between screens.
-   Avoid unnecessary confirmation dialogs for reversible actions.
-   Show honest progress for asynchronous AI generation.
-   Do not show a Bridge as ready until the asset is actually playable.
-   Use skeletons for initial loading and meaningful empty/error states.
-   Support keyboard focus and reduced-motion preferences.
-   Use accessible labels and sufficient contrast.

## 6.5 Status Language

Suggested user-facing statuses:

-   Analyzing tracks
-   Preparing transition
-   Generating Bridge
-   Bridge ready
-   Playing Bridge
-   Using MIDI fallback
-   Transition unavailable
-   Preparing next track

Do not display "AI generated" for a MIDI/FluidSynth fallback.

------------------------------------------------------------------------

# 7. Technical Architecture

## 7.1 Architecture Overview

The Hackday build is browser-first and uses two VPS nodes.

``` text
                         USERS / JUDGES
                               |
                               v
                    Public Web Application
                       React + Vite
                               |
                         HTTPS / REST
                               |
                               v
                 VPS 1 — PRIMARY NODE (2 GB)
              +--------------------------------+
              | Caddy / Nginx                  |
              | Static Web Assets              |
              | FastAPI Core API               |
              | PostgreSQL                     |
              | Local Audio / Bridge Storage   |
              | MIDI + FluidSynth Fallback     |
              | Job State / Health Monitoring |
              +---------------+----------------+
                              |
                       Signed URLs / HTTPS
                              |
                              v
                  VPS 2 — TRIAL WORKER (2 GB)
              +--------------------------------+
              | Worker Health / Trigger API    |
              | FFmpeg Segment Processing      |
              | Librosa Audio Analysis         |
              | Hosted AI Provider Client      |
              | Audio Normalization / Validate |
              +--------------------------------+
                              |
                              v
                     Hosted AI Music API
```

## 7.2 Architectural Principles

-   Modular monolith for the core backend.
-   Separate worker node for audio analysis and hosted AI orchestration.
-   No local large generative model on the VPS.
-   Keep the primary API and fallback independent of the trial worker.
-   Use local disk storage on VPS 1 for the Hackday build.
-   Do not introduce Redis or a message broker unless measured
    requirements justify them.
-   Preserve adapter boundaries so the client and providers can evolve
    later.

## 7.3 Technology Stack

  Layer                    Technology
  ------------------------ ----------------------------------------------
  Web frontend             React + Vite + TypeScript
  Styling                  Tailwind CSS
  UI components            shadcn/ui and Radix UI as needed
  Client state             Zustand
  Server state / polling   TanStack Query
  Client validation        Zod
  Core backend             Python + FastAPI
  Backend validation       Pydantic
  Database                 PostgreSQL 16
  Audio analysis           Librosa
  Audio processing         FFmpeg
  Audio fallback           MIDI + FluidSynth
  Hosted generation        Hosted AI Music API through provider adapter
  Reverse proxy / TLS      Caddy or Nginx
  Deployment               Docker-based services on two VPS nodes

## 7.4 Platform Strategy

For the Hackday build, the responsive Web App is the primary
deliverable. Native Android and desktop wrappers are deferred.

The architecture should avoid coupling product logic directly to browser
playback implementation. Keep a playback adapter boundary so native
playback can be added later without rewriting the transition planner or
job model.

------------------------------------------------------------------------

# 8. Audio Intelligence and Bridge Generation

## 8.1 Pipeline Overview

``` text
Song A + Song B
      ↓
Audio Segment Retrieval
      ↓
Segment Trimming (FFmpeg)
      ↓
Audio Analysis (Librosa)
      ↓
Transition Planner
      ↓
Hosted AI Music API
      ↓
Audio Rendering / Normalization
      ↓
Output Validation
      ↓
Bridge Asset Storage
      ↓
Pre-buffer in Browser
      ↓
Playback
```

## 8.2 Audio Segment Processing

The revised infrastructure plan proposes analyzing short relevant
segments rather than loading entire songs into the worker.

Initial segment targets:

-   Up to 15 seconds from the outro of Song A.
-   Up to 15 seconds from the intro of Song B.

FFmpeg should trim the segments before analysis. This is intended to
reduce memory and processing cost.

The actual segment selection method must account for track duration,
silence, file format, and whether the relevant musical content occurs
near the expected boundaries.

## 8.3 Audio Analyzer

Initial analysis targets:

-   BPM / tempo estimate.
-   Key and scale estimate where reliable.
-   Energy characteristics.
-   Relevant intro/outro segment information.

Analysis results must include confidence or availability information
where possible. Key detection and chord inference can be uncertain,
especially for complex, noisy, or percussive audio.

Cache analysis results by track identity, source asset version, and
analyzer version.

## 8.4 Transition Planner

The planner derives a structured transition plan from both tracks.

Potential plan fields:

-   Source track IDs.
-   Source segment references.
-   BPM estimates.
-   Key/scale estimates.
-   Energy direction.
-   Target duration.
-   Style.
-   Instrument choices.
-   Prompt or generation parameters.
-   Planner version.

BPM and key matching alone do not guarantee a coherent musical
transition. Listening tests are required.

## 8.5 Hosted AI Provider

The Hackday implementation uses a hosted AI music API. No large
generative audio model should run on either 2 GB VPS.

Use a provider abstraction so the application does not depend on one
provider's request format.

Suggested interface:

``` python
class MusicGenerationProvider:
    async def generate(self, request): ...
    async def get_status(self, job_id): ...
    async def cancel(self, job_id): ...
    async def get_result(self, job_id): ...
```

Provider-specific implementation must handle:

-   Authentication secrets.
-   Request and response validation.
-   Timeouts.
-   Rate limits.
-   Retry policy.
-   Provider errors.
-   Output retrieval.
-   Usage and cost tracking where available.

The provider must be evaluated for actual ability to produce a useful
transition from the supplied musical context. If it accepts only text
prompts and cannot use source audio or derived musical constraints
effectively, the product must not claim that it has directly conditioned
generation on both full songs.

## 8.6 MIDI / FluidSynth Fallback

The primary VPS hosts a deterministic fallback:

1.  Transition Planner produces a basic musical structure.
2.  MIDI events are generated from the plan.
3.  FluidSynth renders MIDI using an available SoundFont.
4.  The rendered audio is validated and stored or streamed.

This fallback provides a predictable instrumental transition path. It is
not equivalent in quality or musical expressiveness to hosted AI
generation.

The UI must clearly identify it as **MIDI fallback** or **FluidSynth
fallback**.

## 8.7 Audio Normalization and Validation

The revised plan specifies normalized output as:

``` bash
ffmpeg -i input_audio \
  -ar 44100 \
  -ac 2 \
  -b:a 192k \
  output_audio
```

Validate:

-   File exists and is readable.
-   Duration is within permitted bounds.
-   Audio stream is present.
-   Output is stereo where required.
-   Sample rate is 44.1 kHz for the normalized output.
-   No corrupt or empty output.
-   No unexpected clipping or extreme loudness.
-   Output is playable by the target browser.

The exact codec/container should be selected based on browser support
and tested end-to-end.

## 8.8 Job Lifecycle

Suggested states:

``` text
queued
processing
completed
failed
cancelled
expired
```

Each job must include:

-   Job ID.
-   User/session or demo ownership.
-   Source pair.
-   Transition parameters.
-   Provider.
-   Creation and update timestamps.
-   Status.
-   Error summary.
-   Result asset reference.
-   Generation/cache metadata.

Implement timeout, bounded retry, cancellation where supported,
duplicate prevention, and stale-result protection.

------------------------------------------------------------------------

# 9. Backend, Data Model, and API

## 9.1 Core Data Entities

The Hackday schema can be intentionally smaller than the eventual
product schema.

  -----------------------------------------------------------------------
  Entity                              Purpose
  ----------------------------------- -----------------------------------
  `tracks`                            Track metadata and stable identity

  `track_assets`                      Audio file location, format, and
                                      asset metadata

  `audio_analyses`                    BPM, key/scale, energy, segment
                                      analysis, analyzer version

  `transition_plans`                  Planned musical transition between
                                      a pair

  `bridge_jobs`                       Asynchronous generation job and
                                      lifecycle

  `bridge_assets`                     Generated or fallback audio asset

  `playlists`                         Playlist metadata

  `playlist_tracks`                   Ordered playlist membership

  `playback_history`                  Playback records, if included

  `user_settings`                     Preferences, if authentication is
                                      included
  -----------------------------------------------------------------------

Use UUIDs for stable entity identifiers. A local file path is a storage
locator, not a globally stable track identity.

## 9.2 Suggested Core Schema Fields

### tracks

-   `id`
-   `title`
-   `artist`
-   `album`
-   `duration_ms`
-   `artwork_url` or artwork reference
-   `source_type`
-   `created_at`
-   `updated_at`

### track_assets

-   `id`
-   `track_id`
-   `storage_path`
-   `mime_type`
-   `file_size`
-   `checksum`
-   `sample_rate`
-   `channels`
-   `created_at`

### audio_analyses

-   `id`
-   `track_id`
-   `asset_version`
-   `analyzer_version`
-   `bpm`
-   `key`
-   `scale`
-   `energy_data`
-   `segment_metadata`
-   `created_at`

### transition_plans

-   `id`
-   `source_track_id`
-   `target_track_id`
-   `duration_seconds`
-   `style`
-   `energy_curve`
-   `instruments`
-   `plan_payload`
-   `planner_version`
-   `created_at`

### bridge_jobs

-   `id`
-   `transition_plan_id`
-   `provider`
-   `status`
-   `progress`
-   `error_code`
-   `error_message`
-   `result_asset_id`
-   `created_at`
-   `updated_at`

### bridge_assets

-   `id`
-   `source_track_id`
-   `target_track_id`
-   `job_id`
-   `storage_path`
-   `duration_seconds`
-   `mime_type`
-   `generator_source`
-   `generation_parameters_hash`
-   `created_at`

Add database constraints and indexes for source pair lookup, job status,
and cache matching.

## 9.3 API Conventions

-   Prefix API routes with `/api/v1`.
-   Use JSON for metadata and job control.
-   Use signed URLs or protected file endpoints for audio transfer.
-   Return consistent error structures.
-   Validate all inputs server-side.
-   Enforce ownership or demo-session authorization for private assets.
-   Do not expose worker secrets in client responses.

## 9.4 Suggested API Endpoints

### Library and Tracks

-   `GET /api/v1/library/tracks`
-   `POST /api/v1/library/tracks`
-   `GET /api/v1/library/tracks/{track_id}`
-   `DELETE /api/v1/library/tracks/{track_id}`

### Audio Assets

-   `POST /api/v1/assets/upload`
-   `GET /api/v1/assets/{asset_id}`
-   `GET /api/v1/assets/{asset_id}/download`
-   `DELETE /api/v1/assets/{asset_id}`

### Analysis

-   `POST /api/v1/analysis`
-   `GET /api/v1/analysis/{analysis_id}`

### Bridge Jobs

-   `POST /api/v1/bridge/jobs`
-   `GET /api/v1/bridge/jobs/{job_id}`
-   `POST /api/v1/bridge/jobs/{job_id}/cancel`
-   `GET /api/v1/bridge/assets/{asset_id}`

### Internal Worker Communication

-   `POST /api/v1/internal/bridges/upload`

This internal endpoint must be protected by a server-to-server secret or
stronger service authentication. The worker should download only
authorized source segments through short-lived signed URLs.

## 9.5 Job Coordination

For the Hackday build, PostgreSQL can store job state. The worker can
poll or receive explicit triggers.

The revised plan references PostgreSQL `SKIP LOCKED` for safe job
claiming. Use a transaction to claim jobs so two worker processes do not
process the same job concurrently.

Do not add Redis solely for architectural appearance.

------------------------------------------------------------------------

# 10. Infrastructure and Deployment

## 10.1 Two-VPS Topology

### VPS 1 --- Primary Node

**Resources:** 2 GB RAM + proposed 2 GB swap.

Services:

-   Caddy or Nginx for static Web App and TLS.
-   FastAPI core backend.
-   PostgreSQL 16.
-   Local audio and Bridge storage at `/data/storage`.
-   MIDI and FluidSynth fallback.
-   Job state and health monitoring.
-   Cron keep-alive request to VPS 2.

The revised planning estimate allocates approximately:

  Component                  Planning estimate
  ------------------------ -------------------
  OS and web proxy                    \~300 MB
  PostgreSQL                          \~350 MB
  FastAPI and FluidSynth              \~450 MB

These are estimates from the revised plan, not measured guarantees.
Actual memory use must be measured under concurrent load. Leave headroom
for filesystem cache, spikes, and the operating system.

### VPS 2 --- Trial Worker

**Resources:** 2 GB RAM + proposed 2 GB swap.

Services:

-   Worker HTTP health and trigger API.
-   FFmpeg segment processing.
-   Librosa audio analysis.
-   Hosted AI provider client.
-   Audio rendering, normalization, and validation.

The revised planning estimate is approximately 400 MB for the OS and
Python worker before workload-specific peaks. This must be measured with
real dependencies and jobs.

## 10.2 Local Disk Storage

For the Hackday build, use VPS 1 local disk at:

``` text
/data/storage
```

This avoids the additional memory overhead of running MinIO on a 2 GB
node.

FastAPI can serve files through `FileResponse` or a dedicated
file-serving path with:

-   HTTP Range support.
-   Correct content type.
-   CORS configured for the Web App origin.
-   Authorization or signed access.
-   File-size and path validation.

Do not expose arbitrary filesystem paths.

## 10.3 Swap

The revised plan requires a 2 GB swap file on each VPS before starting
containers.

Swap is a safety margin, not a substitute for sufficient RAM. Heavy
swapping can cause severe latency and make audio jobs unsuitable for
real-time use.

## 10.4 Worker Availability and Trial Sleep

The revised plan proposes:

-   External cron ping from VPS 1 to VPS 2 every 10 minutes.
-   Wake-on-load: VPS 1 sends an asynchronous health request when the
    Web App is opened.
-   Fast-fail: if VPS 2 does not respond within 3 seconds, use the local
    MIDI/FluidSynth fallback.
-   Worker health endpoint such as `/health`.

Example cron entry from the revised plan:

``` cron
*/10 * * * * curl -fsS --max-time 10 https://worker-vps2.domainanda.com/health >/dev/null 2>&1
```

**Operational constraint:** keep-alive requests must comply with the VPS
provider's trial and inactivity policies. A periodic HTTP request may
not prevent platform-level suspension. The system must remain functional
when VPS 2 is actually unavailable.

## 10.5 Worker Communication

1.  VPS 1 creates or assigns a job.
2.  VPS 2 retrieves authorized audio segments using short-lived signed
    download URLs.
3.  VPS 2 performs analysis and calls the hosted AI provider.
4.  VPS 2 normalizes and validates the output.
5.  VPS 2 uploads the completed Bridge to VPS 1.
6.  VPS 1 records the asset and updates the job state.

Protect the internal upload endpoint, for example:

``` text
POST /api/v1/internal/bridges/upload
X-Worker-Secret: <server-side-secret>
```

The secret must never be embedded in frontend code or returned to the
browser.

## 10.6 Deployment Services

Keep the initial deployment limited to the services needed for the demo:

-   Reverse proxy/static web.
-   Core API.
-   PostgreSQL.
-   Worker API and processing environment.
-   Persistent storage directories.

Avoid MinIO, Redis, Kubernetes, and additional observability
infrastructure unless the actual deployment requires them.

------------------------------------------------------------------------

# 11. Security, Privacy, and Content Rights

## 11.1 Security Requirements

-   Use HTTPS for public application traffic.
-   Store API keys and worker secrets only in server-side environment
    variables or secret storage.
-   Validate uploaded file type, size, and metadata.
-   Generate safe storage names; do not trust user-supplied paths.
-   Restrict CORS to the intended application origins.
-   Apply rate limits to upload and generation endpoints.
-   Protect internal worker endpoints.
-   Use short-lived signed URLs for cross-node file access.
-   Enforce access checks before serving user assets.
-   Avoid logging provider secrets, signed URLs, or private file
    contents.
-   Clean up temporary audio files after processing.
-   Validate all provider responses and generated files.

## 11.2 Privacy

-   Explain when audio segments are sent to a hosted AI provider.
-   Send only the audio material required for the requested
    analysis/generation.
-   Do not send user music to an external provider without appropriate
    user awareness and permission.
-   Provide a way to remove uploaded and generated assets where
    persistent user accounts are implemented.
-   Review provider retention, training, and commercial-use terms before
    launch.

## 11.3 Music Rights and Source Policy

Bridge should process audio supplied by the user or audio that the user
is authorized to use.

Do not make unofficial YouTube Music audio extraction a product
dependency. YouTube Music is not open-source, and unofficial
integrations do not grant rights to download, store, extract, or
re-stream its catalog.

For the Hackday demo, use tracks that are free to use under their
applicable licenses or otherwise authorized for the demonstration.

------------------------------------------------------------------------

# 12. Performance and Reliability

## 12.1 Playback Must Not Depend on AI Availability

The player must continue to function when:

-   VPS 2 is sleeping or unavailable.
-   The hosted AI provider is down.
-   A generation job times out.
-   A generated file is invalid.
-   The network is interrupted.

Use a valid cached Bridge, a local MIDI fallback, or continue to the
next track according to the playback policy. Never block the player
indefinitely.

## 12.2 Pre-Warmed Demo Cache

Prepare approximately 4--5 demo tracks with varied musical
characteristics.

Before the live demonstration:

1.  Analyze the tracks.
2.  Generate transitions for each required consecutive pair.
3.  Validate the generated assets.
4.  Store them in `bridge_assets` and on VPS 1 disk.
5.  Confirm each asset can be retrieved and played by the browser.
6.  Verify the cache key matches the exact track pair and generation
    parameters.

A pre-warmed asset can make the transition immediately available at
playback time. This does not mean the underlying generation has zero
latency; it means generation was completed before the demonstration.

## 12.3 Eager Generation

When the queue is created or changes, prepare the transition for the
current track and the effective next target.

Requirements:

-   Avoid generating the same pair repeatedly.
-   Limit concurrent jobs.
-   Cancel or invalidate obsolete jobs.
-   Prioritize the next actual pair.
-   Reuse valid cached results.
-   Do not let background generation starve active playback.

## 12.4 Pre-Buffering

The revised plan proposes downloading the Bridge asset into browser
memory as a Blob URL at least 15 seconds before Song A ends.

The player should:

-   Confirm the asset is fully available before marking it ready.
-   Release Blob URLs and buffers when no longer needed.
-   Handle failed or interrupted downloads.
-   Avoid excessive memory use for long or high-bitrate assets.

## 12.5 Observability

At minimum, record:

-   API errors.
-   Worker health state.
-   Job state changes.
-   Job duration.
-   Provider errors and timeouts.
-   Audio validation failures.
-   Fallback activation.
-   Storage cleanup failures.

Do not log secrets or private audio content.

------------------------------------------------------------------------

# 13. Implementation Plan

The product roadmap and the 12-hour Hackday build are separate planning
horizons. The Hackday scope is a constrained implementation of the
product, not the complete long-term product.

## Phase 0 --- Foundation

-   Create a clean repository and project structure.
-   Initialize React + Vite + TypeScript.
-   Initialize FastAPI backend.
-   Provision both VPS nodes.
-   Configure swap.
-   Configure reverse proxy and HTTPS on VPS 1.
-   Deploy PostgreSQL.
-   Build the worker environment on VPS 2.
-   Configure environment variables and secrets.

**Acceptance:** Web App shell loads; API health endpoint responds;
database is reachable; worker health endpoint is reachable when VPS 2 is
active.

## Phase 1 --- Core Player and Library

-   Implement local audio import.
-   Read available metadata.
-   Implement playback controls.
-   Implement queue operations.
-   Implement shuffle and repeat.
-   Implement current/next track state.
-   Separate natural-end from manual navigation events.

**Acceptance:** Local tracks play reliably; queue controls work; manual
Next and Previous bypass Bridge.

## Phase 2 --- Audio Analysis

-   Implement FFmpeg segment trimming.
-   Extract relevant outro and intro segments.
-   Implement Librosa analysis.
-   Return BPM, key/scale where available, and energy data.
-   Implement analysis caching.
-   Build the initial JSON Transition Planner.

**Acceptance:** A source pair produces a validated analysis response and
transition plan.

## Phase 3 --- Hosted AI Integration

-   Implement provider adapter.
-   Submit a generation request.
-   Poll or receive job status.
-   Retrieve generated audio.
-   Normalize output with FFmpeg.
-   Validate output.
-   Store the completed asset.

**Acceptance:** At least one source pair produces a playable hosted AI
Bridge.

## Phase 4 --- MIDI / FluidSynth Fallback

-   Generate basic MIDI from a transition plan.
-   Render with FluidSynth and an available SoundFont.
-   Normalize and validate the rendered audio.
-   Expose fallback source in metadata.

**Acceptance:** A playable fallback can be generated on VPS 1 when VPS 2
or the hosted provider is unavailable.

## Phase 5 --- Playback Orchestration

-   Implement the Bridge state machine.
-   Implement Latest Target Wins.
-   Implement job invalidation/cancellation.
-   Implement eager generation.
-   Implement cache lookup.
-   Implement pre-buffering.
-   Implement dual-deck playback and micro-crossfade.

**Acceptance:** Natural completion can trigger a valid Bridge; manual
navigation cannot trigger one; stale results cannot play.

## Phase 6 --- Bridge Studio and Inspector

-   Implement pair selection.
-   Display analysis.
-   Display transition plan.
-   Expose initial generation parameters.
-   Implement generation status.
-   Implement preview.
-   Display provider/fallback source.

**Acceptance:** A user can inspect and generate a Bridge for a selected
pair.

## Phase 7 --- Demo Hardening

-   Seed demo tracks.
-   Pre-warm all required transitions.
-   Test browser playback and asset retrieval.
-   Test VPS 2 unavailable behavior.
-   Test manual Next during a Bridge.
-   Test queue changes during generation.
-   Measure memory and CPU.
-   Add cleanup and rate limits.
-   Verify mobile layout.

**Acceptance:** The demo works from a public URL and survives the
planned judge interaction scenarios.

## Phase 8 --- Post-Hackday Product Completion

-   Improve library management.
-   Add playlists and history persistence.
-   Add authentication if cloud functionality requires it.
-   Add cloud storage and cross-device sync if retained in product
    scope.
-   Improve generation quality and provider evaluation.
-   Add richer analysis and transition planning.
-   Evaluate native Android/Desktop wrappers.
-   Add automated tests and release workflows.

------------------------------------------------------------------------

# 14. Hackday 12-Hour Execution Plan

**Competition window:** 10:30--22:30 WIB, 12 December 2026.

All code subject to the Fresh Code rule must be written after 10:30 WIB
on the event day. Confirm the exact competition rules before the event.

Execution is organized as **phase-gated work packages**. Work inside the
same phase may proceed in parallel, but a phase may start only after the
previous phase's exit criteria are satisfied. This keeps Engine, Backend,
Frontend, and infrastructure work independent while making integration
dependencies explicit.

``` text
P0 Foundation and Contracts
        |
        v
P1 Engine and Backend, parallel
        |
        v
P2 Backend Integration
        |
        v
P3 Frontend Foundation
        |
        v
P4 Product Features, parallel
        |
        v
P5 Full Integration and Hardening
        |
        v
P6 Demo and Submission
        |
        v
P7 Post-Hackday Completion
```

## 14.1 Phase 0: Foundation and Contracts

**Goal:** Establish the repository, shared contracts, infrastructure
skeleton, database foundation, and acceptance baseline before feature
implementation.

### P0-F: Repository and Environment *(Infra & VPS Owner: Irfan)*

- Create the monorepo structure:
  - `frontend/`
  - `backend/`
  - `engine/`
  - `worker/`
  - `infra/`
  - `docs/`
- Configure TypeScript, Python, Docker, environment examples, and local
  development instructions.
- Keep provider credentials, worker secrets, and signing keys in
  server-side environment variables only.
- Provision both VPS nodes, configure 2 GB swap on each node, and prepare
  the `/data/storage` volume.
- Configure the primary reverse proxy, TLS, PostgreSQL 16, and the worker
  environment.

### P0-A: Audio Intelligence Contracts

- Define `AudioAnalysisResult`:
  - BPM and tempo.
  - Key and scale when reliable.
  - Confidence or availability metadata.
  - Energy profile.
  - Intro/outro segment metadata.
  - Analyzer version.
- Define `TransitionPlanPayload`:
  - Source track and segment references.
  - BPM and key estimates.
  - Energy direction.
  - Target duration, style, and instruments.
  - Prompt or generation parameters.
  - Planner version.
- Define analysis, planner, upload, asset, signed URL, and Guest Demo API
  request and response contracts.

### P0-B: Bridge Job Contracts

- Define `transition_plans`, `bridge_jobs`, and `bridge_assets` schemas.
- Define bridge job request and response contracts.
- Define job states: `queued`, `processing`, `completed`, `failed`,
  `cancelled`, and `expired`.
- Define the cache key from the source pair and generation parameters.
- Define the shared frontend store contract:
  - `currentTrack`
  - `nextTrack`
  - `queue`
  - `playbackState`
  - `activeBridgeJob`
  - `activeBridgeAsset`

### P0-C: Demo and Acceptance Baseline

- Prepare 4--5 license-safe demo tracks and an available SoundFont (`.sf2`).
- Confirm FFmpeg compatibility and hosted AI provider access.
- Separate required P0 behavior from deferrable P1 and P2 features.
- Publish the initial unit, integration, end-to-end, listening, and
  Definition of Done checklists.

### Phase 0 Exit Criteria

- The repository skeleton and local environment are operational.
- Shared analysis, planner, API, job, and frontend-store contracts are
  frozen for the Hackday build.
- Shared bootstrap, migration, dependency-lock, and store ownership is
  explicitly assigned.
- Both VPS nodes can expose health endpoints.

## 14.2 Phase 1: Engine and Backend

**Goal:** Build the core domains in parallel while keeping file ownership
inside the work packages below.

### P1-A: Audio Intelligence and Library *(Owner: Arya --- Remaining Package)*

**Engine (`engine/analyzer.py`, `engine/planner.py`):**

- Trim up to 15 seconds from Song A's outro and Song B's intro.
- Handle short tracks, boundary silence, and incomplete audio safely.
- Analyze BPM, reliable key/scale estimates, confidence, and energy.
- Build a deterministic JSON Transition Planner from pair analysis and
  user settings.
- Version analyzer output and planner output.

**Backend (`backend/models/library.py`, `backend/routers/library.py`,
`backend/routers/assets.py`, `backend/routers/analysis.py`,
`backend/routers/demo.py`):**

- Implement `tracks`, `track_assets`, `audio_analyses`, `playlists`, and
  `playlist_tracks` schemas.
- Implement local audio upload, validation, checksum generation, and
  metadata extraction with graceful missing-metadata handling.
- Serve local assets from `/data/storage` with correct content type,
  authorization, and HTTP Range support returning `206 Partial Content`.
- Issue short-lived signed segment URLs for the trial worker.
- Implement `/api/v1/library/*`, `/api/v1/assets/*`, and
  `/api/v1/analysis/*` endpoints.
- Implement Guest Demo playlist seeding and a read-only demo session.

### P1-B: Hosted AI and Worker *(Owner: Irfan)*

**Engine (`engine/ai_provider.py`, `engine/normalizer.py`):**

- Implement the `MusicGenerationProvider` adapter for submitting jobs,
  polling status, cancelling where supported, and retrieving audio.
- Handle authentication, timeouts, bounded retries, rate limits, provider
  errors, and usage or cost metadata where available.
- Normalize generated audio to 44.1 kHz, stereo, and 192 kbps with FFmpeg.
- Validate duration, stream presence, non-empty output, clipping, and
  browser playability.

**Worker (`worker/`, `backend/routers/internal.py`):**

- Build the VPS 2 HTTP worker with `/health` and a job execution runner.
- Download authorized source segments through short-lived signed URLs.
- Implement `POST /api/v1/internal/bridges/upload` protected by a
  server-side `X-Worker-Secret` or stronger service authentication.
- Configure production CORS, rate limiting, and temporary-file cleanup.

### P1-C: MIDI Fallback and Job Orchestration *(Owner: Yordan)*

**Engine (`engine/midi_fallback.py`):**

- Convert the shared Transition Plan into deterministic harmonic chord and
  melody events.
- Render MIDI locally on VPS 1 with FluidSynth and an installed SoundFont.
- Pass rendered audio through the shared normalizer and validator.
- Record MIDI/FluidSynth as the honest generator source.

**Backend (`backend/models/bridge.py`,
`backend/routers/bridge_jobs.py`, `backend/services/orchestrator.py`):**

- Implement `transition_plans`, `bridge_jobs`, and `bridge_assets` schemas.
- Implement bridge job creation, status, cancellation, and asset access
  endpoints.
- Claim jobs with PostgreSQL `SKIP LOCKED` so concurrent workers cannot
  process the same job.
- Reuse cached assets only when both source pair and generation parameter
  hash match.
- Implement server-side stale-job invalidation under Latest Target Wins.
- Probe the trial worker with a 3-second timeout and immediately route to
  the local MIDI fallback when the worker or hosted provider fails.

### Phase 1 Exit Criteria

The following paths are testable independently:

``` text
Upload -> Analyze -> Plan

Plan -> Hosted AI -> Normalize -> Validate

Plan -> MIDI -> FluidSynth -> Normalize -> Validate
```

- Core unit tests pass.
- Shared contracts have not changed without updating every consumer.
- Provider errors, worker failure, and invalid output have explicit
  fallback or error behavior.

## 14.3 Phase 2: Backend Integration

**Goal:** Combine the Phase 1 packages into one deployable backend.

1. Register every model in the database metadata.
2. Create and apply the database schema in an agreed migration sequence.
3. Register the library, analysis, demo, bridge, and internal routers.
4. Connect upload to track assets, analysis, transition planning, bridge
   jobs, worker execution, and bridge assets.
5. Validate the upload-to-analysis-to-plan flow.
6. Validate hosted AI generation through the trial worker.
7. Simulate worker and provider failure and verify the local fallback.
8. Verify cache hit, cache miss, stale-job invalidation, and Latest Target
   Wins behavior.
9. Seed the Guest Demo playlist, analyze its tracks, and create a
   transition plan for every required consecutive pair.
10. Deploy the primary node, database, worker, and HTTPS reverse proxy.
11. Run public smoke tests, including the fallback path with the worker
    unavailable.

### Phase 2 Exit Criteria

- One upload request produces a track, asset, analysis, and transition
  plan.
- One bridge job produces a playable hosted AI asset.
- Worker unavailability produces a playable fallback asset.
- All routes are registered and protected as specified.
- The public API and health endpoints are reachable.

## 14.4 Phase 3: Frontend Foundation

**Goal:** Establish the shared client, state, UI primitives, and app shell
before feature teams build against them.

- Create the typed REST client with consistent loading, error, and retry
  behavior.
- Implement the shared Zustand store contract and its library, queue,
  playback, and bridge actions.
- Build shared UI primitives with accessible focus, loading, empty, error,
  disabled, and reduced-motion states.
- Build the responsive app shell:
  - Desktop sidebar.
  - Compact mobile navigation.
  - Persistent player and queue slots.
  - Dark and light themes.
  - Route registry for Home, Library, Playlists, Demo, Player, Studio,
    Inspector, and History.
- Ensure navigation preserves playback.

### Phase 3 Exit Criteria

- Every planned route can be loaded.
- Both themes function.
- Mobile navigation opens and closes.
- The REST client can retrieve the seeded demo data.
- The shared store can be consumed by every feature package.

## 14.5 Phase 4: Product Features

**Goal:** Build the product surfaces in parallel against the frozen Phase
2 API and Phase 3 frontend contracts.

### P4-A: Home, Library, Playlists, and Guest Demo *(Owner: Arya --- Remaining Package)*

- Build Home with a clear demo route, recently played, recently added,
  favorites, and playlists.
- Build Library with browser file import, upload progress, responsive track
  views, artwork fallback, metadata, search, sorting, and missing metadata
  handling.
- Allow tracks to be played immediately or added to the queue.
- Build playlist creation, renaming, deletion, queue save, and add-to-
  queue workflows.
- Build the One-Click Guest Demo entry point without a complicated login.

### P4-B: Player, Queue, and Bridge History *(Owner: Yordan)*

- Build the dual-deck Web Audio player using `AudioContext` and
  `GainNode` with an approximately 2-second micro-crossfade.
- Pre-buffer Bridge assets as Blob URLs at least 15 seconds before Song A
  ends and release Blob URLs and decoded buffers when no longer needed.
- Build persistent Now Playing for desktop and a full-screen mobile view.
- Build play, pause, previous, next, seek, volume, shuffle, Repeat One,
  Repeat All, current track, next track, queue, and Bridge readiness UI.
- Build the Queue drawer or mobile bottom sheet with reorder, remove,
  clear, shuffle, and repeat behavior.
- Build Bridge History with source pair, generator source, replay,
  regenerate, delete, and available date or status metadata.

### P4-C: Bridge Studio and AI Transition Inspector *(Owner: Irfan)*

- Build the Bridge Studio pair selector, analysis summary, transition
  plan, duration, style, energy curve, and instrument controls.
- Build generate, regenerate, progress, error, preview, and honest source
  label behavior.
- Build the AI Transition Inspector with BPM, key/scale, energy, transition
  direction, duration, job status, cache status, and live or cached result
  information for both tracks.
- Never present unavailable or estimated analysis as a verified fact.

### Phase 4 Exit Criteria

- Guest Demo can populate the queue and start playback.
- A Library track can be played or queued.
- The Player follows track and queue changes.
- Bridge Studio can create a job and preview a completed result.
- Inspector telemetry matches the backend job state.
- Navigation never interrupts playback.

## 14.6 Phase 5: Full Integration and Hardening

**Goal:** Validate the complete product and remove blockers before the
judging window.

### Playback Rules

- A Bridge plays only after natural completion, with autoplay enabled,
  for a different next target, and only when the asset belongs to that
  target.
- Manual Next, Previous, and seek-to-end at or above 99% bypass Bridge
  playback.
- Autoplay off stops at the end of the current track.
- Repeat One repeats the same track without a Bridge.
- Repeat All may use a Bridge between different tracks, including
  last-to-first.
- Queue edits and shuffle update the effective target and invalidate
  obsolete work.
- Next during a Bridge stops it immediately and follows the latest queue.
- A stale Bridge can never play.

### Reliability and Audio Quality

- Test worker loss, provider failure, provider timeout, invalid output,
  interrupted downloads, and network interruption.
- Verify valid cache use, local fallback, and no indefinite playback
  blocking.
- Verify normalization, duration, stream, stereo, browser playability, and
  non-empty output.
- Listen to every demo transition for musical continuity, gaps, clipping,
  sudden loudness changes, and appropriate duration.

### Security and Operations

- Enforce HTTPS, production CORS, upload type and size limits, safe
  storage paths, rate limits, access checks, short-lived signed URLs, and
  protected internal endpoints.
- Do not log secrets, signed URLs, or private audio content.
- Clean temporary files after processing.
- Measure RAM, CPU, and swap on both VPS nodes and limit concurrent
  generation jobs.
- Check mobile layouts, keyboard focus, contrast, both themes, and
  reduced-motion behavior.

### Phase 5 Exit Criteria

- The complete demo flow works without manual repair.
- All playback rules pass their focused checks.
- Worker failure does not block playback.
- The main browser flow produces no console errors.
- Mobile layouts remain usable.
- Every demo asset is validated.

## 14.7 Phase 6: Demo and Submission

**Goal:** Prepare the public demonstration, documentation, and fallback
submission material.

1. Generate, normalize, validate, store, and browser-test every required
   consecutive demo Bridge.
2. Confirm the pre-warmed cache key matches the exact source pair and
   generation parameters.
3. Verify the public URL, TLS, primary health, worker health, Guest Demo,
   cache hits, and fallback behavior.
4. Finalize the README, setup guide, architecture overview, API overview,
   demo instructions, known limitations, and submission notes.
5. Run the judge walkthrough on desktop and mobile:
   - Open the public application.
   - Start the Guest Demo.
   - Identify the current and next track.
   - Observe Bridge preparation.
   - Allow natural completion and hear the Bridge.
   - Manually skip and confirm no Bridge plays.
   - Inspect BPM, key, energy, job status, and generator source.
   - Demonstrate the fallback path.
6. Record a 2--3 minute backup video showing Guest Demo, natural Bridge
   playback, manual skip, MIDI fallback, and the Inspector.
7. Submit all required material before 22:30 WIB.

### Phase 6 Exit Criteria

The Hackday Definition of Done in Section 16 is complete, the public URL
is stable, the backup video is playable, and submission is complete.

## 14.8 Phase 7: Post-Hackday Completion

Deferred from the competition but ordered for continued product work:

1. Stabilize library management, playlists, and playback history.
2. Add authentication where cloud functionality requires it.
3. Add cloud storage and cross-device synchronization if retained in
   product scope.
4. Add multiple AI generation providers and provider comparison.
5. Improve harmonic analysis and transition planning.
6. Add advanced Bridge editing and richer playback analytics.
7. Evaluate native Android and desktop wrappers.
8. Expand automated test coverage and add CI and release workflows.

## 14.9 Conflict-Free Repository Ownership Map

``` text
bridge/
├── infra/                           # P0-F  - Compose, proxy, VPS and deploy scripts
├── worker/                          # P1-B  - VPS 2 health and job execution
├── engine/
│   ├── ai_provider.py               # P1-B  - Hosted AI Music API adapter
│   ├── normalizer.py                # P1-B  - Shared FFmpeg normalizer and validator
│   ├── analyzer.py                  # P1-A  - Segment trimmer and Librosa analyzer
│   ├── planner.py                   # P1-A  - Deterministic Transition Planner
│   └── midi_fallback.py             # P1-C  - MIDI generator and FluidSynth renderer
├── backend/
│   ├── core/ & db.py                # P0    - One assigned owner locks shared foundation
│   ├── models/library.py            # P1-A  - Tracks, assets, analyses, playlists
│   ├── models/bridge.py             # P1-C  - Plans, jobs, generated assets
│   ├── routers/internal.py          # P1-B  - Protected worker upload
│   ├── routers/library.py           # P1-A  - Library, assets, analysis, and demo
│   ├── routers/bridge_jobs.py       # P1-C  - Bridge jobs and assets
│   └── services/orchestrator.py     # P1-C  - Claiming, cache, stale jobs, fast-fail
└── frontend/src/
    ├── api/ & stores/               # P3    - One assigned owner locks shared contracts
    ├── components/layout/           # P3    - App shell, navigation, theme provider
    ├── features/demo/ & library/    # P4-A  - Guest Demo, Home, Library, Playlists
    ├── features/player/ & queue/    # P4-B  - Dual-deck player, Now Playing, Queue, History
    └── features/studio/ & inspector/# P4-C  - Bridge Studio and AI Transition Inspector
```

## 14.10 Shared File and Merge Rules

1. The Phase 0 contract freeze is authoritative for the Hackday build.
2. One named contributor owns `backend/core/`, `backend/db.py`, the
   frontend API client, and the shared Zustand store at a time.
3. One contributor owns the database migration sequence. Model owners
   provide schema requirements before migrations are generated.
4. Feature packages export components and actions instead of editing the
   shared app shell, route registry, API client, or store.
5. Dependency lockfiles are updated by one contributor at a time and
   committed separately from feature work.
6. A contract change requires updating its producer and every consumer in
   the same phase or marking the change as an explicit integration task.
7. Work in the same phase may proceed in parallel, but the next phase
   cannot start until the current phase exit criteria are satisfied.

## 14.11 Cross-Phase Integration Contracts

Only three narrow interfaces connect the work packages:

1. **Analyzer/Planner -> Orchestrator and Generation Engines:**
   - `analyze_segment(audio_path) -> AudioAnalysisResult`
   - `build_transition_plan(song_a, song_b, params) -> TransitionPlanPayload`
   - Both the hosted AI provider and MIDI fallback consume the same plan.
2. **Job Orchestrator <-> Trial Worker:**
   - The orchestrator checks `GET <VPS2_URL>/health` with a 3-second
     timeout.
   - A healthy worker claims and runs a job using signed segment URLs and
     uploads normalized audio through the protected internal endpoint.
   - An unhealthy worker causes the orchestrator to invoke the local
     `render_midi_fallback(plan)` path.
3. **Shared Frontend Store <-> Feature Modules:**
   - The shared Zustand contract lets Library and Demo start playback, the
     Player drive the dual-deck graph and queue transitions, and Studio
     and Inspector display live job and analysis telemetry without
     editing each other's component files.

## 14.12 Revised Phase Schedule

| Time (WIB) | Phase | Parallel work packages | Ownership | Exit gate |
| :--- | :--- | :--- | :--- | :--- |
| **13:30--14:15** | **P0: Foundation and Contracts** | Repository and infrastructure; audio intelligence contracts; bridge job and frontend-store contracts; demo and acceptance baseline. | **Irfan** (VPS/Infra & Repo Bootstrap); **Arya & Yordan** (Review/Sign-off Contracts) | Repository, environments, shared contracts, ownership, and health endpoints are ready. |
| **14:15--16:45** | **P1: Engine and Backend** | P1-A audio intelligence and library; P1-B hosted AI and worker; P1-C MIDI fallback and job orchestration. | **Irfan** (`P1-B` + VPS); **Yordan** (`P1-C`); **Arya** (`P1-A` --- remaining) | Upload-to-plan, hosted AI, and MIDI fallback paths are independently testable. |
| **16:45--17:45** | **P2: Backend Integration** | Schema and router registration; upload-to-job flow; worker and fallback flow; cache and stale-job checks; Guest Demo seed; early deployment. | **Irfan** (VPS 1 & VPS 2 Deploy, TLS, Worker Link); **All** (Router/DB integration) | The public backend runs upload, analysis, generation, fallback, and demo paths. |
| **17:45--20:15** | **P3--P4: Frontend and Product Features** | P3 shared client, store, UI primitives, shell, themes, and routes; P4-A library surfaces; P4-B player and queue; P4-C Studio and Inspector. | **Irfan** (`P4-C`); **Yordan** (`P4-B`); **Arya** (`P3` & `P4-A` --- remaining) | The complete Guest Demo-to-Player flow works and all product views consume real APIs. |
| **20:15--21:30** | **P5: Integration and Hardening** | Playback rules; outage and fallback tests; audio quality and listening tests; security; mobile and accessibility; resource measurement. | **Irfan** (VPS Outage/Fallback, RAM/Swap, CORS, Rate Limit); **Arya & Yordan** (Playback Rules, UI/Mobile, E2E) | The full demo flow passes without manual repair and worker failure cannot block playback. |
| **21:30--22:30** | **P6: Demo and Submission** | Pre-warmed cache; public URL verification; README and submission notes; judge walkthrough; backup video; final submission. | **Irfan** (Pre-warmed Cache & Public URL Stability); **Arya & Yordan** (Walkthrough, Backup Video & Unstop Submit) | Definition of Done is complete, public URL is stable, and submission is finished. |

## 14.13 Scope Control

If time is running out, prioritize in this order:

1. Local audio playback.
2. Queue and manual skip correctness.
3. One working transition path.
4. MIDI fallback.
5. Pre-warmed demo cache.
6. Visible Bridge status and Inspector.
7. Visual polish.
8. Nonessential library and history features.

Do not sacrifice playback correctness or the fallback path to complete
secondary screens.

---

# 15. Testing Strategy

## 15.1 Unit Tests

-   Playback state transitions.
-   Natural-end versus seek behavior.
-   Queue target selection.
-   Repeat and shuffle behavior.
-   Latest Target Wins.
-   Cache key generation.
-   Transition plan validation.
-   Audio metadata validation.
-   Job state transitions.
-   Provider response parsing.

## 15.2 Integration Tests

-   Upload and retrieve audio assets.
-   FFmpeg segment trimming.
-   Librosa analysis response.
-   Hosted provider request and result retrieval.
-   MIDI/FluidSynth rendering.
-   Audio normalization.
-   PostgreSQL job claiming with `SKIP LOCKED`.
-   Internal worker upload authentication.
-   Signed URL expiration and authorization.

## 15.3 End-to-End Tests

-   Import a local track and play it.
-   Add tracks to the queue.
-   Let Song A finish naturally and verify the Bridge path.
-   Manually press Next and verify no Bridge plays.
-   Press Previous and verify no Bridge plays.
-   Seek to the end and verify no unintended Bridge.
-   Change the queue during generation and verify stale output is
    ignored.
-   Press Next during Bridge playback and verify immediate navigation.
-   Disable or simulate VPS 2 failure and verify fallback.
-   Play a pre-warmed demo transition.
-   Verify mobile layout and controls.

## 15.4 Manual Audio Quality Tests

Listen to each demo transition and evaluate:

-   Does the Bridge sound like a musical continuation?
-   Does it move plausibly from Song A toward Song B?
-   Is there an audible gap?
-   Is there clipping or a sudden loudness change?
-   Does the Bridge duration feel appropriate?
-   Does the transition remain acceptable at different BPM/key
    combinations?

Do not use successful API responses as a substitute for listening tests.

------------------------------------------------------------------------

# 16. Definition of Done

## 16.1 Hackday Demo DoD

-   [ ] Fresh Code requirements are followed.
-   [ ] Public Web App URL is accessible.
-   [ ] Guest Demo can be opened without complicated login.
-   [ ] Local audio playback works.
-   [ ] Queue and basic playback controls work.
-   [ ] Manual Next and Previous never trigger a Bridge.
-   [ ] Natural completion can trigger a Bridge for a different next
    track.
-   [ ] Queue changes invalidate obsolete generation jobs.
-   [ ] At least one hosted AI Bridge is playable.
-   [ ] MIDI/FluidSynth fallback is playable.
-   [ ] VPS 2 failure does not block playback.
-   [ ] Demo playlist has pre-warmed transition assets.
-   [ ] Bridge assets are pre-buffered before playback.
-   [ ] Inspector displays BPM, key/scale where available, energy curve,
    and generator source.
-   [ ] Audio output is validated and normalized.
-   [ ] Mobile layout is usable.
-   [ ] Backup demo video is recorded.
-   [ ] Final submission is completed before 22:30 WIB.

## 16.2 Product-Level DoD

-   [ ] Library and playlist management are stable.
-   [ ] Playback remains independent of AI availability.
-   [ ] Analysis results are cached and versioned.
-   [ ] Transition planning is deterministic and inspectable.
-   [ ] Provider failures and timeouts are handled.
-   [ ] Fallback generation works.
-   [ ] Stale jobs cannot affect playback.
-   [ ] Audio output passes validation.
-   [ ] User-facing generation status is accurate.
-   [ ] Security and privacy requirements are implemented.
-   [ ] Supported browser behavior is documented and tested.

------------------------------------------------------------------------

# 17. Risks, Constraints, and Validation Items

The following items must be treated as risks or hypotheses until
verified.

  -----------------------------------------------------------------------
  Risk / assumption       Why it matters          Required validation /
                                                  mitigation
  ----------------------- ----------------------- -----------------------
  VPS trial keep-alive    Periodic HTTP traffic   Confirm trial policy;
                          may not prevent         design for worker
                          provider-level sleep.   unavailability
                                                  regardless.

  3-second fast-fail      A 3-second health       Use it only as a worker
                          timeout does not        availability threshold;
                          guarantee AI generation keep generation
                          latency.                asynchronous.

  2 GB RAM per VPS        Python, FFmpeg,         Measure peak RSS and
                          PostgreSQL, and         swap under realistic
                          FluidSynth can exceed   concurrent jobs.
                          estimates under load.   

  Librosa memory target   Memory depends on       Benchmark actual
                          sample rate, decoding,  15-second trimmed
                          dependencies, and       segments in the
                          analysis method.        deployed container.

  Hosted AI transition    Text-to-audio           Test real pairs early;
  quality                 generation may not      inspect provider
                          condition effectively   capabilities and listen
                          on both tracks.         to outputs.

  Hosted AI latency and   Generation may exceed   Pre-warm demo assets,
  quota                   the time available      eager-generate, cache,
                          before Song A ends.     and use fallback.

  Browser audio support   Formats and decoding    Test target browsers
                          behavior vary by        and use a known
                          browser.                supported output
                                                  format.

  Browser memory          Blob URLs and decoded   Release resources and
                          buffers can accumulate. test long sessions.

  Seek classification     A fixed 99% threshold   Track seek events
                          may misclassify user    explicitly and test
                          intent.                 edge cases.

  Dual-deck               Incorrect scheduling    Test with real devices
  synchronization         can create gaps or      and tune gain curves.
                          overlaps.               

  Local disk storage      Disk may fill or become Add size limits,
                          unavailable.            cleanup, disk
                                                  monitoring, and backup
                                                  policy appropriate to
                                                  demo.

  Provider                Audio may be sent to an Review provider terms
  rights/retention        external service.       and disclose audio
                                                  transfer.

  Demo cache mismatch     A cache may be invalid  Use deterministic cache
                          if pair or parameters   keys including source
                          differ.                 versions and generation
                                                  parameters.
  -----------------------------------------------------------------------

## 17.1 Explicit Engineering Corrections

-   A cron ping is not a reliable guarantee against provider-level
    auto-sleep.
-   Swap does not make a memory-constrained service equivalent to a
    larger-RAM server.
-   A fast-fail heartbeat only detects worker availability; it does not
    make hosted AI generation instantaneous.
-   Pre-warmed cache provides a ready asset for known demo pairs; it
    does not make live generation zero-latency.
-   BPM and key estimates are uncertain and do not alone prove musical
    compatibility.
-   A generated instrumental is not automatically a valid musical
    bridge.
-   A fallback is a continuity mechanism, not a claim of equivalent AI
    quality.
-   Do not promise a specific RAM footprint until measured in the actual
    deployment.

------------------------------------------------------------------------

# 18. Out of Scope and Future Work

Potential future capabilities, subject to product validation:

-   Native Android playback integration using AndroidX Media3.
-   Desktop packaging through Tauri.
-   Cross-device cloud library and sync.
-   Cloud object storage.
-   Offline downloads.
-   More advanced harmonic and chord analysis.
-   More sophisticated transition planning.
-   Multiple AI generation providers.
-   User accounts and persistent personal libraries.
-   Advanced Bridge editing.
-   More detailed playback history and analytics.

These are not required to complete the browser-first Hackday
demonstration.

------------------------------------------------------------------------

# 19. Glossary

  -----------------------------------------------------------------------
  Term                                Meaning
  ----------------------------------- -----------------------------------
  Song A                              The currently playing outgoing
                                      track.

  Song B                              The next target track.

  Bridge                              The generated instrumental
                                      transition between Song A and Song
                                      B.

  Natural end                         Completion caused by playback
                                      reaching the end of the track.

  Manual skip                         Explicit user action to move to
                                      another track.

  Transition Planner                  Component that derives generation
                                      parameters from track analysis.

  Hosted AI                           External AI music generation
                                      service accessed through an API.

  MIDI fallback                       Deterministic MIDI generation
                                      rendered to audio using FluidSynth.

  Pre-warmed cache                    Bridge assets generated and
                                      validated before they are needed.

  Eager generation                    Starting preparation for the next
                                      pair before the current track ends.

  Pre-buffering                       Downloading/loading an audio asset
                                      before playback needs it.

  Latest Target Wins                  Rule that only the current queue
                                      target may supply the next Bridge.

  Fast-fail                           Short timeout after which the
                                      system chooses a fallback instead
                                      of waiting.

  Dual-deck playback                  Two logical audio playback paths
                                      used to prepare and crossfade
                                      assets.
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## Change Control

This document is the consolidated specification baseline for Bridge. Any
later change to product scope, playback rules, architecture, provider
strategy, infrastructure, or acceptance criteria should update this
document so that implementation and evaluation remain aligned.

-   **v1.2 (12 Dec 2026):** Replaced personal track assignments in Section
    14 with phase-gated work packages, explicit shared-file ownership
    rules, integration contracts, and phase exit criteria.
-   **v1.3 (12 Dec 2026):** Marked project status as **Unfinished** after missing the Hackday Dec Unstop submission window; local prototype and test suite remain intact, while VPS deployment was stopped and removed.
-   **v1.2 (12 Dec 2026):** Assigned **Yordan** to `P1-C` and `P4-B` (matching branch `feat/yordan-p1c-p4b`) and allocated the remaining `P1-A`, `P3`, and `P4-A` packages to **Arya**.
-   **v1.1 (12 Dec 2026):** Updated Section 14 to a Two-Wave Vertical
    Full-Stack execution plan across three engineers, assigning dedicated
    Engine, Backend, and Frontend modules while consolidating VPS 1 & 2
    infrastructure ownership under one work package.

When a decision is not yet validated, record it as an assumption or risk
rather than silently treating it as a guaranteed capability.
