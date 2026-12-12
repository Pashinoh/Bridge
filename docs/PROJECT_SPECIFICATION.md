# PROJECT SPECIFICATION --- Bridge

> **Two songs. One continuous musical experience.**

  -----------------------------------------------------------------------
  Metadata                            Value
  ----------------------------------- -----------------------------------
  Product                             Bridge

  Document                            Unified Project Specification

  Version                             1.1

  Specification baseline              Hackday Dec Edition

  Target event                        Hackday Dec, 12 December 2026

  Demo window                         10:30--22:30 WIB

  Primary demo platform               Responsive Web App

  Infrastructure baseline             2 VPS × 2 GB RAM

  AI strategy                         Hosted AI Music API + deterministic
                                      MIDI/FluidSynth fallback

  Status                              Consolidated specification;
                                      implementation details remain
                                      subject to validation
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

To ensure every team member contributes across **Engine, Backend, and
Frontend** without Git merge conflicts while keeping **both VPS nodes
under single-owner operational control**, execution uses a **Two-Wave
Vertical Full-Stack Strategy**:

-   **Wave 1 (Engine + Backend Focus):** All three engineers build
    isolated audio/generation engine modules and their corresponding
    FastAPI + PostgreSQL domains in parallel, while **Irfan** exclusively
    provisions and operates both VPS 1 and VPS 2.
-   **Wave 2 (Frontend + Integration Focus):** Once core APIs and engine
    adapters are wired, all three engineers move into the React frontend
    in parallel, each building the UI views that consume the exact
    backend/engine domain they authored in Wave 1.

## 14.1 Team Roles and Vertical Ownership (3 Engineers)

### Track 1 --- Irfan: VPS Infrastructure (VPS 1 & 2), Hosted AI Engine, Worker API & Studio/Inspector UI

-   **Infrastructure (Exclusive Ownership --- VPS 1 & VPS 2):**
    -   Provision VPS 1 (Primary Node) and VPS 2 (Trial Worker),
        configure 2 GB swap on both nodes, Docker Compose services,
        PostgreSQL 16 container, and `/data/storage` volume.
    -   Configure Caddy/Nginx reverse proxy, HTTPS/TLS, cron keep-alive
        pings to VPS 2, server-side secrets, RAM/CPU monitoring, and
        pre-warmed demo asset deployment.
-   **Engine (`engine/ai_provider.py`, `engine/normalizer.py`):**
    -   Implement the `MusicGenerationProvider` adapter for the Hosted
        AI Music API (submit job, poll status, cancel, fetch audio).
    -   Implement FFmpeg audio normalization (`44.1 kHz`, stereo,
        `192 kbps`) and output stream validation (duration bounds,
        non-empty stream, browser playability).
-   **Backend (`worker/`, `backend/routers/internal.py`):**
    -   Build the VPS 2 HTTP Worker service (`/health` and job execution
        runner) and authorized signed-URL segment downloader.
    -   Implement `POST /api/v1/internal/bridges/upload` protected by
        `X-Worker-Secret`, plus production CORS and rate limiting.
-   **Frontend --- Wave 2 (`frontend/src/features/inspector/`, `frontend/src/features/studio/`):**
    -   Build the **AI Transition Inspector** (BPM of Song A & B,
        key/scale estimates, energy curve, job/cache status, and honest
        `Hosted AI` vs `MIDI/FluidSynth fallback` badge).
    -   Build **Bridge Studio** (pair selector, duration/style/energy/
        instrument parameters, generate/regenerate trigger, and preview
        player).
    -   *(Scoped specifically to two self-contained UI panels so Irfan
        retains bandwidth for evening VPS deployment, TLS verification,
        and demo cache pre-warming.)*

### Track 2 --- Arya: Audio Intelligence Engine, Library/Streaming API & App Shell/Library UI

-   **Engine (`engine/analyzer.py`, `engine/planner.py`):**
    -   Implement FFmpeg segment trimming (up to 15 seconds from Song A
        outro and up to 15 seconds from Song B intro, handling short
        tracks and boundary silence).
    -   Implement Librosa audio analysis (BPM/tempo, key/scale estimate
        with availability/confidence metadata, and energy profile).
    -   Implement the deterministic JSON **Transition Planner** mapping
        pair analysis + user settings into a structured generation plan
        and prompt payload.
-   **Backend (`backend/models/library.py`, `backend/routers/library.py`, `assets.py`, `analysis.py`, `demo.py`):**
    -   Implement schema and CRUD for `tracks`, `track_assets`,
        `audio_analyses`, `playlists`, and `playlist_tracks`.
    -   Implement `/api/v1/library/*`, `/api/v1/assets/*`, and
        `/api/v1/analysis/*`: local audio upload, metadata extraction,
        `/data/storage` streaming with **HTTP Range (`206 Partial
        Content`)** support, and short-lived signed download URLs for
        VPS 2.
    -   Implement the **One-Click Guest Demo** playlist seeding and
        read-only session endpoint.
-   **Frontend --- Wave 2 (`frontend/src/components/layout/`, `frontend/src/features/library/`, `frontend/src/features/demo/`):**
    -   Build the Apple-Music-inspired responsive **App Shell** (desktop
        sidebar, mobile compact navigation, dark/light themes).
    -   Build the **One-Click Guest Demo** entry point, **Home**,
        **Library** (browser file picker local import, track cards/table,
        artwork fallback, search/sort), and **Playlists** views.

### Track 3 --- Yordan: MIDI Fallback Engine, Bridge Job Orchestrator API & Dual-Deck Player/Queue UI

-   **Engine (`engine/midi_fallback.py`):**
    -   Implement the deterministic **MIDI + FluidSynth Fallback
        Engine**: generate harmonic MIDI chord/melody events from the
        JSON Transition Plan and synthesize audio locally on VPS 1 using
        FluidSynth and an installed SoundFont (`.sf2`), piped through the
        shared normalizer/validator.
-   **Backend (`backend/models/bridge.py`, `backend/routers/bridge_jobs.py`, `backend/services/orchestrator.py`):**
    -   Implement schema and endpoints for `transition_plans`,
        `bridge_jobs`, and `bridge_assets` (`POST/GET/cancel
        /api/v1/bridge/jobs`, `GET /api/v1/bridge/assets/{asset_id}`).
    -   Implement PostgreSQL `SKIP LOCKED` job claiming, **Pair-based
        Cache Reuse** (`generation_parameters_hash`), and server-side
        **Stale-Job Invalidation** (*Latest Target Wins*).
    -   Implement the **3-second Fast-Fail** dispatcher: probe VPS 2
        `/health` (3 s timeout); on timeout or provider error, route
        immediately to `midi_fallback.py` on VPS 1 so playback is never
        blocked.
-   **Frontend --- Wave 2 (`frontend/src/features/player/`, `frontend/src/features/queue/`, `frontend/src/features/history/`):**
    -   Build the **Dual-Deck Web Audio Player** (`AudioContext` +
        `GainNode` ~2-second micro-crossfade, Blob URL pre-buffering at
        least 15 seconds before Song A ends, and explicit Blob/buffer
        cleanup).
    -   Enforce all **Playback & State Rules** (Section 5): trigger
        Bridge only on *Natural End* with Autoplay ON and a different
        next track; bypass Bridge on *Manual Next/Previous*, *Repeat
        One*, *Autoplay Off*, and *Seek-to-End (≥99%)*; enforce *Latest
        Target Wins* on queue edits or shuffle.
    -   Build persistent **Now Playing** (bottom bar + mobile
        full-screen), **Queue** drawer/bottom sheet (reorder, shuffle,
        repeat), **Bridge History**, and record the 2--3 minute backup
        demo video.

## 14.2 Conflict-Free Repository Ownership Map

``` text
bridge/
├── infra/                           # Irfan  — Docker Compose, Caddyfile, VPS swap & deploy scripts
├── worker/                          # Irfan  — VPS 2 HTTP worker (/health, job execution client)
├── engine/
│   ├── ai_provider.py               # Irfan  — MusicGenerationProvider adapter (Hosted AI Music API)
│   ├── normalizer.py                # Irfan  — FFmpeg 44.1kHz/stereo/192k normalizer & validator
│   ├── analyzer.py                  # Arya   — FFmpeg 15s outro/intro trimmer & Librosa analyzer
│   ├── planner.py                   # Arya   — Deterministic JSON Transition Planner
│   └── midi_fallback.py             # Yordan — MIDI progression generator & FluidSynth renderer
├── backend/
│   ├── core/ & db.py                # Shared — Initialized together in M0 (config, DB session, schemas)
│   ├── models/library.py            # Arya   — tracks, track_assets, audio_analyses, playlists
│   ├── models/bridge.py             # Yordan — transition_plans, bridge_jobs, bridge_assets
│   ├── routers/internal.py          # Irfan  — POST /api/v1/internal/bridges/upload (X-Worker-Secret)
│   ├── routers/library.py           # Arya   — /library, /assets (HTTP Range), /analysis, /demo
│   ├── routers/bridge_jobs.py       # Yordan — /bridge/jobs, /bridge/assets
│   └── services/orchestrator.py     # Yordan — SKIP LOCKED queue, cache lookup, 3s fast-fail
└── frontend/src/
    ├── api/ & stores/               # Shared — Locked in M0/M2 (REST client, usePlayerStore contract)
    ├── components/layout/           # Arya   — AppShell, Sidebar, MobileNav, ThemeProvider
    ├── features/demo/ & library/    # Arya   — Guest Demo, Home, Library import, Playlists
    ├── features/player/ & queue/    # Yordan — Dual-Deck Web Audio engine, Now Playing, Queue, History
    └── features/studio/ & inspector/# Irfan  — Bridge Studio & AI Transition Inspector
```

## 14.3 Cross-Track Integration Contracts

Only three narrow interfaces connect the tracks:

1.  **Analyzer/Planner → Orchestrator & AI/MIDI Engines (Arya ↔ Yordan &
    Irfan):**
    -   `analyze_segment(audio_path) -> AudioAnalysisResult` and
        `build_transition_plan(song_a, song_b, params) -> TransitionPlanPayload`
        produce a fixed Pydantic/JSON contract consumed identically by
        Irfan's `MusicGenerationProvider` and Yordan's
        `render_midi_fallback(plan)`.
2.  **Job Orchestrator ↔ VPS 2 Worker (Yordan ↔ Irfan):**
    -   Yordan's orchestrator checks `GET <VPS2_URL>/health` (3-second
        timeout). When healthy, VPS 2 claims/runs the job using
        Arya's signed segment URLs and uploads normalized audio to
        Irfan's `POST /api/v1/internal/bridges/upload`; otherwise
        Yordan invokes `render_midi_fallback(plan)` locally on VPS 1.
3.  **Shared Frontend Store ↔ Feature Modules (All Three in Wave 2):**
    -   A single Zustand store contract (`currentTrack`, `nextTrack`,
        `queue`, `playbackState`, `activeBridgeJob`, `activeBridgeAsset`)
        lets Arya trigger playback from Library/Demo, Yordan drive the
        Dual-Deck audio graph and queue transitions, and Irfan display
        live job/analysis telemetry in Studio & Inspector without
        editing the same component files.

## 14.4 Revised Two-Wave Schedule (Active Sprint: 13:30--22:30 WIB)

| Time (WIB) | Milestone | Irfan (VPS 1&2 + AI Engine + Studio/Inspector) | Arya (Audio DSP + Library BE + Shell/Library FE) | Yordan (MIDI Engine + Job BE + Player/Queue FE) |
| :--- | :--- | :--- | :--- | :--- |
| **13:30--14:15** | **M0: Repo & Contracts** | Initialize monorepo skeleton; configure 2 GB swap, Docker, and PostgreSQL 16 on VPS 1 & VPS 2. | Lock DB models (`tracks`, `track_assets`, `audio_analyses`) and `TransitionPlanPayload` JSON schema. | Lock DB models (`transition_plans`, `bridge_jobs`, `bridge_assets`) and `/api/v1/bridge/jobs` contract. |
| **14:15--16:45** | **M1: Wave 1 --- Engine & Backend** | Build `ai_provider.py`, `normalizer.py` (FFmpeg `44.1k/192k`), VPS 2 `/health` & job runner, and `/internal/bridges/upload`. | Build FFmpeg 15s trimmer, Librosa `analyzer.py`, `planner.py`, and `/library`, `/assets` (HTTP Range `206`), signed URLs. | Build `midi_fallback.py` (MIDI + FluidSynth `.sf2`), `orchestrator.py` (`SKIP LOCKED`, cache hash, stale invalidation, 3s fast-fail). |
| **16:45--17:45** | **M2: Backend Integration & Early Deploy** | Deploy PostgreSQL, FastAPI Core, and Worker to VPS 1 & VPS 2 with Caddy + HTTPS; test VPS 1 ↔ VPS 2 upload flow. | Wire analyzer/planner into upload & demo seed flow; expose `/demo` Guest Demo playlist API; seed 4--5 license-safe tracks. | Connect orchestrator end-to-end with VPS 2 worker and local FluidSynth fallback; verify fast-fail switchover. |
| **17:45--20:15** | **M3: Wave 2 --- Frontend Sprint (All 3)** | Build **AI Transition Inspector** & **Bridge Studio** UI; pre-warm and validate all consecutive demo Bridge assets on VPS. | Build responsive **App Shell** (desktop/mobile, dark/light), **One-Click Guest Demo**, **Home**, and **Library** local file import. | Build **Dual-Deck Web Audio Player** (`AudioContext`/`GainNode` crossfade, 15s Blob pre-buffer), **Now Playing**, **Queue**, & **History**. |
| **20:15--21:30** | **M4: Full Merge & Hardening** | Simulate VPS 2 outage (confirm ≤3s fallback), measure RAM/swap under load, enable strict CORS, rate limits, & temp file cleanup. | Verify Guest Demo zero-login entry, local file metadata edge cases, and mobile layout responsiveness across screens. | Test *Natural End* vs *Manual Skip*, *Seek-to-End (≥99%)*, *Next during Bridge*, and rapid queue shuffle (*Latest Target Wins*). |
| **21:30--22:30** | **M5: Backup Video & Submission** | Verify public HTTPS URL stability, pre-warmed cache hits, and VPS health for judging window. | Finalize README/submission notes and run final judge walkthrough checklist on desktop & mobile. | Record 2--3 minute backup demo video showcasing Guest Demo, AI Bridge, MIDI fallback, and Inspector; submit before 22:30 WIB. |

## 14.5 Scope Control

If time is running out, prioritize in this order:

1.  Local audio playback.
2.  Queue and manual skip correctness.
3.  One working transition path.
4.  MIDI fallback.
5.  Pre-warmed demo cache.
6.  Visible Bridge status and Inspector.
7.  Visual polish.
8.  Nonessential library and history features.

Do not sacrifice playback correctness or the fallback path to complete
secondary screens.

------------------------------------------------------------------------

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

-   **v1.1 (12 Dec 2026):** Updated Section 14 to a Two-Wave Vertical
    Full-Stack execution plan across **Irfan**, **Arya**, and
    **Yordan**, assigning each engineer dedicated Engine, Backend, and
    Frontend modules while consolidating VPS 1 & VPS 2 infrastructure
    ownership under **Irfan**.

When a decision is not yet validated, record it as an assumption or risk
rather than silently treating it as a guaranteed capability.
