import { apiFetch } from "@/api/client";
import type { GuestDemoResponse } from "@/types/contracts";

export async function fetchGuestDemo(): Promise<GuestDemoResponse> {
  return apiFetch<GuestDemoResponse>("/demo");
}
