export const MICRO_CROSSFADE_SECONDS = 8.0;
export const BRIDGE_TO_SONG_CROSSFADE_SECONDS = 3.0;

export type DeckId = "A" | "B";

export interface DeckCallbacks {
  onTimeUpdate: (currentTime: number, duration: number, activeMode: "song" | "bridge") => void;
  onApproachingNaturalEnd: (remainingSeconds: number) => void;
  onDeckEnded: (endedMode: "song" | "bridge") => void;
  onPlayStateChange: (isPlaying: boolean) => void;
  onError: (message: string) => void;
}

interface DeckNodes {
  id: DeckId;
  audio: HTMLAudioElement;
  sourceNode: MediaElementAudioSourceNode | null;
  gainNode: GainNode | null;
  mode: "song" | "bridge";
  loadedUrl: string | null;
}

export class DualDeckAudioEngine {
  private audioCtx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private decks: Record<DeckId, DeckNodes>;
  private activeDeckId: DeckId = "A";
  private callbacks: DeckCallbacks;
  private volume = 0.85;
  private muted = false;
  private fadeTimers: number[] = [];
  private endApproachingNotifiedForUrl: string | null = null;
  private disposed = false;

  constructor(callbacks: DeckCallbacks) {
    this.callbacks = callbacks;
    this.decks = {
      A: this.createDeck("A"),
      B: this.createDeck("B"),
    };
  }

  private createDeck(id: DeckId): DeckNodes {
    const audio = new Audio();
    audio.preload = "auto";
    audio.crossOrigin = "anonymous";

    const deck: DeckNodes = {
      id,
      audio,
      sourceNode: null,
      gainNode: null,
      mode: "song",
      loadedUrl: null,
    };

    audio.addEventListener("timeupdate", () => {
      if (this.disposed || this.activeDeckId !== id) return;
      const current = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
      const duration = Number.isFinite(audio.duration) ? audio.duration : 0;
      this.callbacks.onTimeUpdate(current, duration, deck.mode);

      if (duration >= 6 && !audio.paused) {
        const remaining = duration - current;
        const threshold =
          deck.mode === "bridge" ? BRIDGE_TO_SONG_CROSSFADE_SECONDS : MICRO_CROSSFADE_SECONDS;
        if (
          remaining > 0 &&
          remaining <= threshold &&
          this.endApproachingNotifiedForUrl !== deck.loadedUrl
        ) {
          this.endApproachingNotifiedForUrl = deck.loadedUrl;
          this.callbacks.onApproachingNaturalEnd(remaining);
        }
      }
    });

    audio.addEventListener("loadedmetadata", () => {
      if (this.disposed || this.activeDeckId !== id) return;
      const current = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
      const duration = Number.isFinite(audio.duration) ? audio.duration : 0;
      this.callbacks.onTimeUpdate(current, duration, deck.mode);
    });

    audio.addEventListener("play", () => {
      if (this.disposed || this.activeDeckId !== id) return;
      this.callbacks.onPlayStateChange(true);
    });

    audio.addEventListener("pause", () => {
      if (this.disposed || this.activeDeckId !== id) return;
      if (!audio.ended) {
        this.callbacks.onPlayStateChange(false);
      }
    });

    audio.addEventListener("ended", () => {
      if (this.disposed || this.activeDeckId !== id) return;
      this.callbacks.onDeckEnded(deck.mode);
    });

    audio.addEventListener("error", () => {
      if (this.disposed || this.activeDeckId !== id || !deck.loadedUrl) return;
      this.callbacks.onError("Audio element failed to load or decode the selected track.");
    });

    return deck;
  }

  private ensureWebAudioGraph(): boolean {
    if (this.audioCtx && this.masterGain) {
      if (this.audioCtx.state === "suspended") {
        void this.audioCtx.resume().catch(() => undefined);
      }
      return true;
    }

    const AudioCtx =
      typeof window !== "undefined"
        ? window.AudioContext ||
          (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
        : undefined;

    if (!AudioCtx) return false;

    try {
      const ctx = new AudioCtx();
      const master = ctx.createGain();
      master.gain.setValueAtTime(this.muted ? 0 : this.volume, ctx.currentTime);
      master.connect(ctx.destination);

      for (const id of ["A", "B"] as const) {
        const deck = this.decks[id];
        const source = ctx.createMediaElementSource(deck.audio);
        const gain = ctx.createGain();
        gain.gain.setValueAtTime(id === this.activeDeckId ? 1 : 0, ctx.currentTime);
        source.connect(gain);
        gain.connect(master);
        deck.sourceNode = source;
        deck.gainNode = gain;
      }

      this.audioCtx = ctx;
      this.masterGain = master;
      if (ctx.state === "suspended") {
        void ctx.resume().catch(() => undefined);
      }
      return true;
    } catch {
      return false;
    }
  }

  private clearFadeTimers(): void {
    for (const timer of this.fadeTimers) {
      window.clearTimeout(timer);
    }
    this.fadeTimers = [];
  }

  private getInactiveDeckId(): DeckId {
    return this.activeDeckId === "A" ? "B" : "A";
  }

  private setDeckGainImmediate(deck: DeckNodes, value: number): void {
    const clamped = Math.max(0, Math.min(1, value));
    if (this.audioCtx && deck.gainNode) {
      const now = this.audioCtx.currentTime;
      deck.gainNode.gain.cancelScheduledValues(now);
      deck.gainNode.gain.setValueAtTime(clamped, now);
    } else {
      deck.audio.volume = clamped * (this.muted ? 0 : this.volume);
    }
  }

  private stopDeck(deck: DeckNodes): void {
    deck.audio.pause();
    deck.audio.currentTime = 0;
    this.setDeckGainImmediate(deck, 0);
  }

  public getActiveMode(): "song" | "bridge" {
    return this.decks[this.activeDeckId].mode;
  }

  public getCurrentTime(): number {
    const t = this.decks[this.activeDeckId].audio.currentTime;
    return Number.isFinite(t) ? t : 0;
  }

  public getDuration(): number {
    const d = this.decks[this.activeDeckId].audio.duration;
    return Number.isFinite(d) ? d : 0;
  }

  public setVolume(volume: number, muted: boolean): void {
    this.volume = Math.max(0, Math.min(1, volume));
    this.muted = muted;
    const effective = this.muted ? 0 : this.volume;

    if (this.audioCtx && this.masterGain) {
      this.masterGain.gain.setValueAtTime(effective, this.audioCtx.currentTime);
    } else {
      const active = this.decks[this.activeDeckId];
      active.audio.volume = effective;
    }
  }

  public preloadUrl(url: string): void {
    if (this.disposed || !url) return;
    const standby = this.decks[this.getInactiveDeckId()];
    if (standby.loadedUrl === url) return;
    standby.audio.pause();
    standby.audio.src = url;
    standby.loadedUrl = url;
    standby.audio.load();
  }

  public async playImmediate(url: string, mode: "song" | "bridge"): Promise<void> {
    if (this.disposed) return;
    this.clearFadeTimers();
    this.ensureWebAudioGraph();

    const current = this.decks[this.activeDeckId];
    const standby = this.decks[this.getInactiveDeckId()];
    this.stopDeck(current);
    this.stopDeck(standby);

    current.mode = mode;
    this.endApproachingNotifiedForUrl = null;
    if (current.loadedUrl !== url) {
      current.audio.src = url;
      current.loadedUrl = url;
    }
    current.audio.currentTime = 0;
    this.setDeckGainImmediate(current, 1);

    try {
      await current.audio.play();
    } catch (err) {
      this.callbacks.onPlayStateChange(false);
      if (err instanceof Error && err.name !== "AbortError") {
        this.callbacks.onError(err.message);
      }
    }
  }

  /**
   * Perform a ~2s GainNode micro-crossfade from the active deck to `nextUrl` on the standby deck.
   * When `fadeSeconds <= 0` or the outgoing audio already ended, falls back to clean immediate entry.
   */
  public async crossfadeTo(
    nextUrl: string,
    nextMode: "song" | "bridge",
    fadeSeconds: number = MICRO_CROSSFADE_SECONDS,
    onFadeComplete?: () => void,
    startTimeSeconds: number = 0,
  ): Promise<void> {
    if (this.disposed) return;
    this.clearFadeTimers();
    const hasGraph = this.ensureWebAudioGraph();

    const outgoing = this.decks[this.activeDeckId];
    const incomingId = this.getInactiveDeckId();
    const incoming = this.decks[incomingId];

    if (outgoing.audio.paused || outgoing.audio.ended || fadeSeconds <= 0.1) {
      this.activeDeckId = incomingId;
      await this.playImmediate(nextUrl, nextMode);
      if (startTimeSeconds > 0) {
        incoming.audio.currentTime = startTimeSeconds;
      }
      onFadeComplete?.();
      return;
    }

    incoming.mode = nextMode;
    this.endApproachingNotifiedForUrl = null;
    if (incoming.loadedUrl !== nextUrl) {
      incoming.audio.src = nextUrl;
      incoming.loadedUrl = nextUrl;
    }
    if (startTimeSeconds > 0 && incoming.audio.readyState < 1) {
      await new Promise<void>((resolve) => {
        const onMeta = () => {
          incoming.audio.removeEventListener("loadedmetadata", onMeta);
          resolve();
        };
        incoming.audio.addEventListener("loadedmetadata", onMeta);
        window.setTimeout(() => {
          incoming.audio.removeEventListener("loadedmetadata", onMeta);
          resolve();
        }, 1500);
      });
    }
    incoming.audio.currentTime = Math.max(0, startTimeSeconds);
    this.setDeckGainImmediate(incoming, 0.001);

    // Switch logical active deck to incoming so timeline & controls target the new asset cleanly.
    this.activeDeckId = incomingId;

    try {
      await incoming.audio.play();
    } catch (err) {
      this.callbacks.onPlayStateChange(false);
      if (err instanceof Error && err.name !== "AbortError") {
        this.callbacks.onError(err.message);
      }
      return;
    }

    if (hasGraph && this.audioCtx && outgoing.gainNode && incoming.gainNode) {
      if (this.audioCtx.state === "suspended") {
        await this.audioCtx.resume().catch(() => undefined);
      }
      const now = this.audioCtx.currentTime;
      const steps = 32;
      const fadeOutCurve = new Float32Array(steps);
      const fadeInCurve = new Float32Array(steps);
      const startGain = 0.04;
      for (let i = 0; i < steps; i += 1) {
        const t = i / (steps - 1);
        const phase = t * (Math.PI / 2);
        // Song A stays gently audible beneath Song B for a few seconds, then fades smoothly out
        fadeOutCurve[i] = Math.pow(1 - t, 2.0);
        fadeInCurve[i] = startGain + (1 - startGain) * Math.pow(Math.sin(phase), 1.35);
      }

      outgoing.gainNode.gain.cancelScheduledValues(now);
      incoming.gainNode.gain.cancelScheduledValues(now);

      if (typeof outgoing.gainNode.gain.setValueCurveAtTime === "function") {
        outgoing.gainNode.gain.setValueCurveAtTime(fadeOutCurve, now, fadeSeconds);
        incoming.gainNode.gain.setValueCurveAtTime(fadeInCurve, now, fadeSeconds);
      } else {
        const end = now + fadeSeconds;
        outgoing.gainNode.gain.setValueAtTime(1, now);
        outgoing.gainNode.gain.linearRampToValueAtTime(0, end);
        incoming.gainNode.gain.setValueAtTime(0.001, now);
        incoming.gainNode.gain.linearRampToValueAtTime(1, end);
      }
    } else {
      this.setDeckGainImmediate(incoming, 1);
      this.setDeckGainImmediate(outgoing, 0);
    }

    const cleanupTimer = window.setTimeout(() => {
      if (this.disposed) return;
      this.stopDeck(outgoing);
      onFadeComplete?.();
    }, Math.round(fadeSeconds * 1000) + 80);
    this.fadeTimers.push(cleanupTimer);
  }

  public async togglePlayPause(): Promise<boolean> {
    if (this.disposed) return false;
    this.ensureWebAudioGraph();
    const active = this.decks[this.activeDeckId];
    if (active.audio.paused) {
      try {
        await active.audio.play();
        return true;
      } catch {
        return false;
      }
    }
    active.audio.pause();
    return false;
  }

  public pause(): void {
    this.decks[this.activeDeckId].audio.pause();
  }

  public seek(seconds: number): void {
    const active = this.decks[this.activeDeckId];
    const duration = Number.isFinite(active.audio.duration) ? active.audio.duration : 0;
    const clamped = duration > 0 ? Math.max(0, Math.min(seconds, duration)) : Math.max(0, seconds);
    active.audio.currentTime = clamped;
    this.endApproachingNotifiedForUrl = null;
    this.callbacks.onTimeUpdate(clamped, duration, active.mode);
  }

  public dispose(): void {
    this.disposed = true;
    this.clearFadeTimers();
    this.stopDeck(this.decks.A);
    this.stopDeck(this.decks.B);
    this.decks.A.audio.removeAttribute("src");
    this.decks.B.audio.removeAttribute("src");
    if (this.audioCtx) {
      void this.audioCtx.close().catch(() => undefined);
      this.audioCtx = null;
    }
  }
}
