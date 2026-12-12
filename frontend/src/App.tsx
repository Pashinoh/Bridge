import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Cpu,
  Moon,
  Pause,
  Play,
  RotateCcw,
  Settings as SettingsIcon,
  Sliders,
  Sparkles,
  Sun,
} from "lucide-react";
import { AppShell, ThemeProvider, type AppRoute, useTheme } from "@/components/layout";
import { HomeView, fetchGuestDemo } from "@/features/demo";
import { BridgeHistoryView } from "@/features/history";
import { LibraryView, PlaylistsView, listTracks } from "@/features/library";
import {
  BridgeStatusPill,
  createBridgeJob,
  getBridgeJob,
  getHonestBridgeStatus,
  playbackController,
  resolveAssetUrl,
  usePlayerFeatureStore,
} from "@/features/player";
import { usePlayerStore } from "@/stores/usePlayerStore";
import type { BridgeJob, BridgeStyle, EnergyDirection, Track } from "@/types/contracts";

function StudioFallbackView({ tracks }: { tracks: Track[] }) {
  const { currentTrack, nextTrack } = usePlayerStore();
  const { bridgeParams, setBridgeParams } = usePlayerFeatureStore();

  const [sourceId, setSourceId] = useState<string>(currentTrack?.id ?? tracks[0]?.id ?? "");
  const [targetId, setTargetId] = useState<string>(nextTrack?.id ?? tracks[1]?.id ?? "");
  const [studioJob, setStudioJob] = useState<BridgeJob | null>(null);
  const [previewPlaying, setPreviewPlaying] = useState(false);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    if (!sourceId && (currentTrack?.id || tracks[0]?.id)) {
      setSourceId(currentTrack?.id ?? tracks[0]?.id ?? "");
    }
    if (!targetId && (nextTrack?.id || tracks[1]?.id)) {
      setTargetId(nextTrack?.id ?? tracks[1]?.id ?? "");
    }
  }, [currentTrack, nextTrack, tracks, sourceId, targetId]);

  useEffect(() => {
    if (!studioJob || (studioJob.status !== "queued" && studioJob.status !== "processing")) {
      return;
    }
    const timer = window.setTimeout(() => {
      void getBridgeJob(studioJob.id)
        .then(setStudioJob)
        .catch(() => undefined);
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [studioJob]);

  useEffect(() => {
    return () => {
      if (previewAudioRef.current) {
        previewAudioRef.current.pause();
        previewAudioRef.current = null;
      }
    };
  }, []);

  const generateMutation = useMutation({
    mutationFn: (forceRegenerate: boolean) =>
      createBridgeJob({
        source_track_id: sourceId,
        target_track_id: targetId,
        duration_seconds: bridgeParams.duration_seconds,
        style: bridgeParams.style,
        energy_direction: bridgeParams.energy_direction,
        instruments: bridgeParams.instruments,
        force_regenerate: forceRegenerate,
      }),
    onSuccess: (job) => {
      setStudioJob(job);
    },
  });

  const toggleInstrument = (inst: string) => {
    const exists = bridgeParams.instruments.includes(inst);
    const updated = exists
      ? bridgeParams.instruments.filter((i) => i !== inst)
      : [...bridgeParams.instruments, inst];
    setBridgeParams({ instruments: updated.length > 0 ? updated : ["piano"] });
  };

  const togglePreview = async () => {
    if (!studioJob?.result_asset) return;
    if (previewPlaying && previewAudioRef.current) {
      previewAudioRef.current.pause();
      setPreviewPlaying(false);
      return;
    }
    if (previewAudioRef.current) previewAudioRef.current.pause();
    const audio = new Audio(resolveAssetUrl(studioJob.result_asset.audio_url));
    audio.onended = () => setPreviewPlaying(false);
    previewAudioRef.current = audio;
    setPreviewPlaying(true);
    await audio.play().catch(() => setPreviewPlaying(false));
  };

  return (
    <section className="mx-auto w-full max-w-4xl space-y-6 p-4 md:p-8">
      <header className="space-y-1">
        <div className="flex items-center gap-2">
          <Sliders className="h-5 w-5 text-rose-500" />
          <h1 className="text-2xl font-bold tracking-tight">Bridge Studio</h1>
        </div>
        <p className="text-sm text-neutral-500 dark:text-neutral-400">
          Configure Song A → Song B transition parameters, generate or regenerate Bridges, and preview results.
        </p>
      </header>

      <div className="rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-5 space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="space-y-1.5 text-xs font-medium">
            <span className="text-neutral-500">Outgoing Track (Song A)</span>
            <select
              value={sourceId}
              onChange={(e) => setSourceId(e.target.value)}
              className="w-full rounded-xl border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-2 text-sm"
            >
              <option value="">Select Song A...</option>
              {tracks.map((t) => (
                <option key={t.id} value={t.id} className="bg-white dark:bg-neutral-900">
                  {t.title} — {t.artist}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1.5 text-xs font-medium">
            <span className="text-neutral-500">Incoming Track (Song B)</span>
            <select
              value={targetId}
              onChange={(e) => setTargetId(e.target.value)}
              className="w-full rounded-xl border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-2 text-sm"
            >
              <option value="">Select Song B...</option>
              {tracks.map((t) => (
                <option key={t.id} value={t.id} className="bg-white dark:bg-neutral-900">
                  {t.title} — {t.artist}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div className="space-y-1.5 text-xs font-medium">
            <span className="text-neutral-500">Duration</span>
            <div className="grid grid-cols-4 gap-1.5">
              {([8, 12, 16, 20] as const).map((sec) => (
                <button
                  key={sec}
                  type="button"
                  onClick={() => setBridgeParams({ duration_seconds: sec })}
                  className={`rounded-xl border py-2 text-xs font-semibold ${
                    bridgeParams.duration_seconds === sec
                      ? "border-rose-500 bg-rose-500/15 text-rose-600 dark:text-rose-300"
                      : "border-neutral-300 dark:border-neutral-700"
                  }`}
                >
                  {sec}s
                </button>
              ))}
            </div>
          </div>

          <label className="space-y-1.5 text-xs font-medium">
            <span className="text-neutral-500">Style</span>
            <select
              value={bridgeParams.style}
              onChange={(e) => setBridgeParams({ style: e.target.value as BridgeStyle })}
              className="w-full rounded-xl border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-2 text-sm capitalize"
            >
              {(["ambient", "piano", "electronic", "cinematic"] as const).map((st) => (
                <option key={st} value={st} className="bg-white dark:bg-neutral-900">
                  {st}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1.5 text-xs font-medium">
            <span className="text-neutral-500">Energy Curve</span>
            <select
              value={bridgeParams.energy_direction}
              onChange={(e) => setBridgeParams({ energy_direction: e.target.value as EnergyDirection })}
              className="w-full rounded-xl border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-2 text-sm"
            >
              <option value="low_to_high" className="bg-white dark:bg-neutral-900">
                Low → High
              </option>
              <option value="high_to_low" className="bg-white dark:bg-neutral-900">
                High → Low
              </option>
              <option value="stable" className="bg-white dark:bg-neutral-900">
                Stable
              </option>
            </select>
          </label>
        </div>

        <div className="space-y-1.5 text-xs font-medium">
          <span className="text-neutral-500">Instruments (Instrumental only)</span>
          <div className="flex flex-wrap gap-2">
            {(["piano", "synth", "strings", "pad"] as const).map((inst) => {
              const active = bridgeParams.instruments.includes(inst);
              return (
                <button
                  key={inst}
                  type="button"
                  onClick={() => toggleInstrument(inst)}
                  className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold capitalize ${
                    active
                      ? "border-rose-500 bg-rose-500/15 text-rose-600 dark:text-rose-300"
                      : "border-neutral-300 dark:border-neutral-700 text-neutral-500"
                  }`}
                >
                  {inst}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 pt-2">
          <button
            type="button"
            disabled={!sourceId || !targetId || sourceId === targetId || generateMutation.isPending}
            onClick={() => generateMutation.mutate(false)}
            className="inline-flex items-center gap-2 rounded-xl bg-rose-500 px-4 py-2.5 text-xs font-semibold text-white hover:bg-rose-600 disabled:opacity-50"
          >
            <Sparkles className="h-4 w-4" />
            <span>Generate Bridge</span>
          </button>

          <button
            type="button"
            disabled={!sourceId || !targetId || sourceId === targetId || generateMutation.isPending}
            onClick={() => generateMutation.mutate(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-300 dark:border-neutral-700 px-4 py-2.5 text-xs font-semibold hover:bg-neutral-100 dark:hover:bg-neutral-800 disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Force Regenerate</span>
          </button>

          {studioJob?.result_asset && (
            <button
              type="button"
              onClick={() => void togglePreview()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-neutral-900 text-white dark:bg-white dark:text-neutral-950 px-4 py-2.5 text-xs font-semibold"
            >
              {previewPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              <span>{previewPlaying ? "Stop Preview" : "Preview Bridge"}</span>
            </button>
          )}
        </div>

        {sourceId && targetId && sourceId === targetId && (
          <p className="text-xs text-amber-600 dark:text-amber-400">
            Song A and Song B must be different tracks.
          </p>
        )}

        {studioJob && (
          <div className="rounded-xl border border-neutral-200 dark:border-neutral-800 bg-neutral-50 dark:bg-neutral-950/60 p-4 text-xs space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold capitalize">Status: {studioJob.status}</span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-semibold ${
                  studioJob.generator_source === "hosted_ai"
                    ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                    : "bg-sky-500/15 text-sky-700 dark:text-sky-300"
                }`}
              >
                {studioJob.generator_source === "hosted_ai" ? (
                  <>
                    <Sparkles className="h-3 w-3" /> Hosted AI
                  </>
                ) : (
                  <>
                    <Cpu className="h-3 w-3" /> MIDI / FluidSynth fallback
                  </>
                )}
                {studioJob.cached ? " • Cached" : " • Live"}
              </span>
            </div>
            {studioJob.plan && <p className="text-neutral-500 dark:text-neutral-400">{studioJob.plan.prompt}</p>}
            {studioJob.error_message && (
              <p className="text-rose-600 dark:text-rose-400">{studioJob.error_message}</p>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

function InspectorFallbackView() {
  const {
    currentTrack,
    nextTrack,
    playbackState,
    autoplay,
    repeatMode,
    activeBridgeJob,
    activeBridgeAsset,
  } = usePlayerStore();
  const { prebufferedBlobUrl } = usePlayerFeatureStore();

  const status = getHonestBridgeStatus({
    playbackState,
    job: activeBridgeJob,
    asset: activeBridgeAsset,
    prebufferedBlobUrl,
    currentTrack,
    nextTrack,
    autoplay,
    repeatMode,
  });

  const renderTrackCard = (label: string, track: Track | null) => (
    <div className="rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-4 space-y-3">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400">{label}</p>
      {!track ? (
        <p className="text-xs text-neutral-500">Not selected</p>
      ) : (
        <>
          <div>
            <p className="font-semibold truncate">{track.title}</p>
            <p className="text-xs text-neutral-500 truncate">{track.artist}</p>
          </div>
          <div className="grid grid-cols-3 gap-2 text-xs">
            <div className="rounded-xl bg-neutral-100 dark:bg-neutral-800/80 p-2.5">
              <p className="text-[10px] text-neutral-400">BPM</p>
              <p className="font-semibold tabular-nums">
                {track.analysis?.bpm ? Math.round(track.analysis.bpm) : "Unavailable"}
              </p>
            </div>
            <div className="rounded-xl bg-neutral-100 dark:bg-neutral-800/80 p-2.5">
              <p className="text-[10px] text-neutral-400">Key / Scale</p>
              <p className="font-semibold">
                {track.analysis?.key
                  ? `${track.analysis.key} ${track.analysis.scale ?? ""}`
                  : "Unavailable"}
              </p>
            </div>
            <div className="rounded-xl bg-neutral-100 dark:bg-neutral-800/80 p-2.5">
              <p className="text-[10px] text-neutral-400">Availability</p>
              <p className="font-semibold capitalize">
                {track.analysis?.availability ?? "unavailable"}
              </p>
            </div>
          </div>
          {track.analysis?.energy_profile?.curve && track.analysis.energy_profile.curve.length > 0 && (
            <div className="space-y-1">
              <p className="text-[10px] uppercase tracking-wider text-neutral-400">Energy Profile</p>
              <div className="flex items-end gap-1 h-12">
                {track.analysis.energy_profile.curve.map((val, idx) => (
                  <div
                    key={idx}
                    style={{ height: `${Math.max(12, Math.round(val * 100))}%` }}
                    className="flex-1 rounded-sm bg-rose-500/75"
                  />
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );

  return (
    <section className="mx-auto w-full max-w-5xl space-y-6 p-4 md:p-8">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Activity className="h-5 w-5 text-rose-500" />
            <h1 className="text-2xl font-bold tracking-tight">AI Transition Inspector</h1>
          </div>
          <p className="text-sm text-neutral-500 dark:text-neutral-400">
            Transparent analysis telemetry, transition plan parameters, cache status, and generator attribution.
          </p>
        </div>

        <BridgeStatusPill
          label={status.label}
          sourceBadge={status.sourceBadge}
          isReady={status.isReady}
          cached={activeBridgeJob?.cached}
        />
      </header>

      <div className="grid gap-4 md:grid-cols-2">
        {renderTrackCard("Outgoing Track (Song A)", currentTrack)}
        {renderTrackCard("Incoming Target (Song B)", nextTrack)}
      </div>

      <div className="rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-5 space-y-3 text-xs">
        <h2 className="text-sm font-semibold">Active Transition Telemetry</h2>
        <div className="grid gap-3 sm:grid-cols-4">
          <div>
            <p className="text-neutral-400">Generator Source</p>
            <p className="font-semibold">
              {activeBridgeAsset?.generator_source === "hosted_ai"
                ? "Hosted AI"
                : activeBridgeAsset?.generator_source === "fluidsynth_fallback"
                  ? "MIDI / FluidSynth fallback"
                  : activeBridgeJob?.provider ?? "Pending"}
            </p>
          </div>
          <div>
            <p className="text-neutral-400">Cache Mode</p>
            <p className="font-semibold">
              {activeBridgeJob ? (activeBridgeJob.cached ? "Loaded from Cache" : "Live Generation") : "—"}
            </p>
          </div>
          <div>
            <p className="text-neutral-400">Direction & Duration</p>
            <p className="font-semibold">
              {activeBridgeJob?.plan
                ? `${activeBridgeJob.plan.energy_direction.replace("_", " ")} • ${activeBridgeJob.plan.duration_seconds}s`
                : "—"}
            </p>
          </div>
          <div>
            <p className="text-neutral-400">Pre-Buffered Ready</p>
            <p className="font-semibold">{prebufferedBlobUrl ? "Yes (Blob Ready)" : "No"}</p>
          </div>
        </div>
      </div>
    </section>
  );
}

function SettingsView() {
  const { theme, toggleTheme } = useTheme();
  const { autoplay, setAutoplay } = usePlayerStore();
  const { bridgeParams, setBridgeParams } = usePlayerFeatureStore();

  return (
    <section className="mx-auto w-full max-w-3xl space-y-6 p-4 md:p-8">
      <header className="space-y-1">
        <div className="flex items-center gap-2">
          <SettingsIcon className="h-5 w-5 text-rose-500" />
          <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        </div>
        <p className="text-sm text-neutral-500 dark:text-neutral-400">
          Appearance, playback automation, and default transition parameters.
        </p>
      </header>

      <div className="space-y-3 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-5 text-sm">
        <div className="flex items-center justify-between py-2 border-b border-neutral-200 dark:border-neutral-800">
          <div>
            <p className="font-semibold">Theme</p>
            <p className="text-xs text-neutral-500">Switch between Dark and Light appearance</p>
          </div>
          <button
            type="button"
            onClick={toggleTheme}
            className="inline-flex items-center gap-2 rounded-xl border border-neutral-300 dark:border-neutral-700 px-3.5 py-2 text-xs font-semibold"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            <span className="capitalize">{theme}</span>
          </button>
        </div>

        <div className="flex items-center justify-between py-2 border-b border-neutral-200 dark:border-neutral-800">
          <div>
            <p className="font-semibold">Autoplay & Automatic Bridges</p>
            <p className="text-xs text-neutral-500">
              When OFF, playback stops at the end of Song A without triggering a Bridge.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setAutoplay(!autoplay)}
            className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${
              autoplay ? "bg-rose-500 text-white" : "border border-neutral-300 dark:border-neutral-700"
            }`}
          >
            {autoplay ? "Enabled" : "Disabled"}
          </button>
        </div>

        <div className="flex items-center justify-between py-2">
          <div>
            <p className="font-semibold">Default Bridge Duration</p>
            <p className="text-xs text-neutral-500">Applied to eager background transition preparation</p>
          </div>
          <select
            value={bridgeParams.duration_seconds}
            onChange={(e) =>
              setBridgeParams({ duration_seconds: Number(e.target.value) as 8 | 12 | 16 | 20 })
            }
            className="rounded-xl border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-1.5 text-xs font-semibold"
          >
            {([8, 12, 16, 20] as const).map((sec) => (
              <option key={sec} value={sec} className="bg-white dark:bg-neutral-900">
                {sec} seconds
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-5 text-xs text-neutral-500 dark:text-neutral-400 space-y-1.5">
        <p className="font-semibold text-neutral-900 dark:text-neutral-100">Keyboard Shortcuts</p>
        <p>Space: Play / Pause • Left / Right Arrow: Seek ±5s • Shift + Left / Right: Previous / Next (bypasses Bridge) • M: Mute • Q: Toggle Queue</p>
      </div>
    </section>
  );
}

export function App() {
  const queryClient = useQueryClient();
  const [route, setRoute] = useState<AppRoute>("home");
  const [demoError, setDemoError] = useState<string | null>(null);

  const tracksQuery = useQuery({
    queryKey: ["library-tracks", { sort: "recent" }],
    queryFn: () => listTracks({ sort: "recent", limit: 100 }),
  });

  const demoMutation = useMutation({
    mutationFn: fetchGuestDemo,
    onSuccess: (demo) => {
      setDemoError(null);
      if (demo.tracks.length > 0) {
        const alreadyOnFirstTrack = usePlayerStore.getState().currentTrack?.id === demo.tracks[0]?.id;
        usePlayerStore.getState().setQueue(demo.tracks, 0);
        if (alreadyOnFirstTrack && demo.tracks[0]) {
          playbackController.activateTrackImmediately(demo.tracks[0]);
        }
      }
      void queryClient.invalidateQueries({ queryKey: ["library-tracks"] });
      void queryClient.invalidateQueries({ queryKey: ["library-playlists"] });
      void queryClient.invalidateQueries({ queryKey: ["bridge-history-assets"] });
      void queryClient.invalidateQueries({ queryKey: ["bridge-history-jobs"] });
    },
    onError: (err) => {
      setDemoError(err instanceof Error ? err.message : "Could not start Guest Demo.");
    },
  });

  const trackLookup = useMemo(() => {
    const map: Record<string, Track> = {};
    for (const track of tracksQuery.data ?? []) {
      map[track.id] = track;
    }
    return map;
  }, [tracksQuery.data]);

  return (
    <ThemeProvider>
      <AppShell
        activeRoute={route}
        onNavigate={setRoute}
        onStartDemo={() => demoMutation.mutate()}
        isStartingDemo={demoMutation.isPending}
      >
        {route === "home" && (
          <HomeView
            onStartDemo={() => demoMutation.mutate()}
            isStartingDemo={demoMutation.isPending}
            demoBannerError={demoError}
            onNavigateToLibrary={() => setRoute("library")}
            onNavigateToPlaylists={() => setRoute("playlists")}
          />
        )}
        {route === "library" && <LibraryView />}
        {route === "playlists" && <PlaylistsView />}
        {route === "studio" && <StudioFallbackView tracks={tracksQuery.data ?? []} />}
        {route === "inspector" && <InspectorFallbackView />}
        {route === "history" && <BridgeHistoryView trackLookup={trackLookup} />}
        {route === "settings" && <SettingsView />}
      </AppShell>
    </ThemeProvider>
  );
}

export default App;
