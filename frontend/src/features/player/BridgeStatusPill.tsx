import { Cpu, Loader2, Sparkles, Waves } from "lucide-react";
import type { BridgeStatusLabel } from "./playbackRules";

interface BridgeStatusPillProps {
  label: BridgeStatusLabel;
  sourceBadge: "Hosted AI" | "MIDI fallback" | null;
  isReady: boolean;
  cached?: boolean;
  compact?: boolean;
}

export function BridgeStatusPill({
  label,
  sourceBadge,
  isReady,
  cached = false,
  compact = false,
}: BridgeStatusPillProps) {
  if (label === "Idle") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-neutral-300 dark:border-neutral-700 bg-neutral-100/80 dark:bg-neutral-800/70 px-2.5 py-0.5 text-[11px] font-medium text-neutral-600 dark:text-neutral-300">
        <Waves className="h-3 w-3 opacity-70" />
        <span>Idle</span>
      </span>
    );
  }

  const isGenerating =
    label === "Analyzing tracks" ||
    label === "Preparing transition" ||
    label === "Generating Bridge" ||
    label === "Preparing next track";
  const isPlayingBridge = label === "Playing Bridge";
  const isFallback = sourceBadge === "MIDI fallback" || label === "Using MIDI fallback";
  const isUnavailable = label === "Transition unavailable";

  const toneClasses = isPlayingBridge
    ? "border-rose-500/40 bg-rose-500/15 text-rose-700 dark:text-rose-300"
    : isUnavailable
      ? "border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300"
      : isFallback
        ? "border-sky-500/40 bg-sky-500/10 text-sky-700 dark:text-sky-300"
        : isReady
          ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
          : "border-neutral-300 dark:border-neutral-700 bg-neutral-100 dark:bg-neutral-800 text-neutral-700 dark:text-neutral-200";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors ${toneClasses}`}
    >
      {isGenerating ? (
        <Loader2 className="h-3 w-3 animate-spin motion-reduce:animate-none" />
      ) : isFallback ? (
        <Cpu className="h-3 w-3" />
      ) : (
        <Sparkles className="h-3 w-3" />
      )}
      <span>{label}</span>
      {!compact && sourceBadge && (
        <span className="rounded bg-black/10 dark:bg-white/10 px-1.5 py-px text-[10px] font-semibold">
          {sourceBadge}
          {cached ? " • Cached" : ""}
        </span>
      )}
    </span>
  );
}
