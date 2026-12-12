import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Disc3,
  Heart,
  Library as LibraryIcon,
  ListPlus,
  Loader2,
  Play,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { usePlayerStore } from "@/stores/usePlayerStore";
import { formatDurationMs, playbackController } from "@/features/player";
import type { Track } from "@/types/contracts";
import {
  analyzeTrack,
  deleteTrack,
  listTracks,
  updateTrack,
  uploadTrackAsset,
} from "./libraryApi";

export function LibraryView() {
  const queryClient = useQueryClient();
  const { currentTrack, setQueue } = usePlayerStore();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState<"recent" | "title" | "artist">("recent");
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const tracksQuery = useQuery({
    queryKey: ["library-tracks", { q: searchQuery, sort: sortBy, favoritesOnly }],
    queryFn: () =>
      listTracks({
        q: searchQuery || undefined,
        sort: sortBy,
        favoritesOnly,
      }),
  });

  const uploadMutation = useMutation({
    mutationFn: async (files: FileList) => {
      const results: Track[] = [];
      for (const file of Array.from(files)) {
        results.push(await uploadTrackAsset(file));
      }
      return results;
    },
    onSuccess: () => {
      setUploadError(null);
      void queryClient.invalidateQueries({ queryKey: ["library-tracks"] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Failed to import audio file.");
    },
  });

  const favoriteMutation = useMutation({
    mutationFn: (track: Track) => updateTrack(track.id, { is_favorite: !track.is_favorite }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["library-tracks"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (trackId: string) => deleteTrack(trackId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["library-tracks"] });
    },
  });

  const analyzeMutation = useMutation({
    mutationFn: (trackId: string) => analyzeTrack(trackId, true),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["library-tracks"] });
    },
  });

  const tracks = tracksQuery.data ?? [];

  return (
    <section className="mx-auto w-full max-w-6xl space-y-6 p-4 md:p-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <LibraryIcon className="h-5 w-5 text-rose-500" />
            <h1 className="text-2xl font-bold tracking-tight">Music Library</h1>
          </div>
          <p className="text-sm text-neutral-500 dark:text-neutral-400">
            Import local audio files (MP3, WAV, FLAC, OGG, M4A), inspect analysis, and queue tracks.
          </p>
        </div>

        <div>
          <input
            ref={fileInputRef}
            type="file"
            accept="audio/*"
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files && e.target.files.length > 0) {
                uploadMutation.mutate(e.target.files);
                e.target.value = "";
              }
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploadMutation.isPending}
            className="inline-flex items-center gap-2 rounded-2xl bg-neutral-900 text-white dark:bg-white dark:text-neutral-950 px-4 py-2.5 text-xs font-semibold shadow-sm hover:opacity-90 disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          >
            {uploadMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Upload className="h-4 w-4" />
            )}
            <span>{uploadMutation.isPending ? "Importing..." : "Import Local Audio"}</span>
          </button>
        </div>
      </header>

      {uploadError && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-700 dark:text-rose-300">
          {uploadError}
        </div>
      )}

      {/* Search & Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-neutral-400" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search title, artist, or album..."
            aria-label="Search library"
            className="w-full rounded-xl border border-neutral-300 dark:border-neutral-800 bg-white dark:bg-neutral-900 pl-9 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-rose-500"
          />
        </div>

        <select
          aria-label="Sort library tracks"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as "recent" | "title" | "artist")}
          className="rounded-xl border border-neutral-300 dark:border-neutral-800 bg-white dark:bg-neutral-900 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-rose-500"
        >
          <option value="recent">Recently Added</option>
          <option value="title">Title (A–Z)</option>
          <option value="artist">Artist (A–Z)</option>
        </select>

        <button
          type="button"
          onClick={() => setFavoritesOnly((prev) => !prev)}
          aria-pressed={favoritesOnly}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-sm font-medium transition-colors ${
            favoritesOnly
              ? "border-rose-500/40 bg-rose-500/10 text-rose-600 dark:text-rose-300"
              : "border-neutral-300 dark:border-neutral-800 bg-white dark:bg-neutral-900 text-neutral-600 dark:text-neutral-300"
          }`}
        >
          <Heart className={`h-4 w-4 ${favoritesOnly ? "fill-current" : ""}`} />
          <span>Favorites</span>
        </button>
      </div>

      {/* Track List */}
      {tracksQuery.isLoading ? (
        <div className="space-y-2.5">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-16 animate-pulse rounded-2xl bg-neutral-200/70 dark:bg-neutral-900" />
          ))}
        </div>
      ) : tracksQuery.isError ? (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/5 p-6 text-center space-y-2">
          <p className="text-sm text-rose-600 dark:text-rose-400">Could not load library tracks.</p>
          <button
            type="button"
            onClick={() => void tracksQuery.refetch()}
            className="rounded-xl bg-rose-500 px-4 py-2 text-xs font-semibold text-white"
          >
            Retry
          </button>
        </div>
      ) : tracks.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-neutral-300 dark:border-neutral-800 p-10 text-center space-y-2">
          <Disc3 className="mx-auto h-8 w-8 text-neutral-400" />
          <p className="text-sm font-semibold">No tracks found</p>
          <p className="text-xs text-neutral-500 dark:text-neutral-400">
            Import local audio files above or launch the One-Click Guest Demo from the sidebar.
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          {tracks.map((track, idx) => {
            const isPlayingThis = currentTrack?.id === track.id;
            const analysis = track.analysis;
            return (
              <article
                key={track.id}
                className={`flex flex-wrap sm:flex-nowrap items-center justify-between gap-3 rounded-2xl border px-3.5 py-3 transition-colors ${
                  isPlayingThis
                    ? "border-rose-500/40 bg-rose-500/5"
                    : "border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60"
                }`}
              >
                <button
                  type="button"
                  onClick={() => setQueue(tracks, idx)}
                  className="flex min-w-0 flex-1 items-center gap-3 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 rounded-lg"
                >
                  <div className="group relative h-11 w-11 shrink-0 overflow-hidden rounded-xl bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center">
                    {track.artwork_url ? (
                      <img src={track.artwork_url} alt={track.title} className="h-full w-full object-cover" />
                    ) : (
                      <Disc3 className="h-5 w-5 text-neutral-500" />
                    )}
                    <span className="absolute inset-0 flex items-center justify-center bg-black/45 opacity-0 group-hover:opacity-100 transition-opacity">
                      <Play className="h-4 w-4 text-white fill-current" />
                    </span>
                  </div>

                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold">
                      {track.title}
                      {isPlayingThis && (
                        <span className="ml-2 text-[10px] font-bold uppercase text-rose-500">
                          Playing
                        </span>
                      )}
                    </p>
                    <p className="truncate text-xs text-neutral-500 dark:text-neutral-400">
                      {track.artist} — {track.album}
                    </p>
                  </div>
                </button>

                {/* Honest Analysis Badges */}
                <div className="hidden md:flex items-center gap-1.5 text-[11px] text-neutral-500 dark:text-neutral-400">
                  {analysis?.availability === "available" && analysis.bpm ? (
                    <span className="rounded-lg bg-neutral-100 dark:bg-neutral-800 px-2 py-0.5 tabular-nums">
                      {Math.round(analysis.bpm)} BPM
                    </span>
                  ) : (
                    <span className="rounded-lg bg-neutral-100 dark:bg-neutral-800 px-2 py-0.5">
                      BPM unverified
                    </span>
                  )}
                  {analysis?.key && (
                    <span className="rounded-lg bg-neutral-100 dark:bg-neutral-800 px-2 py-0.5">
                      {analysis.key} {analysis.scale ?? ""}
                    </span>
                  )}
                  <span className="w-12 text-right tabular-nums">{formatDurationMs(track.duration_ms)}</span>
                </div>

                {/* Row Actions */}
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    onClick={() => favoriteMutation.mutate(track)}
                    aria-label={track.is_favorite ? `Unfavorite ${track.title}` : `Favorite ${track.title}`}
                    className={`h-8 w-8 inline-flex items-center justify-center rounded-lg ${
                      track.is_favorite
                        ? "text-rose-500"
                        : "text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-200"
                    }`}
                  >
                    <Heart className={`h-4 w-4 ${track.is_favorite ? "fill-current" : ""}`} />
                  </button>

                  <button
                    type="button"
                    onClick={() => playbackController.addToQueue(track)}
                    aria-label={`Queue ${track.title}`}
                    title="Add to Queue"
                    className="h-8 w-8 inline-flex items-center justify-center rounded-lg text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                  >
                    <ListPlus className="h-4 w-4" />
                  </button>

                  <button
                    type="button"
                    onClick={() => analyzeMutation.mutate(track.id)}
                    disabled={analyzeMutation.isPending}
                    aria-label={`Analyze ${track.title}`}
                    title="Run / Refresh Analysis"
                    className="h-8 w-8 inline-flex items-center justify-center rounded-lg text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                  >
                    <Activity className="h-4 w-4" />
                  </button>

                  <button
                    type="button"
                    onClick={() => deleteMutation.mutate(track.id)}
                    aria-label={`Delete ${track.title}`}
                    title="Delete track"
                    className="h-8 w-8 inline-flex items-center justify-center rounded-lg text-neutral-400 hover:bg-rose-500/10 hover:text-rose-500"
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
