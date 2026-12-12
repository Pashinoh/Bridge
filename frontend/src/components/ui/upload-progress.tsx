import { AlertCircle, CheckCircle, RotateCw } from "lucide-react";

/**
 * Upload progress indicator with accessible progressbar semantics.
 *
 * States:
 * - active: animating bar + percentage text, aria-valuenow reflects loaded/total
 * - complete: full bar, 100%, check icon
 * - failed: rose-tinted bar, exclamation icon, error message
 */
export interface UploadProgressProps {
  /** Current file name (shown alongside progress) */
  fileName?: string;
  /** Bytes loaded so far */
  loaded?: number;
  /** Total bytes */
  total?: number;
  /** Overall progress 0-100 when multiple files are queued */
  overall?: number;
  /** Current file index (1-based) in a multi-file sequence */
  currentIndex?: number;
  /** Total number of files in the sequence */
  totalFiles?: number;
  /** State: "active" | "complete" | "failed" */
  state?: "active" | "complete" | "failed";
  /** Error message shown when state === "failed" */
  errorMessage?: string;
}

export function UploadProgress({
  fileName,
  loaded,
  total,
  overall,
  currentIndex,
  totalFiles,
  state = "active",
  errorMessage,
}: UploadProgressProps) {
  const percent = total && loaded != null ? Math.round((loaded / total) * 100) : 0;
  const isComplete = state === "complete";
  const isFailed = state === "failed";
  const value = isComplete ? 100 : isFailed ? 0 : percent;

  const counter =
    currentIndex && totalFiles ? `${currentIndex} of ${totalFiles}` : undefined;

  return (
    <div className="flex items-start gap-3 rounded-xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-3.5">
      <div className="shrink-0 flex h-8 w-8 items-center justify-center rounded-lg bg-neutral-100 dark:bg-neutral-800 text-xs">
        {isComplete ? (
          <CheckCircle className="h-4 w-4 text-neutral-500" />
        ) : isFailed ? (
          <AlertCircle className="h-4 w-4 text-rose-500" />
        ) : (
          <RotateCw className="h-4 w-4 text-neutral-400 animate-spin" />
        )}
      </div>
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex items-center justify-between gap-2">
          {fileName && (
            <span className="truncate text-xs font-semibold text-neutral-900 dark:text-neutral-100">
              {fileName}
            </span>
          )}
          {counter && (
            <span className="text-[10px] text-neutral-500 dark:text-neutral-400 tabular-nums">
              {counter}
            </span>
          )}
        </div>
        <div
          role="progressbar"
          aria-valuenow={value}
          aria-valuemin={0}
          aria-valuemax={100}
          className="flex h-2 w-full overflow-hidden rounded-full bg-neutral-200 dark:bg-neutral-800"
        >
          <div
            className={`h-full transition-all duration-300 ${
              isFailed
                ? "bg-rose-500"
                : "bg-rose-500 animate-pulse"
            }`}
            style={{ width: `${Math.min(Math.max(value, 0), 100)}%` }}
          />
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-[10px] text-neutral-500 dark:text-neutral-400 tabular-nums">
            {value}%
          </span>
          {isFailed && errorMessage && (
            <span className="text-[10px] text-rose-500">{errorMessage}</span>
          )}
        </div>
      </div>
      {overall != null && overall < 100 && (
        <span className="shrink-0 text-[10px] text-neutral-500 dark:text-neutral-400 tabular-nums">
          {overall}%
        </span>
      )}
    </div>
  );
}
