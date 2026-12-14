import type {
  BridgeAsset,
  BridgeJob,
  PlaybackState,
  RepeatMode,
  Track,
} from "@/types/contracts";

export type EndReason =
  | "natural_end"
  | "manual_next"
  | "manual_prev"
  | "seek_to_end"
  | "queue_edit";

export type BridgeStatusLabel =
  | "Idle"
  | "Analyzing tracks"
  | "Preparing transition"
  | "Generating Bridge"
  | "Bridge ready"
  | "Playing Bridge"
  | "Using MIDI fallback"
  | "Transition unavailable"
  | "Preparing next track";

/** Resolve streamable URL across both flat Track contracts and nested TrackResponse payloads. */
export function resolveTrackStreamUrl(track: Track | null | undefined): string | null {
  if (!track) return null;
  return track.stream_url ?? track.asset?.stream_url ?? null;
}

/** Classify whether a user seek near the end (>= 99%) must bypass Bridge playback. */
export function classifySeekIntent(
  targetSeconds: number,
  durationSeconds: number,
): "seek" | "seek_to_end" {
  if (durationSeconds <= 0) return "seek";
  const ratio = targetSeconds / durationSeconds;
  return ratio >= 0.99 ? "seek_to_end" : "seek";
}

/** Deterministic Fisher-Yates shuffle order keeping `currentIndex` anchored at position 0. */
export function buildShuffleOrder(
  queueLength: number,
  currentIndex: number,
  seed: number = Date.now(),
): number[] {
  if (queueLength <= 0) return [];
  const remaining: number[] = [];
  for (let i = 0; i < queueLength; i += 1) {
    if (i !== currentIndex) remaining.push(i);
  }

  let state = (seed ^ 0x9e3779b9) >>> 0;
  for (let i = remaining.length - 1; i > 0; i -= 1) {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    const j = state % (i + 1);
    const tmp = remaining[i];
    remaining[i] = remaining[j];
    remaining[j] = tmp;
  }

  if (currentIndex >= 0 && currentIndex < queueLength) {
    return [currentIndex, ...remaining];
  }
  return remaining;
}

export interface NextTrackResolutionInput {
  queue: Track[];
  currentIndex: number;
  repeatMode: RepeatMode;
  shuffle: boolean;
  shuffleOrder: number[];
}

/** Compute the effective next track index, returning null when no next track exists or Repeat One is active. */
export function resolveNextTrackIndex({
  queue,
  currentIndex,
  repeatMode,
  shuffle,
  shuffleOrder,
}: NextTrackResolutionInput): number | null {
  if (queue.length === 0 || currentIndex < 0 || currentIndex >= queue.length) {
    return null;
  }

  if (repeatMode === "one") {
    return null;
  }

  if (shuffle && shuffleOrder.length === queue.length) {
    const pos = shuffleOrder.indexOf(currentIndex);
    if (pos >= 0 && pos + 1 < shuffleOrder.length) {
      return shuffleOrder[pos + 1];
    }
    if (repeatMode === "all" && queue.length > 1) {
      return shuffleOrder[0] !== currentIndex ? shuffleOrder[0] : shuffleOrder[1] ?? null;
    }
    return null;
  }

  if (currentIndex + 1 < queue.length) {
    return currentIndex + 1;
  }
  if (repeatMode === "all" && queue.length > 1) {
    return 0;
  }
  return null;
}

/** Compute previous track index for manual Previous navigation (always bypasses Bridge). */
export function resolvePreviousTrackIndex({
  queue,
  currentIndex,
  repeatMode,
  shuffle,
  shuffleOrder,
}: NextTrackResolutionInput): number | null {
  if (queue.length === 0 || currentIndex < 0 || currentIndex >= queue.length) {
    return null;
  }

  if (shuffle && shuffleOrder.length === queue.length) {
    const pos = shuffleOrder.indexOf(currentIndex);
    if (pos > 0) return shuffleOrder[pos - 1];
    if (repeatMode === "all") return shuffleOrder[shuffleOrder.length - 1];
    return shuffleOrder[0];
  }

  if (currentIndex > 0) {
    return currentIndex - 1;
  }
  if (repeatMode === "all") {
    return queue.length - 1;
  }
  return 0;
}

/** Enforce Latest Target Wins: verify the asset strictly matches the active outgoing/incoming pair. */
export function isBridgeAssetValidForPair(
  asset: BridgeAsset | null | undefined,
  currentTrack: Track | null | undefined,
  nextTrack: Track | null | undefined,
): boolean {
  if (!asset || !currentTrack || !nextTrack) return false;
  if (currentTrack.id === nextTrack.id) return false;
  return (
    asset.source_track_id === currentTrack.id &&
    asset.target_track_id === nextTrack.id
  );
}

/**
 * A finished fade releases the blob it consumed, but must not clobber a newer
 * pre-buffer that replaced it while the fade was running.
 */
export function resolveConsumedBlobCleanup(
  storedBlobUrl: string | null,
  consumedBlobUrl: string | null,
): { revokeUrl: string | null; clearStoredBlob: boolean } {
  return {
    revokeUrl: consumedBlobUrl && consumedBlobUrl.startsWith("blob:") ? consumedBlobUrl : null,
    clearStoredBlob: storedBlobUrl === consumedBlobUrl,
  };
}

export interface BridgeTriggerCheckInput {
  autoplay: boolean;
  repeatMode: RepeatMode;
  currentTrack: Track | null;
  nextTrack: Track | null;
  activeBridgeAsset: BridgeAsset | null;
  prebufferedBlobUrl: string | null;
  endReason: EndReason;
}

/**
 * Section 5.1 Bridge Trigger Rules:
 * Play Bridge ONLY when Song A finishes naturally, autoplay is ON, next target is a different track,
 * asset matches the current target pair, and the asset is pre-buffered and playable.
 */
export function shouldTriggerBridgeOnEnd({
  autoplay,
  repeatMode,
  currentTrack,
  nextTrack,
  activeBridgeAsset,
  prebufferedBlobUrl,
  endReason,
}: BridgeTriggerCheckInput): boolean {
  if (endReason !== "natural_end") return false;
  if (!autoplay) return false;
  if (repeatMode === "one") return false;
  if (!isBridgeAssetValidForPair(activeBridgeAsset, currentTrack, nextTrack)) {
    return false;
  }
  return Boolean(prebufferedBlobUrl);
}

export interface BridgeStatusInput {
  playbackState: PlaybackState;
  job: BridgeJob | null;
  asset: BridgeAsset | null;
  prebufferedBlobUrl: string | null;
  currentTrack: Track | null;
  nextTrack: Track | null;
  autoplay: boolean;
  repeatMode: RepeatMode;
}

/** Derive honest user-facing status & source badges per Sections 6.4 & 6.5. */
export function getHonestBridgeStatus({
  playbackState,
  job,
  asset,
  prebufferedBlobUrl,
  currentTrack,
  nextTrack,
  autoplay,
  repeatMode,
}: BridgeStatusInput): {
  label: BridgeStatusLabel;
  sourceBadge: "Hosted AI" | "MIDI fallback" | null;
  isReady: boolean;
} {
  if (playbackState === "PLAY_BRIDGE") {
    const sourceBadge =
      asset?.generator_source === "hosted_ai"
        ? "Hosted AI"
        : asset?.generator_source === "fluidsynth_fallback"
          ? "MIDI fallback"
          : null;
    return { label: "Playing Bridge", sourceBadge, isReady: true };
  }

  if (!currentTrack || !nextTrack || !autoplay || repeatMode === "one") {
    return { label: "Idle", sourceBadge: null, isReady: false };
  }

  const validAsset = isBridgeAssetValidForPair(asset, currentTrack, nextTrack) ? asset : null;
  const sourceBadge =
    validAsset?.generator_source === "hosted_ai"
      ? "Hosted AI"
      : validAsset?.generator_source === "fluidsynth_fallback"
        ? "MIDI fallback"
        : null;

  if (validAsset && prebufferedBlobUrl) {
    return {
      label:
        validAsset.generator_source === "fluidsynth_fallback"
          ? "Using MIDI fallback"
          : "Bridge ready",
      sourceBadge,
      isReady: true,
    };
  }

  if (validAsset && !prebufferedBlobUrl) {
    return { label: "Preparing next track", sourceBadge, isReady: false };
  }

  if (job && job.source_track_id === currentTrack.id && job.target_track_id === nextTrack.id) {
    if (job.status === "queued") {
      return { label: "Preparing transition", sourceBadge: null, isReady: false };
    }
    if (job.status === "processing") {
      return {
        label: job.progress < 25 ? "Analyzing tracks" : "Generating Bridge",
        sourceBadge:
          job.generator_source === "fluidsynth_fallback" ? "MIDI fallback" : null,
        isReady: false,
      };
    }
    if (job.status === "failed" || job.status === "cancelled" || job.status === "expired") {
      return { label: "Transition unavailable", sourceBadge: null, isReady: false };
    }
  }

  return { label: "Preparing transition", sourceBadge: null, isReady: false };
}
