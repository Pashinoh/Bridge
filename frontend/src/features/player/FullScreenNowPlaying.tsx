import {
  ArrowRight,
  ChevronDown,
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

export function FullScreenNowPlaying() {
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
    fullScreenOpen,
    setFullScreenOpen,
    setQueueOpen,
  } = usePlayerFeatureStore();

  if (!fullScreenOpen) return null;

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
  const effectiveDuration =
    durationSeconds > 0
      ? durationSeconds
      : currentTrack
        ? currentTrack.duration_ms / 1000
        : 0;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Full screen Now Playing"
      className="fixed inset-0 z-50 flex flex-col bg-neutral-50 dark:bg-neutral-950 text-neutral-900 dark:text-neutral-100 overflow-y-auto"
    >
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-4 md:px-8">
        <button
          type="button"
          onClick={() => setFullScreenOpen(false)}
          aria-label="Close Now Playing"
          className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-neutral-200/70 dark:bg-neutral-800/80 hover:bg-neutral-300/70 dark:hover:bg-neutral-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
        >
          <ChevronDown className="h-5 w-5" />
        </button>

        <BridgeStatusPill
          label={bridgeStatus.label}
          sourceBadge={bridgeStatus.sourceBadge}
          isReady={bridgeStatus.isReady}
          cached={activeBridgeJob?.cached}
        />

        <button
          type="button"
          onClick={() => {
            setFullScreenOpen(false);
            setQueueOpen(true);
          }}
          aria-label="Open Queue"
          className="inline-flex h-10 items-center gap-1.5 rounded-full bg-neutral-200/70 dark:bg-neutral-800/80 px-3.5 text-xs font-medium hover:bg-neutral-300/70 dark:hover:bg-neutral-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
        >
          <ListMusic className="h-4 w-4" />
          <span>Queue</span>
        </button>
      </div>

      {/* Main Artwork & Controls */}
      <div className="mx-auto flex w-full max-w-xl flex-1 flex-col items-center justify-center gap-6 px-6 pb-10">
        <div className="aspect-square w-64 sm:w-80 overflow-hidden rounded-3xl bg-neutral-200 dark:bg-neutral-800 shadow-2xl flex items-center justify-center">
          {currentTrack?.artwork_url ? (
            <img
              src={currentTrack.artwork_url}
              alt={currentTrack.title}
              className="h-full w-full object-cover"
            />
          ) : (
            <Disc3 className="h-24 w-24 text-neutral-400 dark:text-neutral-600" />
          )}
        </div>

        <div className="w-full text-center space-y-1">
          <h2 className="truncate text-2xl font-bold tracking-tight">
            {playbackState === "PLAY_BRIDGE"
              ? "Playing Instrumental Bridge"
              : currentTrack?.title ?? "No track playing"}
          </h2>
          <p className="truncate text-sm text-neutral-500 dark:text-neutral-400">
            {currentTrack ? `${currentTrack.artist} — ${currentTrack.album}` : "Select a song to start"}
          </p>
        </div>

        {/* Song A -> Bridge -> Song B Continuity Card */}
        {currentTrack && (
          <div className="w-full rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/70 p-3.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0 flex-1">
                <p className="text-[10px] uppercase tracking-wider text-neutral-400">Song A</p>
                <p className="truncate font-semibold">{currentTrack.title}</p>
              </div>
              <ArrowRight className="h-4 w-4 shrink-0 text-rose-500" />
              <div className="shrink-0 text-center px-2">
                <p className="text-[10px] uppercase tracking-wider text-neutral-400">Bridge</p>
                <p className="font-semibold text-rose-500">
                  {activeBridgeAsset ? `${Math.round(activeBridgeAsset.duration_seconds)}s` : bridgeStatus.label}
                </p>
              </div>
              <ArrowRight className="h-4 w-4 shrink-0 text-rose-500" />
              <div className="min-w-0 flex-1 text-right">
                <p className="text-[10px] uppercase tracking-wider text-neutral-400">Song B</p>
                <p className="truncate font-semibold">
                  {nextTrack ? nextTrack.title : repeatMode === "one" ? "Repeat One" : "End of Queue"}
                </p>
              </div>
            </div>
          </div>
        )}

        {/* Seek Bar */}
        <div className="w-full space-y-1.5">
          <input
            type="range"
            aria-label="Seek timeline"
            min={0}
            max={Math.max(1, Math.floor(effectiveDuration))}
            step={0.5}
            value={Math.min(currentTimeSeconds, Math.max(1, effectiveDuration))}
            disabled={!currentTrack}
            onChange={(e) => playbackController.seekTo(Number(e.target.value))}
            className="h-2 w-full cursor-pointer accent-rose-500"
          />
          <div className="flex justify-between text-xs tabular-nums text-neutral-500 dark:text-neutral-400">
            <span>{formatSeconds(currentTimeSeconds)}</span>
            <span>{formatSeconds(effectiveDuration)}</span>
          </div>
        </div>

        {/* Transport Row */}
        <div className="flex w-full items-center justify-between px-2">
          <button
            type="button"
            onClick={toggleShuffle}
            aria-label="Toggle shuffle"
            aria-pressed={shuffle}
            className={`h-10 w-10 rounded-full flex items-center justify-center ${
              shuffle ? "text-rose-500 bg-rose-500/10" : "text-neutral-500 dark:text-neutral-400"
            }`}
          >
            <Shuffle className="h-5 w-5" />
          </button>

          <button
            type="button"
            onClick={() => playbackController.manualPrevious()}
            disabled={!currentTrack}
            aria-label="Previous track"
            className="h-12 w-12 rounded-full flex items-center justify-center hover:bg-neutral-200 dark:hover:bg-neutral-800 disabled:opacity-40"
          >
            <SkipBack className="h-6 w-6 fill-current" />
          </button>

          <button
            type="button"
            onClick={() => void playbackController.togglePlayPause()}
            disabled={!currentTrack}
            aria-label={isPlaying ? "Pause" : "Play"}
            className="h-16 w-16 rounded-full bg-neutral-900 text-white dark:bg-white dark:text-neutral-950 flex items-center justify-center shadow-lg hover:scale-105 active:scale-95 transition-transform disabled:opacity-40"
          >
            {isPlaying ? (
              <Pause className="h-7 w-7 fill-current" />
            ) : (
              <Play className="h-7 w-7 fill-current translate-x-0.5" />
            )}
          </button>

          <button
            type="button"
            onClick={() => playbackController.manualNext()}
            disabled={!currentTrack}
            aria-label="Next track"
            className="h-12 w-12 rounded-full flex items-center justify-center hover:bg-neutral-200 dark:hover:bg-neutral-800 disabled:opacity-40"
          >
            <SkipForward className="h-6 w-6 fill-current" />
          </button>

          <button
            type="button"
            onClick={cycleRepeatMode}
            aria-label={`Repeat mode: ${repeatMode}`}
            className={`h-10 w-10 rounded-full flex items-center justify-center ${
              repeatMode !== "off" ? "text-rose-500 bg-rose-500/10" : "text-neutral-500 dark:text-neutral-400"
            }`}
          >
            {repeatMode === "one" ? <Repeat1 className="h-5 w-5" /> : <Repeat className="h-5 w-5" />}
          </button>
        </div>

        {/* Bottom Volume & Autoplay Actions */}
        <div className="flex w-full items-center justify-between gap-4 pt-2">
          <div className="flex flex-1 items-center gap-2">
            <button
              type="button"
              onClick={() => playbackController.toggleMute()}
              aria-label={muted ? "Unmute" : "Mute"}
              className="text-neutral-500 dark:text-neutral-400"
            >
              {muted || volume === 0 ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
            </button>
            <input
              type="range"
              aria-label="Volume"
              min={0}
              max={1}
              step={0.02}
              value={muted ? 0 : volume}
              onChange={(e) => playbackController.setVolume(Number(e.target.value))}
              className="h-1.5 w-full accent-neutral-900 dark:accent-white"
            />
          </div>

          <button
            type="button"
            onClick={() => setAutoplay(!autoplay)}
            className={`rounded-full border px-3 py-1 text-xs font-medium ${
              autoplay
                ? "border-rose-500/40 bg-rose-500/10 text-rose-600 dark:text-rose-300"
                : "border-neutral-300 dark:border-neutral-700 text-neutral-500"
            }`}
          >
            Autoplay {autoplay ? "ON" : "OFF"}
          </button>

          {currentTrack && nextTrack && (
            <button
              type="button"
              onClick={() => playbackController.regenerateCurrentBridge()}
              aria-label="Regenerate Bridge"
              className="inline-flex items-center gap-1 rounded-full border border-neutral-300 dark:border-neutral-700 px-3 py-1 text-xs font-medium hover:bg-neutral-200/70 dark:hover:bg-neutral-800"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>Regenerate</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
