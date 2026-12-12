import { Activity, Cpu, Database, Disc3, Sparkles, Volume2 } from "lucide-react";
import { usePlayerStore } from "@/stores/usePlayerStore";
import type {
  AvailabilityStatus,
  BridgeAsset,
  BridgeJob,
  BridgeJobStatus,
  GeneratorSource,
  Track,
} from "@/types/contracts";

export interface TransitionInspectorProps {
  songA?: Track | null;
  songB?: Track | null;
  job?: BridgeJob | null;
  asset?: BridgeAsset | null;
}

function getStatusLabel(
  status?: BridgeJobStatus,
  source?: GeneratorSource | null,
): { text: string; tone: string } {
  if (!status) {
    return {
      text: "Preparing transition",
      tone: "bg-neutral-200 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300",
    };
  }
  switch (status) {
    case "queued":
      return {
        text: "Preparing transition",
        tone: "bg-amber-500/15 text-amber-600 dark:text-amber-300",
      };
    case "processing":
      return {
        text: "Generating Bridge",
        tone: "bg-sky-500/15 text-sky-600 dark:text-sky-300",
      };
    case "completed":
      if (source === "fluidsynth_fallback") {
        return {
          text: "Using MIDI fallback",
          tone: "bg-amber-500/15 text-amber-600 dark:text-amber-300",
        };
      }
      return {
        text: "Bridge ready",
        tone: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300",
      };
    case "failed":
    case "expired":
      return {
        text: "Transition unavailable",
        tone: "bg-rose-500/15 text-rose-600 dark:text-rose-300",
      };
    case "cancelled":
      return {
        text: "Cancelled",
        tone: "bg-neutral-200 text-neutral-600 dark:bg-neutral-800 dark:text-neutral-400",
      };
  }
}

function formatKeyScale(
  key?: string | null,
  scale?: string | null,
  confidence?: number | null,
  availability?: AvailabilityStatus,
): string {
  if (!key || availability === "unavailable") {
    return "Unavailable";
  }
  const base = scale ? `${key} ${scale}` : key;
  if (confidence !== null && confidence !== undefined) {
    return `${base} (est. ${Math.round(confidence * 100)}%)`;
  }
  return `${base} (estimated)`;
}

function formatBpm(bpm?: number | null, confidence?: number | null): string {
  if (!bpm) return "Unavailable";
  if (confidence !== null && confidence !== undefined) {
    return `${Math.round(bpm)} BPM (${Math.round(confidence * 100)}%)`;
  }
  return `${Math.round(bpm)} BPM (est.)`;
}

function SourceBadge({ source }: { source?: GeneratorSource | null }) {
  if (source === "hosted_ai") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-violet-500/15 px-2.5 py-1 text-xs font-medium text-violet-600 dark:text-violet-300">
        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
        Hosted AI
      </span>
    );
  }
  if (source === "fluidsynth_fallback") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/15 px-2.5 py-1 text-xs font-medium text-amber-600 dark:text-amber-300">
        <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
        MIDI / FluidSynth Fallback
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-neutral-200 px-2.5 py-1 text-xs font-medium text-neutral-600 dark:bg-neutral-800 dark:text-neutral-400">
      Pending source
    </span>
  );
}

function EnergyBars({
  label,
  curve,
  accentClass,
}: {
  label: string;
  curve?: number[] | null;
  accentClass: string;
}) {
  const points = curve && curve.length > 0 ? curve.slice(0, 16) : null;
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs text-neutral-500 dark:text-neutral-400">
        <span>{label}</span>
        <span>{points ? `${points.length} pts` : "Unavailable"}</span>
      </div>
      <div className="flex h-10 items-end gap-1 rounded-lg bg-neutral-100 p-1.5 dark:bg-neutral-950/70">
        {points ? (
          points.map((val, idx) => (
            <div
              key={idx}
              className={`flex-1 rounded-sm transition-all ${accentClass}`}
              style={{ height: `${Math.max(12, Math.min(100, Math.round(val * 100)))}%` }}
              title={`Energy ${Math.round(val * 100)}%`}
            />
          ))
        ) : (
          <span className="m-auto text-[11px] text-neutral-400">
            No energy curve data
          </span>
        )}
      </div>
    </div>
  );
}

export function TransitionInspector({
  songA: propSongA,
  songB: propSongB,
  job: propJob,
  asset: propAsset,
}: TransitionInspectorProps) {
  const storeCurrent = usePlayerStore((s) => s.currentTrack);
  const storeNext = usePlayerStore((s) => s.nextTrack);
  const storeJob = usePlayerStore((s) => s.activeBridgeJob);
  const storeAsset = usePlayerStore((s) => s.activeBridgeAsset);

  const songA = propSongA !== undefined ? propSongA : storeCurrent;
  const songB = propSongB !== undefined ? propSongB : storeNext;
  const job = propJob !== undefined ? propJob : storeJob;
  const asset = propAsset !== undefined ? propAsset : storeAsset ?? job?.result_asset ?? null;

  const source = asset?.generator_source ?? job?.generator_source ?? null;
  const statusInfo = getStatusLabel(job?.status, source);
  const isCached = asset?.cached ?? job?.cached ?? false;
  const plan = job?.plan ?? null;

  return (
    <section
      aria-label="AI Transition Inspector"
      className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm dark:border-neutral-800 dark:bg-neutral-900/70"
    >
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-200 pb-4 dark:border-neutral-800">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-200">
            <Activity className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-semibold tracking-tight text-neutral-900 dark:text-neutral-100">
              AI Transition Inspector
            </h2>
            <p className="text-xs text-neutral-500 dark:text-neutral-400">
              Musical telemetry, transition plan & honest generator source
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${statusInfo.tone}`}>
            {statusInfo.text}
          </span>
          <SourceBadge source={source} />
        </div>
      </header>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        {[
          { role: "Outgoing · Song A", track: songA },
          { role: "Incoming · Song B", track: songB },
        ].map(({ role, track }) => {
          const analysis = track?.analysis;
          return (
            <div
              key={role}
              className="rounded-xl border border-neutral-200 bg-neutral-50/70 p-3.5 dark:border-neutral-800 dark:bg-neutral-950/40"
            >
              <p className="text-[11px] font-medium uppercase tracking-wider text-neutral-400">
                {role}
              </p>
              {track ? (
                <>
                  <div className="mt-2 flex items-center gap-3">
                    {track.artwork_url ? (
                      <img
                        src={track.artwork_url}
                        alt={track.title}
                        className="h-11 w-11 rounded-lg object-cover"
                      />
                    ) : (
                      <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-neutral-200 text-neutral-500 dark:bg-neutral-800">
                        <Disc3 className="h-5 w-5" aria-hidden="true" />
                      </div>
                    )}
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-neutral-900 dark:text-neutral-100">
                        {track.title}
                      </p>
                      <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                        {track.artist}
                      </p>
                    </div>
                  </div>
                  <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                    <div>
                      <dt className="text-neutral-400">Tempo</dt>
                      <dd className="font-medium text-neutral-800 dark:text-neutral-200">
                        {formatBpm(analysis?.bpm, analysis?.bpm_confidence)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-neutral-400">Key / Scale</dt>
                      <dd className="font-medium text-neutral-800 dark:text-neutral-200">
                        {formatKeyScale(
                          analysis?.key,
                          analysis?.scale,
                          analysis?.key_confidence,
                          analysis?.availability,
                        )}
                      </dd>
                    </div>
                  </dl>
                </>
              ) : (
                <p className="mt-3 text-xs text-neutral-500 dark:text-neutral-400">
                  No track selected
                </p>
              )}
            </div>
          );
        })}
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <EnergyBars
          label="Song A Energy Profile"
          curve={songA?.analysis?.energy_profile?.curve}
          accentClass="bg-rose-500/75"
        />
        <EnergyBars
          label="Song B Energy Profile"
          curve={songB?.analysis?.energy_profile?.curve}
          accentClass="bg-sky-500/75"
        />
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-3 rounded-xl border border-neutral-200 bg-neutral-50/70 p-3.5 text-xs sm:grid-cols-4 dark:border-neutral-800 dark:bg-neutral-950/40">
        <div>
          <dt className="text-neutral-400">Direction</dt>
          <dd className="mt-0.5 font-medium capitalize text-neutral-800 dark:text-neutral-200">
            {plan ? plan.energy_direction.replace(/_/g, " ") : "Unavailable"}
          </dd>
        </div>
        <div>
          <dt className="text-neutral-400">Duration</dt>
          <dd className="mt-0.5 flex items-center gap-1 font-medium text-neutral-800 dark:text-neutral-200">
            <Volume2 className="h-3.5 w-3.5 text-neutral-400" aria-hidden="true" />
            {asset?.duration_seconds
              ? `${asset.duration_seconds.toFixed(1)}s`
              : plan?.duration_seconds
                ? `${plan.duration_seconds}s (planned)`
                : "Unavailable"}
          </dd>
        </div>
        <div>
          <dt className="text-neutral-400">Bridge Target</dt>
          <dd className="mt-0.5 font-medium text-neutral-800 dark:text-neutral-200">
            {plan
              ? `${Math.round(plan.bridge_bpm)} BPM · ${plan.bridge_key} ${plan.bridge_scale}`
              : "Unavailable"}
          </dd>
        </div>
        <div>
          <dt className="text-neutral-400">Cache Origin</dt>
          <dd className="mt-0.5 flex items-center gap-1 font-medium text-neutral-800 dark:text-neutral-200">
            <Database className="h-3.5 w-3.5 text-neutral-400" aria-hidden="true" />
            {job || asset ? (isCached ? "Loaded from cache" : "Generated live") : "Unavailable"}
          </dd>
        </div>
      </dl>

      {job?.error_message && (
        <div
          role="alert"
          className="mt-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-600 dark:text-rose-300"
        >
          {job.error_message}
        </div>
      )}
    </section>
  );
}
