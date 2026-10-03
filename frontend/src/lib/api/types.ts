import type { components } from "./schema";

type S = components["schemas"];
export type RoomType = S["RoomType"];
export type ContentLevel = S["ContentLevel"];
export type UserProfile = S["UserResponse"];
export type RoomAnalysis = S["RoomAnalysisResponse"];
export type DetectedItem = S["DetectedItemResponse"];
export type PackingRequest = S["EstimatePackingRequest"];
export type PackingResult = S["EstimatePackingResponse"];
export type RoomRequest = S["RoomRequest"];
export type HealthLive = S["HealthResponse"];
export type HealthReady = S["ReadyResponse"];

export const ROOM_TYPES: readonly RoomType[] = [
  "salon",
  "dormitorio",
  "cocina",
  "bano",
  "comedor",
  "despacho",
  "infantil",
  "trastero",
  "terraza",
  "otro",
];
export const CONTENT_LEVELS: readonly ContentLevel[] = ["minimalista", "normal", "abundante"];
