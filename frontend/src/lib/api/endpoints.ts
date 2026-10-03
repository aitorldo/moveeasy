import type { ApiClient } from "./client";
import type { components } from "./schema";
import type {
  HealthLive,
  HealthReady,
  PackingRequest,
  PackingResult,
  RoomAnalysis,
  RoomType,
  UserProfile,
} from "./types";

export function createEndpoints(client: Pick<ApiClient, "request">) {
  return {
    me: () => client.request<UserProfile>("/api/v1/users/me"),

    deleteAccount: (password: string) =>
      client.request<void>("/api/v1/users/me", {
        method: "DELETE",
        json: { password } satisfies components["schemas"]["DeleteAccountRequest"],
      }),

    analyzeRoom(file: File, roomType: RoomType) {
      const form = new FormData();
      form.append("file", file);
      form.append("room_type", roomType);
      return client.request<RoomAnalysis>("/api/v1/rooms/analyze", { method: "POST", form });
    },

    estimatePacking: (body: PackingRequest) =>
      client.request<PackingResult>("/api/v1/packing/estimate", { method: "POST", json: body }),

    // Solo en dev (el proxy reenvía /health/*); sin autenticación
    healthLive: () => client.request<HealthLive>("/health/live", { auth: false }),
    healthReady: () => client.request<HealthReady>("/health/ready", { auth: false }),
  };
}

export type Endpoints = ReturnType<typeof createEndpoints>;
