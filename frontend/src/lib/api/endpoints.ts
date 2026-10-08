import type { ApiClient } from "./client";
import type { components } from "./schema";
import type {
  AddItemBody,
  BoxLabelsOptions,
  Catalog,
  CreateMoveBody,
  ImportBody,
  ImportResult,
  Item,
  PackingPlan,
  RoomDetail,
  UpdateItemBody,
  UpdateRoomBody,
  ContentLevel,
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

export function createEndpoints(client: Pick<ApiClient, "request" | "stream" | "download">) {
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

    getRoom: (roomId: string, signal?: AbortSignal) =>
      client.request<RoomDetail>(`/api/v1/rooms/${id(roomId)}`, { signal }),
    updateRoom: (roomId: string, body: UpdateRoomBody) =>
      client.request<Room>(`/api/v1/rooms/${id(roomId)}`, { method: "PATCH", json: body }),
    deleteRoom: (roomId: string) => client.request<void>(`/api/v1/rooms/${id(roomId)}`, { method: "DELETE" }),
    addItem: (roomId: string, body: AddItemBody) =>
      client.request<Item>(`/api/v1/rooms/${id(roomId)}/items`, { method: "POST", json: body }),
    /** Guarda una propuesta de análisis en la habitación (atómico en el servidor). */
    importItems: (roomId: string, body: ImportBody) =>
      client.request<ImportResult>(`/api/v1/rooms/${id(roomId)}/items/import`, { method: "POST", json: body }),
    updateItem: (itemId: string, body: UpdateItemBody) =>
      client.request<Item>(`/api/v1/items/${id(itemId)}`, { method: "PATCH", json: body }),
    deleteItem: (itemId: string) => client.request<void>(`/api/v1/items/${id(itemId)}`, { method: "DELETE" }),
    /** Catálogo (con búsqueda). El navegador revalida con ETag/If-None-Match por su cuenta. */
    catalog: (q?: string, signal?: AbortSignal) =>
      client.request<Catalog>(`/api/v1/catalog${q ? `?q=${encodeURIComponent(q)}` : ""}`, { signal }),

    /** Plan de cajas con detalle: se calcula bajo demanda y no se guarda. */
    packingPlan: (moveId: string, contentLevel: ContentLevel, signal?: AbortSignal) =>
      client.request<PackingPlan>(
        `/api/v1/moves/${id(moveId)}/packing-plan?content_level=${encodeURIComponent(contentLevel)}`,
        { signal },
      ),

    /**
     * PDF de etiquetas de cajas (spec 08). Se genera en el servidor, en memoria y sin guardarlo; el
     * token va en la cabecera. Los parámetros se codifican (`URLSearchParams`), nunca se concatenan.
     */
    boxLabelsPdf: (moveId: string, opts: BoxLabelsOptions, signal?: AbortSignal) => {
      const query = new URLSearchParams({ layout: opts.layout, content_level: opts.contentLevel });
      if (opts.roomId) query.set("room_id", opts.roomId);
      return client.download(`/api/v1/moves/${id(moveId)}/box-labels.pdf?${query.toString()}`, "application/pdf", { signal });
    },

    /** Chat del asistente (SSE): devuelve la respuesta para leer el *stream* con `readAssistantEvents`. */
    assistantChat: (body: components["schemas"]["ChatRequest"], signal?: AbortSignal) =>
      client.stream("/api/v1/assistant/chat", { method: "POST", json: body, signal }),
    assistantFeedback: (body: components["schemas"]["FeedbackRequest"]) =>
      client.request<void>("/api/v1/assistant/feedback", { method: "POST", json: body }),

    // Solo en dev (el proxy reenvía /health/*); sin autenticación
    healthLive: () => client.request<HealthLive>("/health/live", { auth: false }),
    healthReady: () => client.request<HealthReady>("/health/ready", { auth: false }),
  };
}

export type Endpoints = ReturnType<typeof createEndpoints>;
