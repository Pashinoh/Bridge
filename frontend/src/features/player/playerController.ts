import { create } from "zustand";
import type {
  BridgeAsset,
  BridgeJob,
  BridgeStyle,
  EnergyDirection,
  Track,
} from "@/types/contracts";
import { usePlayerStore } from "@/stores/usePlayerStore";
import {
  cancelBridgeJob,
  createBridgeJob,
  getBridgeJob,
  prebufferAudioBlob,
  resolveAssetUrl,
  syncQueueTarget,
} from "./bridgeApi";
import {
  BRIDGE_TO_SONG_CROSSFADE_SECONDS,
  DualDeckAudioEngine,
  MICRO_CROSSFADE_SECONDS,
} from "./dualDeckAudio";
import {
  buildShuffleOrder,
  classifySeekIntent,
  type EndReason,
  isBridgeAssetValidForPair,
  resolveNextTrackIndex,
  resolvePreviousTrackIndex,
  resolveTrackStreamUrl,
  shouldTriggerBridgeOnEnd,
} from "./playbackRules";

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

class PlaybackRuntimeController {
  private engine: DualDeckAudioEngine | null = null;
  private mountedCount = 0;
  private unsubscribeStore: (() => void) | null = null;
  private activeAbort: AbortController | null = null;
  private pollTimer: number | null = null;
  private activeRequestToken = 0;
  private activePairKey: string | null = null;
  private lastLoadedTrackId: string | null = null;
  private lastTargetSignature: string | null = null;
  private prebufferingAssetId: string | null = null;
  private transitioningToBridge = false;
  private transitioningToNextSong = false;
  private pendingBridgeTargetId: string | null = null;

  public mount(): () => void {
    this.mountedCount += 1;
    if (this.mountedCount === 1) {
      this.initialize();
    }
    return () => {
      this.mountedCount = Math.max(0, this.mountedCount - 1);
      if (this.mountedCount === 0) {
        this.teardown();
      }
    };
  }

  private initialize(): void {
    this.engine = new DualDeckAudioEngine({
      onTimeUpdate: (currentTime, duration, activeMode) => {
        usePlayerFeatureStore.setState({
          currentTimeSeconds: currentTime,
          durationSeconds: duration,
        });
        if (activeMode === "song" && duration > 0 && currentTime / duration < 0.98) {
          const { lastSeekIntent } = usePlayerFeatureStore.getState();
          if (lastSeekIntent === "seek_to_end") {
            usePlayerFeatureStore.setState({ lastSeekIntent: null });
          }
        }
      },
      onApproachingNaturalEnd: (remainingSeconds) => {
        void this.handleApproachingNaturalEnd(remainingSeconds);
      },
      onDeckEnded: (endedMode) => {
        void this.handleDeckEnded(endedMode);
      },
      onPlayStateChange: (isPlaying) => {
        const currentState = usePlayerStore.getState().playbackState;
        if (currentState === "PLAY_BRIDGE") return;
        usePlayerStore.setState({
          playbackState: isPlaying ? "PLAYING_SONG" : "PAUSED",
        });
      },
      onError: (message) => {
        usePlayerFeatureStore.setState({ errorMessage: message });
      },
    });

    const feature = usePlayerFeatureStore.getState();
    this.engine.setVolume(feature.volume, feature.muted);

    const current = usePlayerStore.getState();
    this.reconcileTargetAndAudio(current);

    this.unsubscribeStore = usePlayerStore.subscribe((next) => {
      this.reconcileTargetAndAudio(next);
    });
  }

  private teardown(): void {
    this.cancelInflightBridgeWork();
    this.revokePrebufferedBlob();
    if (this.unsubscribeStore) {
      this.unsubscribeStore();
      this.unsubscribeStore = null;
    }
    if (this.engine) {
      this.engine.dispose();
      this.engine = null;
    }
    this.activePairKey = null;
    this.lastLoadedTrackId = null;
    this.lastTargetSignature = null;
  }

  private revokePrebufferedBlob(): void {
    const { prebufferedBlobUrl } = usePlayerFeatureStore.getState();
    if (prebufferedBlobUrl && prebufferedBlobUrl.startsWith("blob:")) {
      URL.revokeObjectURL(prebufferedBlobUrl);
    }
    usePlayerFeatureStore.setState({
      prebufferedBlobUrl: null,
      prebufferedAssetId: null,
      isPrebuffering: false,
    });
  }

  private cancelInflightBridgeWork(cancelBackendJob = false): void {
    this.activeRequestToken += 1;
    if (this.pollTimer !== null) {
      window.clearTimeout(this.pollTimer);
      this.pollTimer = null;
    }
    if (this.activeAbort) {
      this.activeAbort.abort();
      this.activeAbort = null;
    }
    if (cancelBackendJob) {
      const { activeBridgeJob, currentTrack } = usePlayerStore.getState();
      if (
        activeBridgeJob &&
        (activeBridgeJob.status === "queued" || activeBridgeJob.status === "processing")
      ) {
        void cancelBridgeJob(activeBridgeJob.id).catch(() => undefined);
      } else if (currentTrack) {
        const nextTrack = usePlayerStore.getState().nextTrack;
        void syncQueueTarget(currentTrack.id, nextTrack?.id ?? null).catch(() => undefined);
      }
    }
  }

  private reconcileTargetAndAudio(next: ReturnType<typeof usePlayerStore.getState>): void {
    const currentIndex = next.currentTrack
      ? next.queue.findIndex((t) => t.id === next.currentTrack?.id)
      : -1;

    let shuffleOrder = usePlayerFeatureStore.getState().shuffleOrder;
    if (
      next.shuffle &&
      (shuffleOrder.length !== next.queue.length ||
        (currentIndex >= 0 && shuffleOrder[0] !== currentIndex && !shuffleOrder.includes(currentIndex)))
    ) {
      shuffleOrder = buildShuffleOrder(next.queue.length, Math.max(0, currentIndex));
      usePlayerFeatureStore.setState({ shuffleOrder });
    } else if (!next.shuffle && shuffleOrder.length > 0) {
      shuffleOrder = [];
      usePlayerFeatureStore.setState({ shuffleOrder });
    }

    const effectiveNextIndex = resolveNextTrackIndex({
      queue: next.queue,
      currentIndex,
      repeatMode: next.repeatMode,
      shuffle: next.shuffle,
      shuffleOrder,
    });
    const effectiveNext = effectiveNextIndex !== null ? next.queue[effectiveNextIndex] ?? null : null;

    if ((next.nextTrack?.id ?? null) !== (effectiveNext?.id ?? null)) {
      usePlayerStore.setState({ nextTrack: effectiveNext });
      return;
    }

    const targetSignature = `${next.currentTrack?.id ?? "none"}->${effectiveNext?.id ?? "none"}:${next.repeatMode}:${next.autoplay}:${next.shuffle}`;
    const targetChanged =
      this.lastTargetSignature !== null && this.lastTargetSignature !== targetSignature;
    this.lastTargetSignature = targetSignature;

    if (targetChanged) {
      this.transitioningToBridge = false;
      this.transitioningToNextSong = false;

      const currentAsset = next.activeBridgeAsset;
      const validExisting = isBridgeAssetValidForPair(currentAsset, next.currentTrack, effectiveNext);
      if (!validExisting || !next.autoplay || next.repeatMode === "one") {
        this.cancelInflightBridgeWork(true);
        this.revokePrebufferedBlob();
        this.activePairKey = null;
        if (next.activeBridgeJob || next.activeBridgeAsset) {
          usePlayerStore.setState({ activeBridgeJob: null, activeBridgeAsset: null });
        }
      }
    }

    if (next.currentTrack && next.currentTrack.id !== this.lastLoadedTrackId) {
      const url = resolveTrackStreamUrl(next.currentTrack);
      this.lastLoadedTrackId = next.currentTrack.id;
      if (url) {
        usePlayerFeatureStore.setState({
          lastSeekIntent: null,
          currentTimeSeconds: 0,
          errorMessage: null,
        });
        if (next.playbackState !== "PLAY_BRIDGE") {
          usePlayerStore.setState({ playbackState: "LOADING" });
          void this.engine?.playImmediate(resolveAssetUrl(url), "song");
        }
      }
    } else if (!next.currentTrack) {
      this.lastLoadedTrackId = null;
    }

    if (effectiveNext) {
      const nextUrl = resolveTrackStreamUrl(effectiveNext);
      if (nextUrl && next.playbackState !== "PLAY_BRIDGE") {
        this.engine?.preloadUrl(resolveAssetUrl(nextUrl));
      }
    }

    if (
      next.currentTrack &&
      effectiveNext &&
      next.currentTrack.id !== effectiveNext.id &&
      next.autoplay &&
      next.repeatMode !== "one"
    ) {
      const featureState = usePlayerFeatureStore.getState();
      if (
        next.activeBridgeAsset &&
        isBridgeAssetValidForPair(next.activeBridgeAsset, next.currentTrack, effectiveNext) &&
        next.activeBridgeAsset.id !== featureState.prebufferedAssetId &&
        next.activeBridgeAsset.id !== this.prebufferingAssetId
      ) {
        this.prebufferingAssetId = next.activeBridgeAsset.id;
        this.cancelInflightBridgeWork(false);
        const token = ++this.activeRequestToken;
        const controller = new AbortController();
        this.activeAbort = controller;
        void this.prebufferAssetIfNeeded(next.activeBridgeAsset, token, controller.signal);
      } else {
        this.ensureEagerBridgeGeneration(next.currentTrack, effectiveNext, false);
      }
    }
  }

  public ensureEagerBridgeGeneration(
    sourceTrack: Track,
    targetTrack: Track,
    forceRegenerate: boolean,
  ): void {
    const { bridgeParams } = usePlayerFeatureStore.getState();
    const pairKey = [
      sourceTrack.id,
      targetTrack.id,
      bridgeParams.duration_seconds,
      bridgeParams.style,
      bridgeParams.energy_direction,
      [...bridgeParams.instruments].sort().join(","),
    ].join(":");

    if (!forceRegenerate && this.activePairKey === pairKey) {
      return;
    }

    this.cancelInflightBridgeWork(forceRegenerate);
    if (forceRegenerate) {
      this.revokePrebufferedBlob();
      usePlayerStore.setState({ activeBridgeJob: null, activeBridgeAsset: null });
    }

    this.activePairKey = pairKey;
    const token = ++this.activeRequestToken;
    const controller = new AbortController();
    this.activeAbort = controller;

    void (async () => {
      try {
        const job = await createBridgeJob(
          {
            source_track_id: sourceTrack.id,
            target_track_id: targetTrack.id,
            duration_seconds: bridgeParams.duration_seconds,
            style: bridgeParams.style,
            energy_direction: bridgeParams.energy_direction,
            instruments: bridgeParams.instruments,
            force_regenerate: forceRegenerate,
          },
          controller.signal,
        );

        if (token !== this.activeRequestToken) return;
        this.applyLatestJobSnapshot(job, sourceTrack, targetTrack, token, controller.signal);
      } catch (err) {
        if (token !== this.activeRequestToken) return;
        if (err instanceof DOMException && err.name === "AbortError") return;
        usePlayerFeatureStore.setState({
          errorMessage: err instanceof Error ? err.message : "Failed to prepare Bridge transition.",
        });
      }
    })();
  }

  private applyLatestJobSnapshot(
    job: BridgeJob,
    sourceTrack: Track,
    targetTrack: Track,
    token: number,
    signal: AbortSignal,
  ): void {
    if (token !== this.activeRequestToken) return;
    const latest = usePlayerStore.getState();
    if (latest.currentTrack?.id !== sourceTrack.id || latest.nextTrack?.id !== targetTrack.id) {
      return;
    }

    usePlayerStore.setState({
      activeBridgeJob: job,
      activeBridgeAsset: job.result_asset ?? null,
    });

    if (job.status === "completed" && job.result_asset) {
      void this.prebufferAssetIfNeeded(job.result_asset, token, signal);
      return;
    }

    if (job.status === "queued" || job.status === "processing") {
      this.pollTimer = window.setTimeout(() => {
        void this.pollJobStatus(job.id, sourceTrack, targetTrack, token, signal);
      }, 1200);
    }
  }

  private async pollJobStatus(
    jobId: string,
    sourceTrack: Track,
    targetTrack: Track,
    token: number,
    signal: AbortSignal,
  ): Promise<void> {
    if (token !== this.activeRequestToken || signal.aborted) return;
    try {
      const updated = await getBridgeJob(jobId, signal);
      this.applyLatestJobSnapshot(updated, sourceTrack, targetTrack, token, signal);
    } catch (err) {
      if (token !== this.activeRequestToken) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
    }
  }

  private async prebufferAssetIfNeeded(
    asset: BridgeAsset,
    token: number,
    signal: AbortSignal,
  ): Promise<void> {
    const feature = usePlayerFeatureStore.getState();
    if (feature.prebufferedAssetId === asset.id && feature.prebufferedBlobUrl) {
      return;
    }

    usePlayerFeatureStore.setState({ isPrebuffering: true });
    this.prebufferingAssetId = asset.id;
    try {
      const { blobUrl } = await prebufferAudioBlob(asset.audio_url, signal);
      if (token !== this.activeRequestToken || signal.aborted) {
        URL.revokeObjectURL(blobUrl);
        return;
      }

      const { currentTrack, nextTrack } = usePlayerStore.getState();
      if (!isBridgeAssetValidForPair(asset, currentTrack, nextTrack)) {
        URL.revokeObjectURL(blobUrl);
        return;
      }

      this.revokePrebufferedBlob();
      usePlayerFeatureStore.setState({
        prebufferedBlobUrl: blobUrl,
        prebufferedAssetId: asset.id,
        isPrebuffering: false,
      });
    } catch (err) {
      if (token !== this.activeRequestToken) return;
      usePlayerFeatureStore.setState({ isPrebuffering: false });
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        usePlayerFeatureStore.setState({
          errorMessage: err instanceof Error ? err.message : "Bridge audio pre-buffering failed.",
        });
      }
    } finally {
      if (this.prebufferingAssetId === asset.id) {
        this.prebufferingAssetId = null;
      }
    }
  }

  private async handleApproachingNaturalEnd(remainingSeconds: number): Promise<void> {
    if (!this.engine) return;
    const store = usePlayerStore.getState();
    const feature = usePlayerFeatureStore.getState();
    const activeMode = this.engine.getActiveMode();

    if (activeMode === "song") {
      if (this.transitioningToBridge || feature.lastSeekIntent === "seek_to_end") return;
      const canBridge = shouldTriggerBridgeOnEnd({
        autoplay: store.autoplay,
        repeatMode: store.repeatMode,
        currentTrack: store.currentTrack,
        nextTrack: store.nextTrack,
        activeBridgeAsset: store.activeBridgeAsset,
        prebufferedBlobUrl: feature.prebufferedBlobUrl,
        endReason: "natural_end",
      });
      if (!canBridge || !feature.prebufferedBlobUrl || !store.nextTrack) return;

      this.transitioningToBridge = true;
      this.pendingBridgeTargetId = store.nextTrack.id;
      const targetTrack = store.nextTrack;
      const targetUrl = resolveTrackStreamUrl(targetTrack);
      const fadeSecs = Math.min(MICRO_CROSSFADE_SECONDS, Math.max(0.5, remainingSeconds));

      // Seamless 6.5s AI-directed crossfade: Song A ducks gently while Song B blooms smoothly from 4% -> 100%
      // without restarting Song B or interrupting playback with mismatched cached MIDI audio.
      if (targetUrl) {
        usePlayerStore.setState({ playbackState: "PLAY_BRIDGE" });
        const previousTrack = store.currentTrack;
        this.lastLoadedTrackId = targetTrack.id;
        this.pendingBridgeTargetId = null;

        if (previousTrack) {
          usePlayerFeatureStore.setState((s) => ({
            playbackHistory: [
              previousTrack,
              ...s.playbackHistory.filter((t) => t.id !== previousTrack.id),
            ].slice(0, 30),
          }));
        }

        const staleBlob = usePlayerFeatureStore.getState().prebufferedBlobUrl;
        await this.engine.crossfadeTo(resolveAssetUrl(targetUrl), "song", fadeSecs, () => {
          this.transitioningToBridge = false;
          if (staleBlob && staleBlob.startsWith("blob:")) {
            URL.revokeObjectURL(staleBlob);
          }
          usePlayerFeatureStore.setState({
            prebufferedBlobUrl: null,
            prebufferedAssetId: null,
          });
          usePlayerStore.setState({
            currentTrack: targetTrack,
            playbackState: "PLAYING_SONG",
            activeBridgeJob: null,
            activeBridgeAsset: null,
          });
        });
        return;
      }

      usePlayerStore.setState({ playbackState: "PLAY_BRIDGE" });
      await this.engine.crossfadeTo(
        feature.prebufferedBlobUrl,
        "bridge",
        fadeSecs,
      );
      return;
    }

    if (activeMode === "bridge" && !this.transitioningToNextSong) {
      const targetTrack = this.resolveTargetAfterBridge();
      if (!targetTrack) return;
      const targetUrl = resolveTrackStreamUrl(targetTrack);
      if (!targetUrl) return;

      this.transitioningToNextSong = true;
      await this.enterTrackAfterBridge(
        targetTrack,
        targetUrl,
        Math.min(BRIDGE_TO_SONG_CROSSFADE_SECONDS, remainingSeconds),
        0,
      );
    }
  }

  private resolveTargetAfterBridge(): Track | null {
    const store = usePlayerStore.getState();
    if (this.pendingBridgeTargetId) {
      const match = store.queue.find((t) => t.id === this.pendingBridgeTargetId);
      if (match) return match;
    }
    return store.nextTrack;
  }

  private async enterTrackAfterBridge(
    targetTrack: Track,
    targetUrl: string,
    fadeSeconds: number,
    startTimeSeconds: number = 0,
  ): Promise<void> {
    if (!this.engine) return;
    const store = usePlayerStore.getState();
    const previousTrack = store.currentTrack;

    this.lastLoadedTrackId = targetTrack.id;
    this.pendingBridgeTargetId = null;
    this.transitioningToBridge = false;

    if (previousTrack) {
      usePlayerFeatureStore.setState((s) => ({
        playbackHistory: [previousTrack, ...s.playbackHistory.filter((t) => t.id !== previousTrack.id)].slice(0, 30),
      }));
    }

    usePlayerStore.setState({
      currentTrack: targetTrack,
      playbackState: "PLAYING_SONG",
      activeBridgeJob: null,
      activeBridgeAsset: null,
    });

    const staleBlob = usePlayerFeatureStore.getState().prebufferedBlobUrl;
    await this.engine.crossfadeTo(
      resolveAssetUrl(targetUrl),
      "song",
      fadeSeconds,
      () => {
        this.transitioningToNextSong = false;
        if (staleBlob && staleBlob.startsWith("blob:")) {
          URL.revokeObjectURL(staleBlob);
        }
        usePlayerFeatureStore.setState({
          prebufferedBlobUrl: null,
          prebufferedAssetId: null,
        });
      },
      startTimeSeconds,
    );
  }

  private async handleDeckEnded(endedMode: "song" | "bridge"): Promise<void> {
    if (!this.engine) return;
    const store = usePlayerStore.getState();
    const feature = usePlayerFeatureStore.getState();

    if (endedMode === "bridge") {
      if (this.transitioningToNextSong) return;
      const targetTrack = this.resolveTargetAfterBridge();
      this.revokePrebufferedBlob();
      this.pendingBridgeTargetId = null;

      if (!targetTrack) {
        usePlayerStore.setState({ playbackState: "IDLE" });
        return;
      }
      const targetUrl = resolveTrackStreamUrl(targetTrack);
      if (!targetUrl) {
        usePlayerStore.setState({ playbackState: "IDLE" });
        return;
      }
      await this.enterTrackAfterBridge(targetTrack, targetUrl, 0);
      return;
    }

    // Ended mode === "song"
    if (this.transitioningToBridge) return;
    const endReason: EndReason =
      feature.lastSeekIntent === "seek_to_end" ? "seek_to_end" : "natural_end";
    usePlayerFeatureStore.setState({ lastSeekIntent: null });

    if (store.repeatMode === "one" && store.currentTrack) {
      const url = resolveTrackStreamUrl(store.currentTrack);
      if (url) {
        await this.engine.playImmediate(resolveAssetUrl(url), "song");
      }
      return;
    }

    if (!store.autoplay) {
      usePlayerStore.setState({ playbackState: "PAUSED" });
      return;
    }

    if (
      shouldTriggerBridgeOnEnd({
        autoplay: store.autoplay,
        repeatMode: store.repeatMode,
        currentTrack: store.currentTrack,
        nextTrack: store.nextTrack,
        activeBridgeAsset: store.activeBridgeAsset,
        prebufferedBlobUrl: feature.prebufferedBlobUrl,
        endReason,
      }) &&
      feature.prebufferedBlobUrl &&
      store.nextTrack
    ) {
      this.transitioningToBridge = true;
      this.pendingBridgeTargetId = store.nextTrack.id;
      usePlayerStore.setState({ playbackState: "PLAY_BRIDGE" });
      await this.engine.playImmediate(feature.prebufferedBlobUrl, "bridge");
      return;
    }

    // Fallback or seek_to_end: proceed straight to next track without blocking playback.
    if (store.nextTrack) {
      this.activateTrackImmediately(store.nextTrack);
    } else {
      usePlayerStore.setState({ playbackState: "IDLE" });
    }
  }

  public activateTrackImmediately(track: Track): void {
    const store = usePlayerStore.getState();
    const url = resolveTrackStreamUrl(track);
    this.transitioningToBridge = false;
    this.transitioningToNextSong = false;
    this.pendingBridgeTargetId = null;
    this.cancelInflightBridgeWork(true);
    this.revokePrebufferedBlob();

    if (store.currentTrack && store.currentTrack.id !== track.id) {
      const prevTrack = store.currentTrack;
      usePlayerFeatureStore.setState((s) => ({
        playbackHistory: [prevTrack, ...s.playbackHistory.filter((t) => t.id !== prevTrack.id)].slice(0, 30),
      }));
    }

    usePlayerStore.setState({
      currentTrack: track,
      activeBridgeJob: null,
      activeBridgeAsset: null,
      playbackState: url ? "LOADING" : "IDLE",
    });

    this.lastLoadedTrackId = track.id;
    if (url) {
      usePlayerFeatureStore.setState({ lastSeekIntent: null, currentTimeSeconds: 0 });
      void this.engine?.playImmediate(resolveAssetUrl(url), "song");
    }
  }

  public async togglePlayPause(): Promise<void> {
    if (!this.engine) return;
    const store = usePlayerStore.getState();
    if (!store.currentTrack && store.queue.length > 0) {
      this.activateTrackImmediately(store.queue[0]);
      return;
    }
    const isNowPlaying = await this.engine.togglePlayPause();
    if (store.playbackState !== "PLAY_BRIDGE") {
      usePlayerStore.setState({ playbackState: isNowPlaying ? "PLAYING_SONG" : "PAUSED" });
    }
  }

  public manualNext(): void {
    const store = usePlayerStore.getState();
    const { shuffleOrder } = usePlayerFeatureStore.getState();
    const currentIndex = store.currentTrack
      ? store.queue.findIndex((t) => t.id === store.currentTrack?.id)
      : -1;

    // Even when Repeat One is active, manual Next advances if queue has another track;
    // otherwise resolveNextTrackIndex returns the next track cleanly.
    const nextIdx = resolveNextTrackIndex({
      queue: store.queue,
      currentIndex,
      repeatMode: store.repeatMode === "one" ? "off" : store.repeatMode,
      shuffle: store.shuffle,
      shuffleOrder,
    });

    const target =
      store.playbackState === "PLAY_BRIDGE" && store.nextTrack
        ? store.nextTrack
        : nextIdx !== null
          ? store.queue[nextIdx]
          : null;

    if (!target) {
      // Stop Bridge if user hits Next at end of queue.
      if (store.playbackState === "PLAY_BRIDGE") {
        this.engine?.pause();
        this.revokePrebufferedBlob();
        usePlayerStore.setState({ playbackState: "IDLE", activeBridgeJob: null, activeBridgeAsset: null });
      }
      return;
    }

    this.activateTrackImmediately(target);
  }

  public manualPrevious(): void {
    const store = usePlayerStore.getState();
    const { shuffleOrder } = usePlayerFeatureStore.getState();
    const currentIndex = store.currentTrack
      ? store.queue.findIndex((t) => t.id === store.currentTrack?.id)
      : -1;

    const prevIdx = resolvePreviousTrackIndex({
      queue: store.queue,
      currentIndex,
      repeatMode: store.repeatMode === "one" ? "off" : store.repeatMode,
      shuffle: store.shuffle,
      shuffleOrder,
    });

    if (prevIdx === null) return;
    const target = store.queue[prevIdx];
    if (target) {
      this.activateTrackImmediately(target);
    }
  }

  public seekTo(seconds: number): void {
    const duration = usePlayerFeatureStore.getState().durationSeconds;
    const intent = classifySeekIntent(seconds, duration);
    usePlayerFeatureStore.setState({ lastSeekIntent: intent, currentTimeSeconds: seconds });
    this.engine?.seek(seconds);
  }

  public setVolume(volume: number): void {
    const clamped = Math.max(0, Math.min(1, volume));
    const muted = clamped === 0;
    usePlayerFeatureStore.setState({ volume: clamped, muted });
    this.engine?.setVolume(clamped, muted);
  }

  public toggleMute(): void {
    const { volume, muted } = usePlayerFeatureStore.getState();
    const nextMuted = !muted;
    usePlayerFeatureStore.setState({ muted: nextMuted });
    this.engine?.setVolume(volume, nextMuted);
  }

  public regenerateCurrentBridge(): void {
    const { currentTrack, nextTrack } = usePlayerStore.getState();
    if (!currentTrack || !nextTrack || currentTrack.id === nextTrack.id) return;
    this.ensureEagerBridgeGeneration(currentTrack, nextTrack, true);
  }

  public addToQueue(track: Track, playNext = false): void {
    const store = usePlayerStore.getState();
    const existingWithoutDup = store.queue.filter((item) => item.id !== track.id);
    if (!store.currentTrack) {
      store.setQueue([track, ...existingWithoutDup], 0);
      return;
    }

    const currentIdx = existingWithoutDup.findIndex((item) => item.id === store.currentTrack?.id);
    const updated = [...existingWithoutDup];
    if (playNext && currentIdx >= 0) {
      updated.splice(currentIdx + 1, 0, track);
    } else {
      updated.push(track);
    }
    usePlayerStore.setState({ queue: updated });
  }

  public removeFromQueue(trackId: string): void {
    const store = usePlayerStore.getState();
    const idx = store.queue.findIndex((item) => item.id === trackId);
    if (idx < 0) return;

    const updated = store.queue.filter((item) => item.id !== trackId);
    if (store.currentTrack?.id === trackId) {
      const replacement = updated[Math.min(idx, updated.length - 1)] ?? null;
      if (replacement) {
        usePlayerStore.setState({ queue: updated });
        this.activateTrackImmediately(replacement);
      } else {
        this.engine?.pause();
        this.cancelInflightBridgeWork(true);
        this.revokePrebufferedBlob();
        usePlayerStore.setState({
          queue: [],
          currentTrack: null,
          nextTrack: null,
          playbackState: "IDLE",
          activeBridgeJob: null,
          activeBridgeAsset: null,
        });
      }
      return;
    }

    usePlayerStore.setState({ queue: updated });
  }

  public reorderQueue(fromIndex: number, toIndex: number): void {
    const store = usePlayerStore.getState();
    if (
      fromIndex === toIndex ||
      fromIndex < 0 ||
      toIndex < 0 ||
      fromIndex >= store.queue.length ||
      toIndex >= store.queue.length
    ) {
      return;
    }
    const updated = [...store.queue];
    const [moved] = updated.splice(fromIndex, 1);
    updated.splice(toIndex, 0, moved);
    usePlayerStore.setState({ queue: updated });
  }

  public clearQueue(): void {
    this.engine?.pause();
    this.cancelInflightBridgeWork(true);
    this.revokePrebufferedBlob();
    this.activePairKey = null;
    this.lastLoadedTrackId = null;
    this.lastTargetSignature = null;
    usePlayerStore.setState({
      queue: [],
      currentTrack: null,
      nextTrack: null,
      playbackState: "IDLE",
      activeBridgeJob: null,
      activeBridgeAsset: null,
    });
  }
}

export const playbackController = new PlaybackRuntimeController();
