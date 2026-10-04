import type { ApiClient } from "./client";
import type { components } from "./schema";
import type {
  CreateMoveBody,
  CreateRoomBody,
  HealthLive,
  Move,
  MoveDetail,
  Room,
  UpdateMoveBody,
  HealthReady,
  PackingRequest,
  PackingResult,
  RoomAnalysis,
  RoomType,
  UserProfile,
} from "./types";

/** Los ids vienen de la URL (la escribe el usuario): se codifican antes de entrar en la ruta. */
const id = (value: string) => encodeURIComponent(value);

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

    // --- Inventario (spec 06) ---
    listMoves: (signal?: AbortSignal) => client.request<Move[]>("/api/v1/moves", { signal }),
    createMove: (body: CreateMoveBody) => client.request<Move>("/api/v1/moves", { method: "POST", json: body }),
    getMove: (moveId: string, signal?: AbortSignal) =>
      client.request<MoveDetail>(`/api/v1/moves/${id(moveId)}`, { signal }),
    updateMove: (moveId: string, body: UpdateMoveBody) =>
      client.request<Move>(`/api/v1/moves/${id(moveId)}`, { method: "PATCH", json: body }),
    deleteMove: (moveId: string) => client.request<void>(`/api/v1/moves/${id(moveId)}`, { method: "DELETE" }),
    createRoom: (moveId: string, body: CreateRoomBody) =>
      client.request<Room>(`/api/v1/moves/${id(moveId)}/rooms`, { method: "POST", json: body }),

    // Solo en dev (el proxy reenvía /health/*); sin autenticación
    healthLive: () => client.request<HealthLive>("/health/live", { auth: false }),
    healthReady: () => client.request<HealthReady>("/health/ready", { auth: false }),
  };
}

export type Endpoints = ReturnType<typeof createEndpoints>;
