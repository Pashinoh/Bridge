import {
  ChevronUp,
  Disc3,
  ListMusic,
  Pause,
  Play,
  Repeat,
  Repeat1,
  RotateCcw,
  Shuffle,
  SkipBack,
  SkipForward,
  Volume2,
  VolumeX,
} from "lucide-react";
import { usePlayerStore } from "@/stores/usePlayerStore";
import { BridgeStatusPill } from "./BridgeStatusPill";
import { formatSeconds } from "./formatters";
import { getHonestBridgeStatus } from "./playbackRules";
import { playbackController } from "./playerController";
import { usePlayerFeatureStore } from "@/stores/usePlayerFeatureStore";

export function NowPlayingBar() {
  const {
    currentTrack,
    nextTrack,
    playbackState,
    autoplay,
    shuffle,
    repeatMode,
    activeBridgeJob,
    activeBridgeAsset,
    setAutoplay,
    toggleShuffle,
    cycleRepeatMode,
  } = usePlayerStore();

  const {
    currentTimeSeconds,
    durationSeconds,
    volume,
    muted,
    prebufferedBlobUrl,
    queueOpen,
    setQueueOpen,
    setFullScreenOpen,
    errorMessage,
    clearError,
  } = usePlayerFeatureStore();

  const bridgeStatus = getHonestBridgeStatus({
    playbackState,
    job: activeBridgeJob,
    asset: activeBridgeAsset,
    prebufferedBlobUrl,
    currentTrack,
    nextTrack,
    autoplay,
    repeatMode,
  });

  const isPlaying = playbackState === "PLAYING_SONG" || playbackState === "PLAY_BRIDGE";
  const isLoading = playbackState === "LOADING";
  const effectiveDuration =
    durationSeconds > 0
      ? durationSeconds
      : currentTrack
        ? currentTrack.duration_ms / 1000
        : 0;

  return (
    <footer
      aria-label="Persistent music player"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-neutral-200/80 dark:border-neutral-800/90 bg-white/90 dark:bg-neutral-950/90 backdrop-blur-xl text-neutral-900 dark:text-neutral-100"
    >
      {errorMessage && (
        <div className="flex items-center justify-between bg-rose-500/10 border-b border-rose-500/20 px-4 py-1 text-xs text-rose-700 dark:text-rose-300">
          <span className="truncate">{errorMessage}</span>
          <button
            type="button"
            onClick={clearError}
            className="ml-3 font-medium underline hover:opacity-80 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 rounded"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Compact timeline bar at very top of player on mobile & desktop */}
      <div className="px-3 md:px-6 pt-1.5">
        <div className="flex items-center gap-2.5 text-[11px] tabular-nums text-neutral-500 dark:text-neutral-400">
          <span className="w-9 text-right hidden sm:inline">{formatSeconds(currentTimeSeconds)}</span>
          <input
            type="range"
            aria-label="Playback position"
            min={0}
            max={Math.max(1, Math.floor(effectiveDuration))}
            step={0.5}
            value={Math.min(currentTimeSeconds, Math.max(1, effectiveDuration))}
            disabled={!currentTrack}
            onChange={(e) => playbackController.seekTo(Number(e.target.value))}
            className="h-1.5 w-full cursor-pointer accent-rose-500 disabled:cursor-not-allowed disabled:opacity-40"
          />
          <span className="w-9 hidden sm:inline">{formatSeconds(effectiveDuration)}</span>
        </div>
      </div>

      <div className="mx-auto flex max-w-screen-2xl items-center justify-between gap-3 px-3 py-2.5 md:px-6">
        {/* Left: Current & Next Track Info */}
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <button
            type="button"
            onClick={() => setFullScreenOpen(true)}
            disabled={!currentTrack}
            aria-label="Expand Now Playing view"
            className="group relative flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-neutral-200 dark:bg-neutral-800 shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 disabled:opacity-50"
          >
            {currentTrack?.artwork_url ? (
              <img
                src={currentTrack.artwork_url}
                alt={currentTrack.title}
                className="h-full w-full object-cover"
              />
            ) : (
              <Disc3 className="h-6 w-6 text-neutral-500 dark:text-neutral-400" />
            )}
            {currentTrack && (
              <span className="absolute inset-0 flex items-center justify-center bg-black/40 opacity-0 transition-opacity group-hover:opacity-100">
                <ChevronUp className="h-5 w-5 text-white" />
              </span>
            )}
          </button>

          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => currentTrack && setFullScreenOpen(true)}
                className="truncate text-left text-sm font-semibold hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 rounded"
              >
                {playbackState === "PLAY_BRIDGE"
                  ? `Bridge → ${nextTrack?.title ?? "Next Track"}`
                  : currentTrack?.title ?? "No track selected"}
              </button>
              <span className="hidden lg:inline-flex">
                <BridgeStatusPill
                  label={bridgeStatus.label}
                  sourceBadge={bridgeStatus.sourceBadge}
                  isReady={bridgeStatus.isReady}
                  cached={activeBridgeJob?.cached}
                />
              </span>
            </div>
            <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
              {currentTrack
                ? `${currentTrack.artist}${nextTrack ? `  •  Next: ${nextTrack.title}` : ""}`
                : "Import audio or start the Guest Demo"}
            </p>
            <div className="mt-1 lg:hidden">
              <BridgeStatusPill
                label={bridgeStatus.label}
                sourceBadge={bridgeStatus.sourceBadge}
                isReady={bridgeStatus.isReady}
                compact
              />
            </div>
          </div>
        </div>

        {/* Center: Transport Controls */}
        <div className="flex items-center gap-1 sm:gap-2">
          <button
            type="button"
            onClick={toggleShuffle}
            aria-label={shuffle ? "Disable shuffle" : "Enable shuffle"}
            aria-pressed={shuffle}
            className={`hidden sm:inline-flex h-9 w-9 items-center justify-center rounded-full transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 ${
              shuffle
                ? "text-rose-500 bg-rose-500/10"
                : "text-neutral-500 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-white"
            }`}
          >
            <Shuffle className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={() => playbackController.manualPrevious()}
            disabled={!currentTrack}
            aria-label="Previous track"
            className="inline-flex h-9 w-9 items-center justify-center rounded-full text-neutral-700 dark:text-neutral-200 hover:bg-neutral-200/70 dark:hover:bg-neutral-800 disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          >
            <SkipBack className="h-4 w-4 fill-current" />
          </button>

          <button
            type="button"
            onClick={() => void playbackController.togglePlayPause()}
            disabled={!currentTrack || isLoading}
            aria-label={isPlaying ? "Pause" : "Play"}
            className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-neutral-900 text-white dark:bg-white dark:text-neutral-950 shadow-sm hover:scale-105 active:scale-95 transition-transform disabled:opacity-40 disabled:hover:scale-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          >
            {isPlaying ? (
              <Pause className="h-5 w-5 fill-current" />
            ) : (
              <Play className="h-5 w-5 fill-current translate-x-0.5" />
            )}
          </button>

          <button
            type="button"
            onClick={() => playbackController.manualNext()}
            disabled={!currentTrack}
            aria-label="Next track (bypass Bridge)"
            className="inline-flex h-9 w-9 items-center justify-center rounded-full text-neutral-700 dark:text-neutral-200 hover:bg-neutral-200/70 dark:hover:bg-neutral-800 disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          >
            <SkipForward className="h-4 w-4 fill-current" />
          </button>

          <button
            type="button"
            onClick={cycleRepeatMode}
            aria-label={`Repeat mode: ${repeatMode}`}
            className={`hidden sm:inline-flex h-9 w-9 items-center justify-center rounded-full transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 ${
              repeatMode !== "off"
                ? "text-rose-500 bg-rose-500/10"
                : "text-neutral-500 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-white"
            }`}
          >
            {repeatMode === "one" ? <Repeat1 className="h-4 w-4" /> : <Repeat className="h-4 w-4" />}
          </button>
        </div>

        {/* Right: Autoplay, Regenerate, Volume, Queue */}
        <div className="flex flex-1 items-center justify-end gap-2">
          <button
            type="button"
            onClick={() => setAutoplay(!autoplay)}
            aria-pressed={autoplay}
            className={`hidden xl:inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 ${
              autoplay
                ? "border-rose-500/40 bg-rose-500/10 text-rose-600 dark:text-rose-300"
                : "border-neutral-300 dark:border-neutral-700 text-neutral-500 dark:text-neutral-400"
            }`}
          >
            Autoplay {autoplay ? "ON" : "OFF"}
          </button>

          {currentTrack && nextTrack && (
            <button
              type="button"
              onClick={() => playbackController.regenerateCurrentBridge()}
              aria-label="Regenerate active Bridge"
              title="Regenerate Bridge"
              className="hidden md:inline-flex h-9 w-9 items-center justify-center rounded-full text-neutral-500 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-white hover:bg-neutral-200/70 dark:hover:bg-neutral-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
          )}

          <div className="hidden md:flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => playbackController.toggleMute()}
              aria-label={muted ? "Unmute" : "Mute"}
              className="inline-flex h-8 w-8 items-center justify-center rounded-full text-neutral-600 dark:text-neutral-300 hover:bg-neutral-200/70 dark:hover:bg-neutral-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
            >
              {muted || volume === 0 ? (
                <VolumeX className="h-4 w-4" />
              ) : (
                <Volume2 className="h-4 w-4" />
              )}
            </button>
            <input
              type="range"
              aria-label="Volume"
              min={0}
              max={1}
              step={0.02}
              value={muted ? 0 : volume}
              onChange={(e) => playbackController.setVolume(Number(e.target.value))}
              className="h-1 w-20 cursor-pointer accent-neutral-900 dark:accent-white"
            />
          </div>

          <button
            type="button"
            onClick={() => setQueueOpen(!queueOpen)}
            aria-label="Toggle queue drawer"
            aria-expanded={queueOpen}
            className={`inline-flex h-9 items-center gap-1.5 rounded-full px-3 text-xs font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 ${
              queueOpen
                ? "bg-rose-500 text-white"
                : "bg-neutral-100 dark:bg-neutral-800 text-neutral-700 dark:text-neutral-200 hover:bg-neutral-200 dark:hover:bg-neutral-700"
            }`}
          >
            <ListMusic className="h-4 w-4" />
            <span className="hidden sm:inline">Queue</span>
          </button>
        </div>
      </div>
    </footer>
  );
}
