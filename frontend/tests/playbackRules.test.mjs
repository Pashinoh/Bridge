import assert from "node:assert/strict";
import test from "node:test";
import {
  buildShuffleOrder,
  classifySeekIntent,
  getHonestBridgeStatus,
  isBridgeAssetValidForPair,
  resolveConsumedBlobCleanup,
  resolveNextTrackIndex,
  resolvePreviousTrackIndex,
  resolveTrackStreamUrl,
  shouldTriggerBridgeOnEnd,
} from "../src/features/player/playbackRules.ts";

const tracks = [
  {
    id: "t-1",
    title: "Song A",
    artist: "Artist 1",
    album: "Album 1",
    duration_ms: 180_000,
    artwork_url: null,
    source_type: "demo",
    stream_url: "/api/v1/assets/a1/download",
  },
  {
    id: "t-2",
    title: "Song B",
    artist: "Artist 2",
    album: "Album 2",
    duration_ms: 200_000,
    artwork_url: null,
    source_type: "demo",
    stream_url: "/api/v1/assets/a2/download",
  },
  {
    id: "t-3",
    title: "Song C",
    artist: "Artist 3",
    album: "Album 3",
    duration_ms: 210_000,
    artwork_url: null,
    source_type: "demo",
    stream_url: "/api/v1/assets/a3/download",
  },
];

const validAsset = {
  id: "asset-1",
  source_track_id: "t-1",
  target_track_id: "t-2",
  job_id: "job-1",
  duration_seconds: 12,
  mime_type: "audio/mpeg",
  generator_source: "fluidsynth_fallback",
  generation_parameters_hash: "hash-123",
  audio_url: "/api/v1/bridge/assets/asset-1",
  cached: false,
  created_at: "2026-12-12T14:30:00Z",
};

test("classifySeekIntent treats >= 99% as seek_to_end and 85-95% as normal seek", () => {
  assert.equal(classifySeekIntent(198, 200), "seek_to_end");
  assert.equal(classifySeekIntent(200, 200), "seek_to_end");
  assert.equal(classifySeekIntent(180, 200), "seek");
  assert.equal(classifySeekIntent(190, 200), "seek");
});

test("resolveNextTrackIndex enforces Repeat Off, Repeat One, Repeat All, and Shuffle", () => {
  assert.equal(
    resolveNextTrackIndex({
      queue: tracks,
      currentIndex: 2,
      repeatMode: "off",
      shuffle: false,
      shuffleOrder: [],
    }),
    null,
  );

  // Repeat All wraps last track to first track
  assert.equal(
    resolveNextTrackIndex({
      queue: tracks,
      currentIndex: 2,
      repeatMode: "all",
      shuffle: false,
      shuffleOrder: [],
    }),
    0,
  );

  // Repeat One never exposes a different Bridge target
  assert.equal(
    resolveNextTrackIndex({
      queue: tracks,
      currentIndex: 0,
      repeatMode: "one",
      shuffle: false,
      shuffleOrder: [],
    }),
    null,
  );

  const shuffled = buildShuffleOrder(tracks.length, 0, 42);
  assert.equal(shuffled[0], 0);
  assert.equal(new Set(shuffled).size, tracks.length);
  const nextAfter0 = resolveNextTrackIndex({
    queue: tracks,
    currentIndex: 0,
    repeatMode: "off",
    shuffle: true,
    shuffleOrder: shuffled,
  });
  assert.equal(nextAfter0, shuffled[1]);

  assert.equal(
    resolvePreviousTrackIndex({
      queue: tracks,
      currentIndex: 0,
      repeatMode: "all",
      shuffle: false,
      shuffleOrder: [],
    }),
    2,
  );
});

test("shouldTriggerBridgeOnEnd triggers ONLY on natural_end with valid pre-buffered asset", () => {
  assert.equal(
    shouldTriggerBridgeOnEnd({
      autoplay: true,
      repeatMode: "off",
      currentTrack: tracks[0],
      nextTrack: tracks[1],
      activeBridgeAsset: validAsset,
      prebufferedBlobUrl: "blob:http://localhost:5173/123",
      endReason: "natural_end",
    }),
    true,
  );

  const reasons = /** @type {const} */ ([
    "manual_next",
    "manual_prev",
    "seek_to_end",
    "queue_edit",
  ]);
  for (const reason of reasons) {
    assert.equal(
      shouldTriggerBridgeOnEnd({
        autoplay: true,
        repeatMode: "off",
        currentTrack: tracks[0],
        nextTrack: tracks[1],
        activeBridgeAsset: validAsset,
        prebufferedBlobUrl: "blob:http://localhost:5173/123",
        endReason: reason,
      }),
      false,
    );
  }

  assert.equal(
    shouldTriggerBridgeOnEnd({
      autoplay: false,
      repeatMode: "off",
      currentTrack: tracks[0],
      nextTrack: tracks[1],
      activeBridgeAsset: validAsset,
      prebufferedBlobUrl: "blob:http://localhost:5173/123",
      endReason: "natural_end",
    }),
    false,
  );

  assert.equal(
    shouldTriggerBridgeOnEnd({
      autoplay: true,
      repeatMode: "one",
      currentTrack: tracks[0],
      nextTrack: tracks[1],
      activeBridgeAsset: validAsset,
      prebufferedBlobUrl: "blob:http://localhost:5173/123",
      endReason: "natural_end",
    }),
    false,
  );

  // Stale asset targeting t-2 when nextTrack changed to t-3
  assert.equal(isBridgeAssetValidForPair(validAsset, tracks[0], tracks[2]), false);
  assert.equal(
    shouldTriggerBridgeOnEnd({
      autoplay: true,
      repeatMode: "off",
      currentTrack: tracks[0],
      nextTrack: tracks[2],
      activeBridgeAsset: validAsset,
      prebufferedBlobUrl: "blob:http://localhost:5173/123",
      endReason: "natural_end",
    }),
    false,
  );

  // Not yet pre-buffered in browser memory
  assert.equal(
    shouldTriggerBridgeOnEnd({
      autoplay: true,
      repeatMode: "off",
      currentTrack: tracks[0],
      nextTrack: tracks[1],
      activeBridgeAsset: validAsset,
      prebufferedBlobUrl: null,
      endReason: "natural_end",
    }),
    false,
  );
});

test("consumed blob cleanup releases the consumed URL without clobbering a newer pre-buffer", () => {
  // The stored blob was replaced while the fade ran: revoke the consumed one, keep the new one.
  assert.deepEqual(resolveConsumedBlobCleanup("blob:new", "blob:old"), {
    revokeUrl: "blob:old",
    clearStoredBlob: false,
  });

  // The stored blob is still the consumed one: revoke and clear it.
  assert.deepEqual(resolveConsumedBlobCleanup("blob:same", "blob:same"), {
    revokeUrl: "blob:same",
    clearStoredBlob: true,
  });

  assert.deepEqual(resolveConsumedBlobCleanup(null, null), {
    revokeUrl: null,
    clearStoredBlob: true,
  });

  // Only blob URLs are revoked; remote URLs are left to the browser.
  assert.deepEqual(resolveConsumedBlobCleanup("blob:new", "https://cdn.test/a.mp3"), {
    revokeUrl: null,
    clearStoredBlob: false,
  });
});

test("getHonestBridgeStatus identifies MIDI fallback honestly and waits for pre-buffering", () => {
  const unbuffered = getHonestBridgeStatus({
    playbackState: "PLAYING_SONG",
    job: null,
    asset: validAsset,
    prebufferedBlobUrl: null,
    currentTrack: tracks[0],
    nextTrack: tracks[1],
    autoplay: true,
    repeatMode: "off",
  });
  assert.equal(unbuffered.isReady, false);
  assert.equal(unbuffered.sourceBadge, "MIDI fallback");

  const readyFallback = getHonestBridgeStatus({
    playbackState: "PLAYING_SONG",
    job: null,
    asset: validAsset,
    prebufferedBlobUrl: "blob:http://localhost:5173/abc",
    currentTrack: tracks[0],
    nextTrack: tracks[1],
    autoplay: true,
    repeatMode: "off",
  });
  assert.equal(readyFallback.isReady, true);
  assert.equal(readyFallback.label, "Using MIDI fallback");
  assert.equal(readyFallback.sourceBadge, "MIDI fallback");

  const hostedJob = {
    id: "job-2",
    transition_plan_id: "plan-2",
    source_track_id: "t-1",
    target_track_id: "t-2",
    status: "processing",
    progress: 60,
    provider: "huggingface",
    generator_source: null,
    cached: false,
    error_code: null,
    error_message: null,
    plan: null,
    result_asset: null,
    created_at: "2026-12-12T14:30:00Z",
    updated_at: "2026-12-12T14:30:01Z",
  };
  const generating = getHonestBridgeStatus({
    playbackState: "PLAYING_SONG",
    job: hostedJob,
    asset: null,
    prebufferedBlobUrl: null,
    currentTrack: tracks[0],
    nextTrack: tracks[1],
    autoplay: true,
    repeatMode: "off",
  });
  assert.equal(generating.label, "Generating Bridge");
  assert.equal(generating.isReady, false);
});

test("resolveTrackStreamUrl handles both flat stream_url and nested TrackResponse asset", () => {
  assert.equal(resolveTrackStreamUrl(tracks[0]), "/api/v1/assets/a1/download");
  const nestedTrack = {
    ...tracks[0],
    stream_url: undefined,
    asset: { stream_url: "/api/v1/assets/nested/download" },
  };
  assert.equal(resolveTrackStreamUrl(nestedTrack), "/api/v1/assets/nested/download");
});
