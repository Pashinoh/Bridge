import type {
  BridgeAsset,
  BridgeJob,
  BridgeJobStatus,
  BridgeStyle,
  EnergyDirection,
} from "@/types/contracts";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/+$/, "");

export class BridgeApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "BridgeApiError";
    this.status = status;
  }
}

export interface CreateBridgeJobPayload {
  source_track_id: string;
  target_track_id: string;
  duration_seconds?: number;
  style?: BridgeStyle;
  energy_direction?: EnergyDirection | null;
  instruments?: string[];
  force_regenerate?: boolean;
}

/** Resolve relative `/api/v1/...` asset/stream paths against `VITE_API_BASE_URL` origin when configured. */
export function resolveAssetUrl(pathOrUrl: string): string {
  if (/^https?:\/\//i.test(pathOrUrl) || pathOrUrl.startsWith("blob:") || pathOrUrl.startsWith("data:")) {
    return pathOrUrl;
  }
  if (pathOrUrl.startsWith("/api/v1") && /^https?:\/\//i.test(API_BASE_URL)) {
    const origin = new URL(API_BASE_URL).origin;
    return `${origin}${pathOrUrl}`;
  }
  if (pathOrUrl.startsWith("/")) {
    return pathOrUrl;
  }
  return `${API_BASE_URL}/${pathOrUrl}`;
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    const text = await response.text().catch(() => response.statusText);
    throw new BridgeApiError(response.status, text || `HTTP ${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function createBridgeJob(
  payload: CreateBridgeJobPayload,
  signal?: AbortSignal,
): Promise<BridgeJob> {
  return requestJson<BridgeJob>("/bridge/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function getBridgeJob(jobId: string, signal?: AbortSignal): Promise<BridgeJob> {
  return requestJson<BridgeJob>(`/bridge/jobs/${encodeURIComponent(jobId)}`, { signal });
}

export async function cancelBridgeJob(jobId: string): Promise<BridgeJob> {
  return requestJson<BridgeJob>(`/bridge/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: "POST",
  });
}

export async function syncQueueTarget(
  sourceTrackId: string,
  targetTrackId: string | null,
): Promise<void> {
  await requestJson<{ cancelled_job_ids: string[] }>("/bridge/target", {
    method: "POST",
    body: JSON.stringify({
      source_track_id: sourceTrackId,
      target_track_id: targetTrackId,
    }),
  });
}

export async function listBridgeJobs(params?: {
  source_track_id?: string;
  status?: BridgeJobStatus;
  limit?: number;
}): Promise<BridgeJob[]> {
  const search = new URLSearchParams();
  if (params?.source_track_id) search.set("source_track_id", params.source_track_id);
  if (params?.status) search.set("status", params.status);
  if (params?.limit) search.set("limit", String(params.limit));
  const qs = search.toString();
  return requestJson<BridgeJob[]>(`/bridge/jobs${qs ? `?${qs}` : ""}`);
}

export async function listBridgeAssets(limit = 50): Promise<BridgeAsset[]> {
  return requestJson<BridgeAsset[]>(`/bridge/assets?limit=${encodeURIComponent(String(limit))}`);
}

export async function deleteBridgeAsset(assetId: string): Promise<void> {
  await requestJson<void>(`/bridge/assets/${encodeURIComponent(assetId)}`, {
    method: "DELETE",
  });
}

export async function prebufferAudioBlob(
  audioUrl: string,
  signal?: AbortSignal,
): Promise<{ blobUrl: string; sizeBytes: number }> {
  const resolved = resolveAssetUrl(audioUrl);
  const response = await fetch(resolved, { signal });
  if (!response.ok) {
    throw new BridgeApiError(response.status, `Failed to pre-buffer Bridge audio (${response.status})`);
  }
  const blob = await response.blob();
  if (blob.size <= 0) {
    throw new Error("Pre-buffered Bridge audio blob is empty.");
  }
  const blobUrl = URL.createObjectURL(blob);
  return { blobUrl, sizeBytes: blob.size };
}
