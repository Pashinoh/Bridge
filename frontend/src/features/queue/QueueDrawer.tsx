import { useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  Disc3,
  GripVertical,
  Play,
  Repeat,
  Repeat1,
  Shuffle,
  Trash2,
  X,
} from "lucide-react";
import { usePlayerStore } from "@/stores/usePlayerStore";
import { usePlayerFeatureStore } from "@/stores/usePlayerFeatureStore";
import {
  BridgeStatusPill,
  formatDurationMs,
  getHonestBridgeStatus,
  playbackController,
} from "@/features/player";

export function QueueDrawer() {
  const {
    currentTrack,
    nextTrack,
    queue,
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

  const { queueOpen, setQueueOpen, prebufferedBlobUrl } = usePlayerFeatureStore();
  const [dragIndex, setDragIndex] = useState<number | null>(null);

  if (!queueOpen) return null;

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

  return (
    <div className="fixed inset-0 z-[45] flex justify-end bg-black/40 backdrop-blur-sm">
      {/* Backdrop click closes drawer */}
      <button
        type="button"
        aria-label="Close queue backdrop"
        onClick={() => setQueueOpen(false)}
        className="flex-1 cursor-default"
      />

      <aside
        role="dialog"
        aria-label="Playback queue"
        className="fixed inset-x-0 bottom-0 md:static md:inset-auto flex max-h-[82vh] md:max-h-full w-full md:w-96 flex-col rounded-t-2xl md:rounded-none border-t md:border-t-0 md:border-l border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 text-neutral-900 dark:text-neutral-100 shadow-2xl pb-20 md:pb-24"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-neutral-200 dark:border-neutral-800 px-4 py-3.5">
          <div>
            <h2 className="text-base font-semibold tracking-tight">Playing Queue</h2>
            <p className="text-xs text-neutral-500 dark:text-neutral-400">
              {queue.length} {queue.length === 1 ? "track" : "tracks"}
            </p>
          </div>
          <div className="flex items-center gap-1.5">
            {queue.length > 0 && (
              <button
                type="button"
                onClick={() => playbackController.clearQueue()}
                className="rounded-lg px-2.5 py-1 text-xs font-medium text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800 hover:text-rose-600 dark:hover:text-rose-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
              >
                Clear
              </button>
            )}
            <button
              type="button"
              onClick={() => setQueueOpen(false)}
              aria-label="Close queue"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full hover:bg-neutral-100 dark:hover:bg-neutral-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Playback Mode Controls */}
        <div className="flex items-center gap-2 border-b border-neutral-200 dark:border-neutral-800 px-4 py-2.5 text-xs">
          <button
            type="button"
            onClick={toggleShuffle}
            aria-pressed={shuffle}
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium transition-colors ${
              shuffle
                ? "border-rose-500/40 bg-rose-500/10 text-rose-600 dark:text-rose-300"
                : "border-neutral-300 dark:border-neutral-700 text-neutral-600 dark:text-neutral-300"
            }`}
          >
            <Shuffle className="h-3.5 w-3.5" />
            <span>Shuffle</span>
          </button>

          <button
            type="button"
            onClick={cycleRepeatMode}
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium transition-colors ${
              repeatMode !== "off"
                ? "border-rose-500/40 bg-rose-500/10 text-rose-600 dark:text-rose-300"
                : "border-neutral-300 dark:border-neutral-700 text-neutral-600 dark:text-neutral-300"
            }`}
          >
            {repeatMode === "one" ? <Repeat1 className="h-3.5 w-3.5" /> : <Repeat className="h-3.5 w-3.5" />}
            <span className="capitalize">Repeat: {repeatMode}</span>
          </button>

          <button
            type="button"
            onClick={() => setAutoplay(!autoplay)}
            aria-pressed={autoplay}
            className={`ml-auto inline-flex items-center rounded-full border px-2.5 py-1 font-medium transition-colors ${
              autoplay
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                : "border-neutral-300 dark:border-neutral-700 text-neutral-500"
            }`}
          >
            Auto {autoplay ? "ON" : "OFF"}
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4">
          {/* Now Playing + Next Bridge Target */}
          {currentTrack && (
            <section className="space-y-2">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
                Now Playing
              </p>
              <div className="flex items-center gap-3 rounded-xl border border-rose-500/30 bg-rose-500/5 p-2.5">
                <div className="h-10 w-10 shrink-0 overflow-hidden rounded-lg bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center">
                  {currentTrack.artwork_url ? (
                    <img
                      src={currentTrack.artwork_url}
                      alt={currentTrack.title}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <Disc3 className="h-5 w-5 text-neutral-500" />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold">{currentTrack.title}</p>
                  <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                    {currentTrack.artist}
                  </p>
                </div>
                <span className="text-xs tabular-nums text-neutral-500">
                  {formatDurationMs(currentTrack.duration_ms)}
                </span>
              </div>
            </section>
          )}

          {nextTrack && (
            <section className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
                  Next Target (Song B)
                </p>
                <BridgeStatusPill
                  label={bridgeStatus.label}
                  sourceBadge={bridgeStatus.sourceBadge}
                  isReady={bridgeStatus.isReady}
                  cached={activeBridgeJob?.cached}
                  compact
                />
              </div>
              <div className="flex items-center gap-3 rounded-xl border border-neutral-200 dark:border-neutral-800 bg-neutral-50 dark:bg-neutral-900/70 p-2.5">
                <div className="h-9 w-9 shrink-0 overflow-hidden rounded-lg bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center">
                  {nextTrack.artwork_url ? (
                    <img
                      src={nextTrack.artwork_url}
                      alt={nextTrack.title}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <Disc3 className="h-4 w-4 text-neutral-500" />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{nextTrack.title}</p>
                  <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                    {nextTrack.artist}
                  </p>
                </div>
                <span className="text-xs tabular-nums text-neutral-500">
                  {formatDurationMs(nextTrack.duration_ms)}
                </span>
              </div>
            </section>
          )}

          {/* Full Editable Queue */}
          <section className="space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
              Queue Order
            </p>

            {queue.length === 0 ? (
              <div className="rounded-xl border border-dashed border-neutral-300 dark:border-neutral-800 p-6 text-center text-xs text-neutral-500">
                Your queue is empty. Add songs from the Library or start the Guest Demo.
              </div>
            ) : (
              <ul className="space-y-1.5">
                {queue.map((track, idx) => {
                  const isCurrent = track.id === currentTrack?.id;
                  const isNext = track.id === nextTrack?.id;
                  return (
                    <li
                      key={`${track.id}-${idx}`}
                      draggable
                      onDragStart={() => setDragIndex(idx)}
                      onDragOver={(e) => e.preventDefault()}
                      onDrop={() => {
                        if (dragIndex !== null && dragIndex !== idx) {
                          playbackController.reorderQueue(dragIndex, idx);
                        }
                        setDragIndex(null);
                      }}
                      className={`group flex items-center gap-2 rounded-xl border px-2 py-2 transition-colors ${
                        isCurrent
                          ? "border-rose-500/30 bg-rose-500/5"
                          : isNext
                            ? "border-emerald-500/30 bg-emerald-500/5"
                            : "border-transparent hover:border-neutral-200 dark:hover:border-neutral-800 hover:bg-neutral-100/70 dark:hover:bg-neutral-900/60"
                      }`}
                    >
                      <span
                        title="Drag to reorder"
                        className="cursor-grab text-neutral-400 hover:text-neutral-600 dark:hover:text-neutral-200"
                      >
                        <GripVertical className="h-4 w-4" />
                      </span>

                      <button
                        type="button"
                        onClick={() => playbackController.activateTrackImmediately(track)}
                        className="flex min-w-0 flex-1 items-center gap-2.5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 rounded"
                      >
                        <div className="relative h-9 w-9 shrink-0 overflow-hidden rounded-lg bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center">
                          {track.artwork_url ? (
                            <img
                              src={track.artwork_url}
                              alt={track.title}
                              className="h-full w-full object-cover"
                            />
                          ) : (
                            <Disc3 className="h-4 w-4 text-neutral-500" />
                          )}
                          <span className="absolute inset-0 flex items-center justify-center bg-black/45 opacity-0 group-hover:opacity-100 transition-opacity">
                            <Play className="h-3.5 w-3.5 text-white fill-current" />
                          </span>
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium">
                            {track.title}
                            {isCurrent && (
                              <span className="ml-1.5 text-[10px] font-semibold uppercase text-rose-500">
                                Playing
                              </span>
                            )}
                            {!isCurrent && isNext && (
                              <span className="ml-1.5 text-[10px] font-semibold uppercase text-emerald-500">
                                Next
                              </span>
                            )}
                          </p>
                          <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                            {track.artist}
                          </p>
                        </div>
                      </button>

                      <div className="flex items-center gap-0.5">
                        <button
                          type="button"
                          onClick={() => playbackController.reorderQueue(idx, idx - 1)}
                          disabled={idx === 0}
                          aria-label={`Move ${track.title} up`}
                          className="h-7 w-7 inline-flex items-center justify-center rounded-md text-neutral-500 hover:bg-neutral-200 dark:hover:bg-neutral-800 disabled:opacity-30"
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => playbackController.reorderQueue(idx, idx + 1)}
                          disabled={idx === queue.length - 1}
                          aria-label={`Move ${track.title} down`}
                          className="h-7 w-7 inline-flex items-center justify-center rounded-md text-neutral-500 hover:bg-neutral-200 dark:hover:bg-neutral-800 disabled:opacity-30"
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => playbackController.removeFromQueue(track.id)}
                          aria-label={`Remove ${track.title} from queue`}
                          className="h-7 w-7 inline-flex items-center justify-center rounded-md text-neutral-500 hover:bg-rose-500/10 hover:text-rose-600 dark:hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </div>
      </aside>
    </div>
  );
}
