import { apiFetch } from "@/api/client";
import type { AnalysisResponse, Playlist, Track } from "@/types/contracts";

export async function listTracks(params?: {
  q?: string;
  sort?: "recent" | "title" | "artist";
  favoritesOnly?: boolean;
  limit?: number;
}): Promise<Track[]> {
  const qs = new URLSearchParams();
  if (params?.q) qs.set("q", params.q);
  if (params?.sort) qs.set("sort", params.sort);
  if (params?.favoritesOnly) qs.set("favorites_only", "true");
  if (params?.limit) qs.set("limit", String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<Track[]>(`/library/tracks${suffix}`);
}

export async function uploadTrackAsset(
  file: File,
  metadata?: { title?: string; artist?: string; album?: string },
  onProgress?: (loaded: number, total: number) => void,
): Promise<Track> {
  const form = new FormData();
  form.append("file", file);
  if (metadata?.title) form.append("title", metadata.title);
  if (metadata?.artist) form.append("artist", metadata.artist);
  if (metadata?.album) form.append("album", metadata.album);

  return apiFetch<Track>("/assets/upload", {
    method: "POST",
    body: form,
    onUploadProgress: onProgress,
  });
}

export async function updateTrack(
  trackId: string,
  payload: {
    title?: string;
    artist?: string;
    album?: string;
    is_favorite?: boolean;
    mark_played?: boolean;
  },
): Promise<Track> {
  return apiFetch<Track>(`/library/tracks/${encodeURIComponent(trackId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteTrack(trackId: string): Promise<void> {
  return apiFetch<void>(`/library/tracks/${encodeURIComponent(trackId)}`, {
    method: "DELETE",
  });
}

export async function analyzeTrack(trackId: string, force = false): Promise<AnalysisResponse> {
  return apiFetch<AnalysisResponse>("/analysis", {
    method: "POST",
    body: JSON.stringify({ track_id: trackId, force }),
  });
}

export async function listPlaylists(): Promise<Playlist[]> {
  return apiFetch<Playlist[]>("/library/playlists");
}

export async function createPlaylist(payload: {
  name: string;
  description?: string;
  track_ids: string[];
}): Promise<Playlist> {
  return apiFetch<Playlist>("/library/playlists", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updatePlaylist(
  playlistId: string,
  payload: { name?: string; description?: string; track_ids?: string[] },
): Promise<Playlist> {
  return apiFetch<Playlist>(`/library/playlists/${encodeURIComponent(playlistId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deletePlaylist(playlistId: string): Promise<void> {
  return apiFetch<void>(`/library/playlists/${encodeURIComponent(playlistId)}`, {
    method: "DELETE",
  });
}
