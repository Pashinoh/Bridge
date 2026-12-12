import { apiFetch } from "@/api/client";
import type { GuestDemoResponse } from "@/types/contracts";

export async function fetchGuestDemo(): Promise<GuestDemoResponse> {
  return apiFetch<GuestDemoResponse>("/demo");
}

export async function seedGuestDemo(reset = false): Promise<GuestDemoResponse> {
  return apiFetch<GuestDemoResponse>(`/demo/seed?reset=${reset ? "true" : "false"}`, {
    method: "POST",
  });
}
