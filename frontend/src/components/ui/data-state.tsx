import { useId, type ReactNode } from "react";

/**
 * Shared data-state primitive: loading / empty / error markup used by the
 * Library, Playlists, and Home views so no view reinvents these states.
 *
 * - loading: animated skeleton placeholders (count = number of skeleton rows)
 * - empty: icon + headline + helper text + optional primary action
 * - error: headline + message + Retry button
 */
export interface DataStateProps {
  kind: "loading" | "empty" | "error";
  /** Number of skeleton rows to render when kind === "loading" */
  rows?: number;
  /** Icon element (lucide) to render for empty/error */
  icon?: ReactNode;
  /** Headline text */
  title?: string;
  /** Helper/body text */
  description?: string;
  /** Primary action button (error: Retry; empty: import/create, etc.) */
  action?: ReactNode;
  /** aria-label for the whole region */
  label?: string;
}

export function DataState({ kind, rows = 3, icon, title, description, action, label }: DataStateProps) {
  const headingId = useId();
  const regionLabel = label ?? (kind === "error" ? "Error state" : kind === "loading" ? "Loading" : "Empty state");

  if (kind === "loading") {
    return (
      <div className="space-y-2.5" aria-label={regionLabel} role="region">
        {[...Array(rows)].map((_, i) => (
          <div key={i} className="h-16 animate-pulse rounded-2xl bg-neutral-200/70 dark:bg-neutral-900" />
        ))}
      </div>
    );
  }

  return (
    <div
      className="rounded-2xl border p-6 text-center space-y-2"
      role="region"
      aria-label={title ? undefined : regionLabel}
      aria-labelledby={title ? headingId : undefined}
    >
      {icon && <div className="mx-auto h-8 w-8 text-neutral-400">{icon}</div>}
      {title && (
        <h3 id={headingId} className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
          {title}
        </h3>
      )}
      {description && (
        <p className="text-xs text-neutral-500 dark:text-neutral-400">{description}</p>
      )}
      {action && <div className="justify-center">{action}</div>}
    </div>
  );
}
