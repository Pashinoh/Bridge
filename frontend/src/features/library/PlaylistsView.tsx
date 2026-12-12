import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListPlus, ListVideo, Pencil, Play, Plus, Save, Trash2 } from "lucide-react";
import { usePlayerStore } from "@/stores/usePlayerStore";
import { playbackController } from "@/features/player";
import type { Playlist } from "@/types/contracts";
import { createPlaylist, deletePlaylist, listPlaylists, updatePlaylist } from "./libraryApi";

export function PlaylistsView() {
  const queryClient = useQueryClient();
  const { queue, setQueue } = usePlayerStore();
  const [newName, setNewName] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");

  const playlistsQuery = useQuery({
    queryKey: ["library-playlists"],
    queryFn: listPlaylists,
  });

  const createMutation = useMutation({
    mutationFn: ({ name, fromQueue }: { name: string; fromQueue: boolean }) =>
      createPlaylist({
        name,
        description: fromQueue ? "Saved from active playback queue" : "",
        track_ids: fromQueue ? queue.map((t) => t.id) : [],
      }),
    onSuccess: () => {
      setNewName("");
      void queryClient.invalidateQueries({ queryKey: ["library-playlists"] });
    },
  });

  const renameMutation = useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) => updatePlaylist(id, { name }),
    onSuccess: () => {
      setEditingId(null);
      void queryClient.invalidateQueries({ queryKey: ["library-playlists"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deletePlaylist(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["library-playlists"] });
    },
  });

  const addPlaylistToQueue = (playlist: Playlist) => {
    for (const track of playlist.tracks) {
      playbackController.addToQueue(track);
    }
  };

  const playlists = playlistsQuery.data ?? [];

  return (
    <section className="mx-auto w-full max-w-5xl space-y-6 p-4 md:p-8">
      <header className="space-y-1">
        <div className="flex items-center gap-2">
          <ListVideo className="h-5 w-5 text-rose-500" />
          <h1 className="text-2xl font-bold tracking-tight">Playlists</h1>
        </div>
        <p className="text-sm text-neutral-500 dark:text-neutral-400">
          Create playlists, save your current queue, or launch a playlist straight into the dual-deck player.
        </p>
      </header>

      {/* Create / Save Queue Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!newName.trim()) return;
          createMutation.mutate({ name: newName.trim(), fromQueue: queue.length > 0 });
        }}
        className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-4"
      >
        <input
          type="text"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          placeholder="New playlist name..."
          aria-label="New playlist name"
          className="flex-1 min-w-[200px] rounded-xl border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-rose-500"
        />

        {queue.length > 0 && (
          <button
            type="button"
            disabled={!newName.trim() || createMutation.isPending}
            onClick={() =>
              newName.trim() && createMutation.mutate({ name: newName.trim(), fromQueue: true })
            }
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-600 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            <span>Save Queue ({queue.length})</span>
          </button>
        )}

        <button
          type="submit"
          disabled={!newName.trim() || createMutation.isPending}
          className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-300 dark:border-neutral-700 px-3.5 py-2 text-xs font-semibold hover:bg-neutral-100 dark:hover:bg-neutral-800 disabled:opacity-50"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>Create Empty</span>
        </button>
      </form>

      {/* Playlist Cards */}
      {playlistsQuery.isLoading ? (
        <div className="space-y-3">
          {[0, 1].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-2xl bg-neutral-200/70 dark:bg-neutral-900" />
          ))}
        </div>
      ) : playlists.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-neutral-300 dark:border-neutral-800 p-8 text-center text-xs text-neutral-500">
          No playlists yet.
        </div>
      ) : (
        <div className="space-y-3">
          {playlists.map((pl) => (
            <article
              key={pl.id}
              className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-4"
            >
              <div className="min-w-0 flex-1 space-y-1">
                {editingId === pl.id ? (
                  <div className="flex items-center gap-2">
                    <input
                      type="text"
                      value={editingName}
                      onChange={(e) => setEditingName(e.target.value)}
                      className="rounded-lg border border-neutral-300 dark:border-neutral-700 bg-transparent px-2.5 py-1 text-sm"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        editingName.trim() && renameMutation.mutate({ id: pl.id, name: editingName.trim() })
                      }
                      className="rounded-lg bg-rose-500 px-2.5 py-1 text-xs font-semibold text-white"
                    >
                      Save
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center gap-2">
                    <h2 className="truncate text-base font-semibold">{pl.name}</h2>
                    {pl.is_demo && (
                      <span className="rounded-full bg-rose-500/15 px-2 py-0.5 text-[10px] font-semibold text-rose-600 dark:text-rose-300">
                        Guest Demo
                      </span>
                    )}
                  </div>
                )}
                <p className="text-xs text-neutral-500 dark:text-neutral-400">
                  {pl.tracks.length} {pl.tracks.length === 1 ? "track" : "tracks"}
                  {pl.description ? `  •  ${pl.description}` : ""}
                </p>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  disabled={pl.tracks.length === 0}
                  onClick={() => setQueue(pl.tracks, 0)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-neutral-900 text-white dark:bg-white dark:text-neutral-950 px-3 py-2 text-xs font-semibold hover:opacity-90 disabled:opacity-40"
                >
                  <Play className="h-3.5 w-3.5 fill-current" />
                  <span>Play</span>
                </button>

                <button
                  type="button"
                  disabled={pl.tracks.length === 0}
                  onClick={() => addPlaylistToQueue(pl)}
                  aria-label={`Add ${pl.name} to queue`}
                  className="inline-flex items-center gap-1 rounded-xl border border-neutral-300 dark:border-neutral-700 px-3 py-2 text-xs font-medium hover:bg-neutral-100 dark:hover:bg-neutral-800 disabled:opacity-40"
                >
                  <ListPlus className="h-3.5 w-3.5" />
                  <span>Queue</span>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setEditingId(pl.id);
                    setEditingName(pl.name);
                  }}
                  aria-label={`Rename ${pl.name}`}
                  className="h-9 w-9 inline-flex items-center justify-center rounded-xl border border-neutral-300 dark:border-neutral-700 text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                >
                  <Pencil className="h-3.5 w-3.5" />
                </button>

                <button
                  type="button"
                  onClick={() => deleteMutation.mutate(pl.id)}
                  aria-label={`Delete ${pl.name}`}
                  className="h-9 w-9 inline-flex items-center justify-center rounded-xl border border-neutral-300 dark:border-neutral-700 text-neutral-500 hover:bg-rose-500/10 hover:text-rose-500"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
