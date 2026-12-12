import { useEffect, useMemo, useRef, useState } from "react";
import { Loader2, Pause, Play, RefreshCw, Sliders, Square, Wand2 } from "lucide-react";
import { TransitionInspector } from "@/features/inspector";
import {
  cancelBridgeJob,
  createBridgeJob,
  getBridgeJob,
} from "@/features/studio/studioApi";
import { usePlayerStore } from "@/stores/usePlayerStore";
import type {
  BridgeJob,
  BridgeStyle,
  EnergyDirection,
  Track,
} from "@/types/contracts";

const DURATION_OPTIONS = [8, 12, 16, 20] as const;

const STYLE_OPTIONS: { value: BridgeStyle; label: string }[] = [
  { value: "ambient", label: "Ambient" },
  { value: "piano", label: "Piano" },
  { value: "electronic", label: "Electronic" },
  { value: "cinematic", label: "Cinematic" },
];

const ENERGY_OPTIONS: { value: EnergyDirection; label: string }[] = [
  { value: "low_to_high", label: "Low → High" },
  { value: "high_to_low", label: "High → Low" },
  { value: "stable", label: "Stable" },
];

const INSTRUMENT_OPTIONS = ["piano", "synth", "strings", "pad"] as const;

export interface BridgeStudioProps {
  availableTracks?: Track[];
}

export function BridgeStudio({ availableTracks }: BridgeStudioProps) {
  const queue = usePlayerStore((s) => s.queue);
  const currentTrack = usePlayerStore((s) => s.currentTrack);
  const nextTrack = usePlayerStore((s) => s.nextTrack);
  const activeBridgeJob = usePlayerStore((s) => s.activeBridgeJob);
  const setActiveBridgeJob = usePlayerStore((s) => s.setActiveBridgeJob);
  const setActiveBridgeAsset = usePlayerStore((s) => s.setActiveBridgeAsset);

  const tracks = useMemo(() => {
    const base = availableTracks && availableTracks.length > 0 ? availableTracks : queue;
    const map = new Map<string, Track>();
    for (const t of base) map.set(t.id, t);
    if (currentTrack) map.set(currentTrack.id, currentTrack);
    if (nextTrack) map.set(nextTrack.id, nextTrack);
    return Array.from(map.values());
  }, [availableTracks, queue, currentTrack, nextTrack]);

  const [songAId, setSongAId] = useState<string>(currentTrack?.id ?? "");
  const [songBId, setSongBId] = useState<string>(nextTrack?.id ?? "");
  const [duration, setDuration] = useState<number>(12);
  const [style, setStyle] = useState<BridgeStyle>("ambient");
  const [energyDirection, setEnergyDirection] = useState<EnergyDirection>("stable");
  const [instruments, setInstruments] = useState<string[]>(["piano", "pad"]);

  const [studioJob, setStudioJob] = useState<BridgeJob | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isPlayingPreview, setIsPlayingPreview] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    if (!songAId && currentTrack?.id) setSongAId(currentTrack.id);
    if (!songBId && nextTrack?.id) setSongBId(nextTrack.id);
  }, [currentTrack?.id, nextTrack?.id, songAId, songBId]);

  const songA = useMemo(
    () => tracks.find((t) => t.id === songAId) ?? currentTrack ?? null,
    [tracks, songAId, currentTrack],
  );
  const songB = useMemo(
    () => tracks.find((t) => t.id === songBId) ?? nextTrack ?? null,
    [tracks, songBId, nextTrack],
  );

  const effectiveJob = useMemo(() => {
    if (
      studioJob &&
      studioJob.source_track_id === songA?.id &&
      studioJob.target_track_id === songB?.id
    ) {
      return studioJob;
    }
    if (
      activeBridgeJob &&
      activeBridgeJob.source_track_id === songA?.id &&
      activeBridgeJob.target_track_id === songB?.id
    ) {
      return activeBridgeJob;
    }
    return null;
  }, [studioJob, activeBridgeJob, songA?.id, songB?.id]);

  const isJobRunning =
    effectiveJob?.status === "queued" || effectiveJob?.status === "processing";

  useEffect(() => {
    if (!effectiveJob || !isJobRunning) return;

    let cancelled = false;
    const interval = window.setInterval(async () => {
      try {
        const updated = await getBridgeJob(effectiveJob.id);
        if (cancelled) return;
        setStudioJob(updated);
        if (
          updated.source_track_id === currentTrack?.id &&
          updated.target_track_id === nextTrack?.id
        ) {
          setActiveBridgeJob(updated);
          if (updated.status === "completed" && updated.result_asset) {
            setActiveBridgeAsset(updated.result_asset);
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to poll job status");
        }
      }
    }, 1500);

    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [
    effectiveJob,
    isJobRunning,
    currentTrack?.id,
    nextTrack?.id,
    setActiveBridgeJob,
    setActiveBridgeAsset,
  ]);

  useEffect(() => {
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
    };
  }, []);

  const toggleInstrument = (inst: string) => {
    setInstruments((prev) => {
      if (prev.includes(inst)) {
        return prev.length > 1 ? prev.filter((i) => i !== inst) : prev;
      }
      return [...prev, inst];
    });
  };

  const handleGenerate = async (forceRegenerate: boolean) => {
    if (!songA || !songB) {
      setError("Select both Song A and Song B first.");
      return;
    }
    if (songA.id === songB.id) {
      setError("Song A and Song B must be different tracks.");
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const job = await createBridgeJob({
        source_track_id: songA.id,
        target_track_id: songB.id,
        duration_seconds: duration,
        style,
        energy_direction: energyDirection,
        instruments,
        force_regenerate: forceRegenerate,
      });
      setStudioJob(job);
      if (songA.id === currentTrack?.id && songB.id === nextTrack?.id) {
        setActiveBridgeJob(job);
        if (job.result_asset) {
          setActiveBridgeAsset(job.result_asset);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start Bridge generation");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async () => {
    if (!effectiveJob) return;
    try {
      const cancelled = await cancelBridgeJob(effectiveJob.id);
      setStudioJob(cancelled);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel job");
    }
  };

  const handleTogglePreview = () => {
    const audioUrl = effectiveJob?.result_asset?.audio_url;
    if (!audioUrl) return;

    if (!audioRef.current || audioRef.current.src !== new URL(audioUrl, window.location.origin).href) {
      if (audioRef.current) audioRef.current.pause();
      const el = new Audio(audioUrl);
      el.onended = () => setIsPlayingPreview(false);
      el.onerror = () => {
        setIsPlayingPreview(false);
        setError("Preview audio failed to load.");
      };
      audioRef.current = el;
    }

    if (isPlayingPreview) {
      audioRef.current.pause();
      setIsPlayingPreview(false);
    } else {
      void audioRef.current.play();
      setIsPlayingPreview(true);
    }
  };

  const previewReady =
    effectiveJob?.status === "completed" && Boolean(effectiveJob.result_asset?.audio_url);

  return (
    <div className="space-y-6">
      <section
        aria-label="Bridge Studio"
        className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm dark:border-neutral-800 dark:bg-neutral-900/70"
      >
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-200 pb-4 dark:border-neutral-800">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-violet-500/15 text-violet-600 dark:text-violet-300">
              <Sliders className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight text-neutral-900 dark:text-neutral-100">
                Bridge Studio
              </h1>
              <p className="text-xs text-neutral-500 dark:text-neutral-400">
                Configure transition parameters, generate, and preview
              </p>
            </div>
          </div>

          <span className="rounded-full border border-neutral-200 px-2.5 py-1 text-[11px] font-medium text-neutral-600 dark:border-neutral-700 dark:text-neutral-300">
            Instrumental only
          </span>
        </header>

        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <label className="block space-y-1.5 text-xs">
            <span className="font-medium text-neutral-700 dark:text-neutral-300">
              Outgoing Track (Song A)
            </span>
            <select
              value={songA?.id ?? ""}
              onChange={(e) => setSongAId(e.target.value)}
              className="w-full rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 text-sm text-neutral-900 focus:border-violet-500 focus:outline-none dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-100"
            >
              <option value="" disabled>
                Select Song A...
              </option>
              {tracks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title} — {t.artist}
                </option>
              ))}
            </select>
          </label>

          <label className="block space-y-1.5 text-xs">
            <span className="font-medium text-neutral-700 dark:text-neutral-300">
              Incoming Track (Song B)
            </span>
            <select
              value={songB?.id ?? ""}
              onChange={(e) => setSongBId(e.target.value)}
              className="w-full rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 text-sm text-neutral-900 focus:border-violet-500 focus:outline-none dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-100"
            >
              <option value="" disabled>
                Select Song B...
              </option>
              {tracks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title} — {t.artist}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="mt-5 grid gap-5 sm:grid-cols-2">
          <div className="space-y-2">
            <span className="block text-xs font-medium text-neutral-700 dark:text-neutral-300">
              Duration
            </span>
            <div className="grid grid-cols-4 gap-2">
              {DURATION_OPTIONS.map((sec) => (
                <button
                  key={sec}
                  type="button"
                  onClick={() => setDuration(sec)}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition focus:outline-none focus:ring-2 focus:ring-violet-500 ${
                    duration === sec
                      ? "border-violet-500 bg-violet-500/15 text-violet-600 dark:text-violet-300"
                      : "border-neutral-200 bg-neutral-50 text-neutral-700 hover:bg-neutral-100 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-300 dark:hover:bg-neutral-800"
                  }`}
                >
                  {sec}s
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <span className="block text-xs font-medium text-neutral-700 dark:text-neutral-300">
              Style
            </span>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {STYLE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setStyle(opt.value)}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition focus:outline-none focus:ring-2 focus:ring-violet-500 ${
                    style === opt.value
                      ? "border-violet-500 bg-violet-500/15 text-violet-600 dark:text-violet-300"
                      : "border-neutral-200 bg-neutral-50 text-neutral-700 hover:bg-neutral-100 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-300 dark:hover:bg-neutral-800"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <span className="block text-xs font-medium text-neutral-700 dark:text-neutral-300">
              Energy Curve
            </span>
            <div className="grid grid-cols-3 gap-2">
              {ENERGY_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setEnergyDirection(opt.value)}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition focus:outline-none focus:ring-2 focus:ring-violet-500 ${
                    energyDirection === opt.value
                      ? "border-violet-500 bg-violet-500/15 text-violet-600 dark:text-violet-300"
                      : "border-neutral-200 bg-neutral-50 text-neutral-700 hover:bg-neutral-100 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-300 dark:hover:bg-neutral-800"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <span className="block text-xs font-medium text-neutral-700 dark:text-neutral-300">
              Instruments
            </span>
            <div className="grid grid-cols-4 gap-2">
              {INSTRUMENT_OPTIONS.map((inst) => {
                const active = instruments.includes(inst);
                return (
                  <button
                    key={inst}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleInstrument(inst)}
                    className={`rounded-xl border px-3 py-2 text-xs font-medium capitalize transition focus:outline-none focus:ring-2 focus:ring-violet-500 ${
                      active
                        ? "border-violet-500 bg-violet-500/15 text-violet-600 dark:text-violet-300"
                        : "border-neutral-200 bg-neutral-50 text-neutral-700 hover:bg-neutral-100 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-300 dark:hover:bg-neutral-800"
                    }`}
                  >
                    {inst}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-600 dark:text-rose-300"
          >
            {error}
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={submitting || isJobRunning || !songA || !songB}
            onClick={() => handleGenerate(false)}
            className="inline-flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-violet-500 focus:outline-none focus:ring-2 focus:ring-violet-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting || isJobRunning ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Wand2 className="h-4 w-4" aria-hidden="true" />
            )}
            {isJobRunning ? "Generating Bridge..." : "Generate Bridge"}
          </button>

          <button
            type="button"
            disabled={submitting || isJobRunning || !songA || !songB}
            onClick={() => handleGenerate(true)}
            className="inline-flex items-center gap-2 rounded-xl border border-neutral-200 bg-neutral-50 px-3.5 py-2.5 text-xs font-medium text-neutral-700 transition hover:bg-neutral-100 focus:outline-none focus:ring-2 focus:ring-violet-500 disabled:cursor-not-allowed disabled:opacity-50 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-200 dark:hover:bg-neutral-800"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Regenerate
          </button>

          {isJobRunning && (
            <button
              type="button"
              onClick={handleCancel}
              className="inline-flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs font-medium text-rose-600 transition hover:bg-rose-500/20 focus:outline-none focus:ring-2 focus:ring-rose-400 dark:text-rose-300"
            >
              <Square className="h-3.5 w-3.5" aria-hidden="true" />
              Cancel
            </button>
          )}

          {previewReady && (
            <button
              type="button"
              onClick={handleTogglePreview}
              className="ml-auto inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-400"
            >
              {isPlayingPreview ? (
                <>
                  <Pause className="h-4 w-4" aria-hidden="true" />
                  Pause Preview
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" aria-hidden="true" />
                  Preview Bridge
                </>
              )}
            </button>
          )}
        </div>
      </section>

      <TransitionInspector
        songA={songA}
        songB={songB}
        job={effectiveJob}
        asset={effectiveJob?.result_asset ?? null}
      />
    </div>
  );
}
