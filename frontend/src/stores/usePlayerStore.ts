import { create } from "zustand";
import type {
  BridgeAsset,
  BridgeJob,
  PlaybackState,
  RepeatMode,
  Track,
} from "@/types/contracts";

/**
 * Frozen Phase 0 Zustand store contract (P0-B / Section 14.3).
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
    set(() => {
      const current = tracks[startIndex] ?? null;
      const next = tracks[startIndex + 1] ?? null;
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
  setAutoplay: (autoplay) => set({ autoplay }),
  toggleShuffle: () => set((s) => ({ shuffle: !s.shuffle })),
  cycleRepeatMode: () =>
    set((s) => ({
      repeatMode:
        s.repeatMode === "off" ? "all" : s.repeatMode === "all" ? "one" : "off",
    })),
}));
