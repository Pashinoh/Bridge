import { create } from "zustand";
import type {
  BridgeAsset,
  BridgeJob,
  PlaybackState,
  RepeatMode,
  Track,
} from "@/types/contracts";

/**
 * Shared Zustand store contract (P0-B / Section 14.3).
 * Shared across Library/Demo (P4-A), Player/Queue (P4-B), and Studio/Inspector (P4-C).
 */
export interface PlayerStoreState {
  currentTrack: Track | null;
  nextTrack: Track | null;
  queue: Track[];
  playbackState: PlaybackState;
  autoplay: boolean;
  shuffle: boolean;
  repeatMode: RepeatMode;
  activeBridgeJob: BridgeJob | null;
  activeBridgeAsset: BridgeAsset | null;

  setQueue: (tracks: Track[], startIndex?: number) => void;
  setPlaybackState: (state: PlaybackState) => void;
  setActiveBridgeJob: (job: BridgeJob | null) => void;
  setActiveBridgeAsset: (asset: BridgeAsset | null) => void;
  setAutoplay: (enabled: boolean) => void;
  toggleShuffle: () => void;
  cycleRepeatMode: () => void;
}

function resolveSimpleNextTrack(
  tracks: Track[],
  currentIndex: number,
  repeatMode: RepeatMode,
  shuffle: boolean,
): Track | null {
  if (tracks.length === 0 || currentIndex < 0 || currentIndex >= tracks.length) {
    return null;
  }
  if (repeatMode === "one") {
    return null;
  }
  if (shuffle && tracks.length > 1) {
    const candidate = tracks.find((_, idx) => idx !== currentIndex);
    return candidate ?? null;
  }
  if (currentIndex + 1 < tracks.length) {
    return tracks[currentIndex + 1];
  }
  if (repeatMode === "all" && tracks.length > 1) {
    return tracks[0];
  }
  return null;
}

export const usePlayerStore = create<PlayerStoreState>((set) => ({
  currentTrack: null,
  nextTrack: null,
  queue: [],
  playbackState: "IDLE",
  autoplay: true,
  shuffle: false,
  repeatMode: "off",
  activeBridgeJob: null,
  activeBridgeAsset: null,

  setQueue: (tracks, startIndex = 0) =>
    set((s) => {
      const safeIndex = Math.max(0, Math.min(startIndex, Math.max(0, tracks.length - 1)));
      const current = tracks[safeIndex] ?? null;
      const next = resolveSimpleNextTrack(tracks, safeIndex, s.repeatMode, s.shuffle);
      return {
        queue: tracks,
        currentTrack: current,
        nextTrack: next,
        activeBridgeJob: null,
        activeBridgeAsset: null,
      };
    }),

  setPlaybackState: (playbackState) => set({ playbackState }),
  setActiveBridgeJob: (activeBridgeJob) => set({ activeBridgeJob }),
  setActiveBridgeAsset: (activeBridgeAsset) => set({ activeBridgeAsset }),
  setAutoplay: (autoplay) =>
    set((s) => ({
      autoplay,
      activeBridgeJob: autoplay ? s.activeBridgeJob : null,
      activeBridgeAsset: autoplay ? s.activeBridgeAsset : null,
    })),
  toggleShuffle: () =>
    set((s) => {
      const nextShuffle = !s.shuffle;
      const idx = s.currentTrack ? s.queue.findIndex((t) => t.id === s.currentTrack?.id) : -1;
      const next = resolveSimpleNextTrack(s.queue, idx, s.repeatMode, nextShuffle);
      return {
        shuffle: nextShuffle,
        nextTrack: next,
        activeBridgeJob: null,
        activeBridgeAsset: null,
      };
    }),
  cycleRepeatMode: () =>
    set((s) => {
      const nextMode: RepeatMode =
        s.repeatMode === "off" ? "all" : s.repeatMode === "all" ? "one" : "off";
      const idx = s.currentTrack ? s.queue.findIndex((t) => t.id === s.currentTrack?.id) : -1;
      const next = resolveSimpleNextTrack(s.queue, idx, nextMode, s.shuffle);
      return {
        repeatMode: nextMode,
        nextTrack: next,
        activeBridgeJob: null,
        activeBridgeAsset: null,
      };
    }),
}));
