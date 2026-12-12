import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Cpu,
  Download,
  History,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
} from "lucide-react";
import { usePlayerStore } from "@/stores/usePlayerStore";
import { usePlayerFeatureStore } from "@/stores/usePlayerFeatureStore";
import type { BridgeAsset, BridgeJob, Track } from "@/types/contracts";
import {
  createBridgeJob,
  deleteBridgeAsset,
  formatRelativeTimestamp,
  formatSeconds,
  listBridgeAssets,
  listBridgeJobs,
  resolveAssetUrl,
} from "@/features/player";

interface BridgeHistoryViewProps {
  /** Optional map from track UUID to Track metadata provided by Library/App Shell. */
  trackLookup?: Record<string, Track>;
}

export function BridgeHistoryView({ trackLookup = {} }: BridgeHistoryViewProps) {
  const queryClient = useQueryClient();
  const queue = usePlayerStore((s) => s.queue);
  const playbackHistory = usePlayerFeatureStore((s) => s.playbackHistory);

  const previewAudioRef = useRef<HTMLAudioElement | null>(null);
  const [previewingAssetId, setPreviewingAssetId] = useState<string | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const mergedTrackMap = useMemo(() => {
    const map: Record<string, Track> = { ...trackLookup };
    for (const track of playbackHistory) {
      if (!map[track.id]) map[track.id] = track;
    }
    for (const track of queue) {
      if (!map[track.id]) map[track.id] = track;
    }
    return map;
  }, [trackLookup, playbackHistory, queue]);

  const assetsQuery = useQuery({
    queryKey: ["bridge-history-assets"],
    queryFn: () => listBridgeAssets(100),
  });

  const jobsQuery = useQuery({
    queryKey: ["bridge-history-jobs"],
    queryFn: () => listBridgeJobs({ limit: 100 }),
  });

  const jobById = useMemo(() => {
    const lookup: Record<string, BridgeJob> = {};
    for (const job of jobsQuery.data ?? []) {
      lookup[job.id] = job;
    }
    return lookup;
  }, [jobsQuery.data]);

  const deleteMutation = useMutation({
    mutationFn: (assetId: string) => deleteBridgeAsset(assetId),
    onSuccess: (_, assetId) => {
      if (previewingAssetId === assetId && previewAudioRef.current) {
        previewAudioRef.current.pause();
        setPreviewingAssetId(null);
      }
      void queryClient.invalidateQueries({ queryKey: ["bridge-history-assets"] });
      void queryClient.invalidateQueries({ queryKey: ["bridge-history-jobs"] });
    },
  });

  const regenerateMutation = useMutation({
    mutationFn: (asset: BridgeAsset) => {
      const linkedJob = jobById[asset.job_id];
      return createBridgeJob({
        source_track_id: asset.source_track_id,
        target_track_id: asset.target_track_id,
        duration_seconds: linkedJob?.plan?.duration_seconds ?? Math.max(8, Math.min(20, Math.round(asset.duration_seconds))),
        style: linkedJob?.plan?.style ?? "ambient",
        energy_direction: linkedJob?.plan?.energy_direction ?? "stable",
        instruments: linkedJob?.plan?.instruments ?? ["piano", "pad"],
        force_regenerate: true,
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["bridge-history-assets"] });
      void queryClient.invalidateQueries({ queryKey: ["bridge-history-jobs"] });
    },
  });

  useEffect(() => {
    return () => {
      if (previewAudioRef.current) {
        previewAudioRef.current.pause();
        previewAudioRef.current.removeAttribute("src");
        previewAudioRef.current = null;
      }
    };
  }, []);

  const togglePreview = async (asset: BridgeAsset) => {
    setPreviewError(null);
    if (previewingAssetId === asset.id && previewAudioRef.current) {
      previewAudioRef.current.pause();
      setPreviewingAssetId(null);
      return;
    }

    if (previewAudioRef.current) {
      previewAudioRef.current.pause();
    }

    const audio = new Audio(resolveAssetUrl(asset.audio_url));
    audio.onended = () => setPreviewingAssetId(null);
    audio.onerror = () => {
      setPreviewError("Unable to stream this Bridge preview.");
      setPreviewingAssetId(null);
    };
    previewAudioRef.current = audio;
    setPreviewingAssetId(asset.id);
    try {
      await audio.play();
    } catch {
      setPreviewError("Playback was blocked or interrupted by the browser.");
      setPreviewingAssetId(null);
    }
  };

  const formatTrackName = (trackId: string): string => {
    const found = mergedTrackMap[trackId];
    return found ? `${found.title} — ${found.artist}` : `Track ${trackId.slice(0, 8)}`;
  };

  const assets = assetsQuery.data ?? [];

  return (
    <section className="mx-auto w-full max-w-5xl space-y-6 p-4 md:p-8 pb-28">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <History className="h-5 w-5 text-rose-500" />
            <h1 className="text-2xl font-bold tracking-tight">Bridge History</h1>
          </div>
          <p className="text-sm text-neutral-500 dark:text-neutral-400">
            Previously generated transitions with generator attribution, preview, regeneration, and local save.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            void assetsQuery.refetch();
            void jobsQuery.refetch();
          }}
          className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-300 dark:border-neutral-700 px-3.5 py-2 text-xs font-medium hover:bg-neutral-100 dark:hover:bg-neutral-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${assetsQuery.isFetching ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </button>
      </header>

      {previewError && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-700 dark:text-rose-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{previewError}</span>
        </div>
      )}

      {assetsQuery.isLoading ? (
        <div className="space-y-3" aria-label="Loading Bridge history">
          {[0, 1, 2].map((skeleton) => (
            <div
              key={skeleton}
              className="h-24 animate-pulse motion-reduce:animate-none rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-neutral-100 dark:bg-neutral-900"
            />
          ))}
        </div>
      ) : assetsQuery.isError ? (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/5 p-6 text-center space-y-3">
          <p className="text-sm font-medium text-rose-600 dark:text-rose-400">
            Could not load Bridge history.
          </p>
          <button
            type="button"
            onClick={() => void assetsQuery.refetch()}
            className="rounded-xl bg-rose-500 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-600"
          >
            Try Again
          </button>
        </div>
      ) : assets.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-neutral-300 dark:border-neutral-800 p-10 text-center space-y-2">
          <History className="mx-auto h-8 w-8 text-neutral-400" />
          <p className="text-sm font-semibold">No Bridges generated yet</p>
          <p className="text-xs text-neutral-500 dark:text-neutral-400">
            Play tracks in a queue or create a transition in Bridge Studio to see generated assets here.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {assets.map((asset) => {
            const linkedJob = jobById[asset.job_id];
            const isHostedAi = asset.generator_source === "hosted_ai";
            const isPreviewing = previewingAssetId === asset.id;

            return (
              <article
                key={asset.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-4 shadow-sm"
              >
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        isHostedAi
                          ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                          : "bg-sky-500/15 text-sky-700 dark:text-sky-300"
                      }`}
                    >
                      {isHostedAi ? <Sparkles className="h-3 w-3" /> : <Cpu className="h-3 w-3" />}
                      <span>{isHostedAi ? "Hosted AI" : "MIDI / FluidSynth fallback"}</span>
                    </span>

                    <span className="text-xs tabular-nums text-neutral-500 dark:text-neutral-400">
                      {formatSeconds(asset.duration_seconds)}
                    </span>

                    {linkedJob && (
                      <span className="rounded-md bg-neutral-100 dark:bg-neutral-800 px-2 py-0.5 text-[11px] text-neutral-600 dark:text-neutral-300 capitalize">
                        {linkedJob.status}
                      </span>
                    )}

                    <span className="text-xs text-neutral-400">
                      {formatRelativeTimestamp(asset.created_at)}
                    </span>
                  </div>

                  <p className="truncate text-sm font-semibold">
                    {formatTrackName(asset.source_track_id)}{" "}
                    <span className="text-rose-500">→</span>{" "}
                    {formatTrackName(asset.target_track_id)}
                  </p>

                  {linkedJob?.plan && (
                    <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                      {Math.round(linkedJob.plan.bridge_bpm)} BPM • {linkedJob.plan.bridge_key}{" "}
                      {linkedJob.plan.bridge_scale} • {linkedJob.plan.style}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => void togglePreview(asset)}
                    aria-label={isPreviewing ? "Pause Bridge preview" : "Replay Bridge preview"}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-neutral-900 text-white dark:bg-white dark:text-neutral-950 px-3 py-2 text-xs font-semibold hover:opacity-90 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                  >
                    {isPreviewing ? (
                      <>
                        <Pause className="h-3.5 w-3.5 fill-current" />
                        <span>Pause</span>
                      </>
                    ) : (
                      <>
                        <Play className="h-3.5 w-3.5 fill-current" />
                        <span>Replay</span>
                      </>
                    )}
                  </button>

                  <button
                    type="button"
                    onClick={() => regenerateMutation.mutate(asset)}
                    disabled={regenerateMutation.isPending}
                    aria-label="Regenerate Bridge"
                    className="inline-flex items-center gap-1 rounded-xl border border-neutral-300 dark:border-neutral-700 px-3 py-2 text-xs font-medium hover:bg-neutral-100 dark:hover:bg-neutral-800 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    <span className="hidden md:inline">Regenerate</span>
                  </button>

                  <a
                    href={resolveAssetUrl(asset.audio_url)}
                    download={`bridge-${asset.id.slice(0, 8)}.mp3`}
                    aria-label="Save Bridge audio locally"
                    className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-neutral-300 dark:border-neutral-700 text-neutral-600 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                  >
                    <Download className="h-4 w-4" />
                  </a>

                  <button
                    type="button"
                    onClick={() => deleteMutation.mutate(asset.id)}
                    disabled={deleteMutation.isPending}
                    aria-label="Delete Bridge asset"
                    className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-neutral-300 dark:border-neutral-700 text-neutral-500 hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-600 dark:hover:text-rose-400 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
