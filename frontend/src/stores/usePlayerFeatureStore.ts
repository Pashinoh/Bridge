import { create } from "zustand";
import type { Track, BridgeStyle, EnergyDirection } from "@/types/contracts";

export interface BridgeGenerationParams {
  duration_seconds: 8 | 12 | 16 | 20;
  style: BridgeStyle;
  energy_direction: EnergyDirection;
  instruments: string[];
}

export interface PlayerFeatureState {
  currentTimeSeconds: number;
  durationSeconds: number;
  volume: number;
  muted: boolean;
  lastSeekIntent: "seek" | "seek_to_end" | null;
  prebufferedBlobUrl: string | null;
  prebufferedAssetId: string | null;
  isPrebuffering: boolean;
  shuffleOrder: number[];
  queueOpen: boolean;
  fullScreenOpen: boolean;
  playbackHistory: Track[];
  bridgeParams: BridgeGenerationParams;
  errorMessage: string | null;

  setQueueOpen: (open: boolean) => void;
  setFullScreenOpen: (open: boolean) => void;
  setBridgeParams: (partial: Partial<BridgeGenerationParams>) => void;
  clearError: () => void;
}

export const usePlayerFeatureStore = create<PlayerFeatureState>((set) => ({
  currentTimeSeconds: 0,
  durationSeconds: 0,
  volume: 0.85,
  muted: false,
  lastSeekIntent: null,
  prebufferedBlobUrl: null,
  prebufferedAssetId: null,
  isPrebuffering: false,
  shuffleOrder: [],
  queueOpen: false,
  fullScreenOpen: false,
  playbackHistory: [],
  bridgeParams: {
    duration_seconds: 12,
    style: "ambient",
    energy_direction: "stable",
    instruments: ["piano", "pad"],
  },
  errorMessage: null,

  setQueueOpen: (queueOpen) => set({ queueOpen }),
  setFullScreenOpen: (fullScreenOpen) => set({ fullScreenOpen }),
  setBridgeParams: (partial) =>
    set((state) => ({
      bridgeParams: { ...state.bridgeParams, ...partial },
    })),
  clearError: () => set({ errorMessage: null }),
}));
