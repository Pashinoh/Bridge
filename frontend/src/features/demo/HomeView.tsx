import { useQuery } from "@tanstack/react-query";
import { Disc3, Heart, ListPlus, Play, Sparkles, Waves } from "lucide-react";
import { usePlayerStore } from "@/stores/usePlayerStore";
import { formatDurationMs, playbackController } from "@/features/player";
import { usePlayerFeatureStore } from "@/stores/usePlayerFeatureStore";
import { listPlaylists, listTracks } from "@/features/library/libraryApi";
import type { Playlist, Track } from "@/types/contracts";
import { DataState } from "@/components/ui/data-state";

interface HomeViewProps {
  onStartDemo: () => void;
  isStartingDemo: boolean;
  demoBannerError?: string | null;
  onNavigateToLibrary: () => void;
  onNavigateToPlaylists: () => void;
}

/**
 * Turn the raw demo error (often a JSON body like {"detail": "..."}) into a
 * plain, actionable, human-readable message.
 */
function humanizeDemoError(message: string | null): string {
  if (!message) return "";
  try {
    const parsed = JSON.parse(message);
    const detail = parsed?.detail;
    if (typeof detail === "string" && detail.length > 0) {
      if (
        detail.includes("not been provisioned") ||
        detail.includes("not provisioned")
      ) {
        return "Guest Demo isn't provisioned on this server yet. Ask an operator to seed it.";
      }
      return detail;
    }
  } catch {
    // Not JSON; fall through to show the raw message.
  }
  return message;
}

export function HomeView({
  onStartDemo,
  isStartingDemo,
  demoBannerError,
  onNavigateToLibrary,
  onNavigateToPlaylists,
}: HomeViewProps) {
  const { currentTrack, nextTrack, setQueue } = usePlayerStore();
  const playbackHistory = usePlayerFeatureStore((s) => s.playbackHistory);

  const tracksQuery = useQuery({
    queryKey: ["library-tracks", { sort: "recent" }],
    queryFn: () => listTracks({ sort: "recent", limit: 24 }),
  });

  const playlistsQuery = useQuery({
    queryKey: ["library-playlists"],
    queryFn: listPlaylists,
  });

  const tracks = tracksQuery.data ?? [];
  const favorites = tracks.filter((t) => t.is_favorite);
  const playlists = playlistsQuery.data ?? [];

  const playSingleOrFromList = (list: Track[], index: number) => {
    setQueue(list, index);
  };

  const playPlaylist = (playlist: Playlist) => {
    if (playlist.tracks.length === 0) return;
    setQueue(playlist.tracks, 0);
  };

  return (
    <div className="mx-auto w-full max-w-6xl space-y-8 p-4 md:p-8">
      {/* Hero / One-Click Guest Demo */}
      <section className="relative overflow-hidden rounded-3xl border border-neutral-200 dark:border-neutral-800 bg-gradient-to-br from-rose-500/15 via-white to-amber-500/10 dark:from-rose-500/20 dark:via-neutral-900 dark:to-indigo-500/15 p-6 md:p-8">
        <div className="max-w-2xl space-y-4">
          <div className="inline-flex items-center gap-2 rounded-full border border-rose-500/30 bg-rose-500/10 px-3 py-1 text-xs font-semibold text-rose-600 dark:text-rose-300">
            <Waves className="h-3.5 w-3.5" />
            <span>Song A → Bridge → Song B</span>
          </div>
          <h1 className="text-3xl md:text-4xl font-bold tracking-tight">
            Two songs. One continuous musical experience.
          </h1>
          <p className="text-sm md:text-base text-neutral-600 dark:text-neutral-300 leading-relaxed">
            Bridge analyzes your outgoing and incoming tracks, plans a musical transition, and plays an original instrumental bridge automatically when Song A finishes naturally.
          </p>

          {demoBannerError && (
            <p className="text-xs font-medium text-rose-600 dark:text-rose-400">
              {humanizeDemoError(demoBannerError)}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={onStartDemo}
              disabled={isStartingDemo}
              className="inline-flex items-center gap-2 rounded-2xl bg-rose-500 px-5 py-3 text-sm font-semibold text-white shadow-md hover:bg-rose-600 active:scale-[0.99] transition-all disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
            >
              <Sparkles className="h-4 w-4" />
              <span>{isStartingDemo ? "Preparing Guest Demo..." : "Start Guest Demo"}</span>
            </button>

            <button
              type="button"
              onClick={onNavigateToLibrary}
              className="inline-flex items-center gap-2 rounded-2xl border border-neutral-300 dark:border-neutral-700 bg-white/80 dark:bg-neutral-900/80 px-4 py-3 text-sm font-semibold hover:bg-neutral-100 dark:hover:bg-neutral-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
            >
              <span>Import Local Audio</span>
            </button>
          </div>
        </div>
      </section>

      {/* Continue Listening */}
      {currentTrack && (
        <section className="rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <div className="h-12 w-12 shrink-0 overflow-hidden rounded-xl bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center">
              {currentTrack.artwork_url ? (
                <img src={currentTrack.artwork_url} alt={currentTrack.title} className="h-full w-full object-cover" />
              ) : (
                <Disc3 className="h-6 w-6 text-neutral-500" />
              )}
            </div>
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-rose-500">
                Continue Listening
              </p>
              <p className="truncate font-semibold">{currentTrack.title}</p>
              <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                {currentTrack.artist}
                {nextTrack ? `  •  Next: ${nextTrack.title}` : ""}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => usePlayerFeatureStore.getState().setFullScreenOpen(true)}
            className="rounded-xl border border-neutral-300 dark:border-neutral-700 px-3.5 py-2 text-xs font-semibold hover:bg-neutral-100 dark:hover:bg-neutral-800"
          >
            Open Now Playing
          </button>
        </section>
      )}

      {/* Playlists */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold tracking-tight">Playlists</h2>
          <button
            type="button"
            onClick={onNavigateToPlaylists}
            className="text-xs font-semibold text-rose-500 hover:underline"
          >
            Manage Playlists
          </button>
        </div>

        {playlistsQuery.isLoading ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {[0, 1].map((i) => (
              <div
                key={i}
                className="h-24 animate-pulse rounded-2xl bg-neutral-200/70 dark:bg-neutral-900"
              />
            ))}
          </div>
        ) : playlistsQuery.isError ? (
          <DataState
            kind="error"
            title="Could not load playlists."
            action={
              <button
                type="button"
                onClick={() => void playlistsQuery.refetch()}
                className="rounded-xl bg-rose-500 px-4 py-2 text-xs font-semibold text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
              >
                Retry
              </button>
            }
            label="Playlists error"
          />
        ) : playlists.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-neutral-300 dark:border-neutral-800 p-6 text-center text-xs text-neutral-500">
            No playlists yet. Click <strong>Start Guest Demo</strong> above or save a queue in Playlists.
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {playlists.map((pl) => (
              <article
                key={pl.id}
                className="flex flex-col justify-between gap-3 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-4"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="truncate font-semibold">{pl.name}</h3>
                    {pl.is_demo && (
                      <span className="rounded-full bg-rose-500/15 px-2 py-0.5 text-[10px] font-semibold text-rose-600 dark:text-rose-300">
                        Demo
                      </span>
                    )}
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-neutral-500 dark:text-neutral-400">
                    {pl.description || `${pl.tracks.length} tracks`}
                  </p>
                </div>

                <div className="flex items-center justify-between pt-1">
                  <span className="text-xs text-neutral-400">{pl.tracks.length} tracks</span>
                  <button
                    type="button"
                    disabled={pl.tracks.length === 0}
                    onClick={() => playPlaylist(pl)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-neutral-900 text-white dark:bg-white dark:text-neutral-950 px-3 py-1.5 text-xs font-semibold hover:opacity-90 disabled:opacity-40"
                  >
                    <Play className="h-3.5 w-3.5 fill-current" />
                    <span>Play</span>
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* Recently Played */}
      {playbackHistory.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold tracking-tight">Recently Played</h2>
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {playbackHistory.slice(0, 4).map((track) => (
              <button
                key={track.id}
                type="button"
                onClick={() => playbackController.activateTrackImmediately(track)}
                className="flex items-center gap-3 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-3 text-left hover:border-rose-500/40 transition-colors"
              >
                <div className="h-11 w-11 shrink-0 overflow-hidden rounded-xl bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center">
                  {track.artwork_url ? (
                    <img src={track.artwork_url} alt={track.title} className="h-full w-full object-cover" />
                  ) : (
                    <Disc3 className="h-5 w-5 text-neutral-500" />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold">{track.title}</p>
                  <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">{track.artist}</p>
                </div>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Recently Added & Favorites */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3">
          <h2 className="text-lg font-bold tracking-tight">Recently Added</h2>
          {tracksQuery.isLoading ? (
            <div className="space-y-2.5">
              {[0, 1, 2].map((i) => (
                <div key={i} className="h-16 animate-pulse rounded-2xl bg-neutral-200/70 dark:bg-neutral-900" />
              ))}
            </div>
          ) : tracksQuery.isError ? (
            <DataState
              kind="error"
              title="Could not load recently added tracks."
              action={
                <button
                  type="button"
                  onClick={() => void tracksQuery.refetch()}
                  className="rounded-xl bg-rose-500 px-4 py-2 text-xs font-semibold text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                >
                  Retry
                </button>
              }
              label="Recently added tracks error"
            />
          ) : tracks.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 dark:border-neutral-800 p-6 text-center text-xs text-neutral-500">
              No tracks imported yet.
            </div>
          ) : (
            <div className="space-y-2">
              {tracks.slice(0, 5).map((track, idx) => (
                <div
                  key={track.id}
                  className="flex items-center justify-between gap-3 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 px-3 py-2.5"
                >
                  <button
                    type="button"
                    onClick={() => playSingleOrFromList(tracks, idx)}
                    className="flex min-w-0 flex-1 items-center gap-3 text-left"
                  >
                    <div className="h-10 w-10 shrink-0 overflow-hidden rounded-lg bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center">
                      {track.artwork_url ? (
                        <img src={track.artwork_url} alt={track.title} className="h-full w-full object-cover" />
                      ) : (
                        <Disc3 className="h-5 w-5 text-neutral-500" />
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{track.title}</p>
                      <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                        {track.artist} • {formatDurationMs(track.duration_ms)}
                      </p>
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => playbackController.addToQueue(track)}
                    aria-label={`Add ${track.title} to queue`}
                    className="h-8 w-8 inline-flex items-center justify-center rounded-lg text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                  >
                    <ListPlus className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-bold tracking-tight flex items-center gap-2">
            <Heart className="h-4 w-4 text-rose-500 fill-current" />
            <span>Favorites</span>
          </h2>
          {favorites.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 dark:border-neutral-800 p-6 text-center text-xs text-neutral-500">
              Star tracks in Library to see your favorites here.
            </div>
          ) : (
            <div className="space-y-2">
              {favorites.slice(0, 5).map((track, idx) => (
                <div
                  key={track.id}
                  className="flex items-center justify-between gap-3 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 px-3 py-2.5"
                >
                  <button
                    type="button"
                    onClick={() => playSingleOrFromList(favorites, idx)}
                    className="flex min-w-0 flex-1 items-center gap-3 text-left"
                  >
                    <div className="h-10 w-10 shrink-0 overflow-hidden rounded-lg bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center">
                      {track.artwork_url ? (
                        <img src={track.artwork_url} alt={track.title} className="h-full w-full object-cover" />
                      ) : (
                        <Disc3 className="h-5 w-5 text-neutral-500" />
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{track.title}</p>
                      <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                        {track.artist}
                      </p>
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => playbackController.addToQueue(track)}
                    aria-label={`Add ${track.title} to queue`}
                    className="h-8 w-8 inline-flex items-center justify-center rounded-lg text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                  >
                    <ListPlus className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
