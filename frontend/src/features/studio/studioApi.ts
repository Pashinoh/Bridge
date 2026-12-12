import { apiFetch } from "@/api/client";
import type {
  BridgeJob,
  BridgeStyle,
  EnergyDirection,
} from "@/types/contracts";

export interface CreateBridgeJobPayload {
  source_track_id: string;
  target_track_id: string;
  duration_seconds: number;
  style: BridgeStyle;
  energy_direction?: EnergyDirection | null;
  instruments: string[];
  force_regenerate?: boolean;
}

export async function createBridgeJob(
  payload: CreateBridgeJobPayload,
): Promise<BridgeJob> {
  return apiFetch<BridgeJob>("/bridge/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getBridgeJob(jobId: string): Promise<BridgeJob> {
  return apiFetch<BridgeJob>(`/bridge/jobs/${encodeURIComponent(jobId)}`);
}

export async function cancelBridgeJob(jobId: string): Promise<BridgeJob> {
  return apiFetch<BridgeJob>(
    `/bridge/jobs/${encodeURIComponent(jobId)}/cancel`,
    { method: "POST" },
  );
}
