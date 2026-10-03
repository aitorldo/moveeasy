/** Habitaciones de la mudanza en memoria (spec 04 §15.3). Sin React ni almacenamiento. */

import type { ContentLevel, PackingRequest, RoomAnalysis, RoomRequest, RoomType } from "./api/types";

export const MAX_ROOMS = 30; // spec 02
export const MAX_LABEL = 60;

export interface PlanRoom {
  label: string;
  roomType: RoomType;
  items: RoomRequest["items"];
}

export type LabelProblem = "EMPTY" | "TOO_LONG" | "DUPLICATE";
export const LABEL_MESSAGES: Record<LabelProblem, string> = {
  EMPTY: "Escribe un nombre para la habitación.",
  TOO_LONG: `El nombre no puede superar los ${MAX_LABEL} caracteres.`,
  DUPLICATE: "Ya hay una habitación con ese nombre. Elige otro.",
};

const norm = (label: string) => label.trim().toLowerCase();

export function validateLabel(label: string, existing: readonly string[]): LabelProblem | null {
  const trimmed = label.trim();
  if (trimmed === "") return "EMPTY";
  if ([...trimmed].length > MAX_LABEL) return "TOO_LONG";
  if (existing.some((e) => norm(e) === norm(trimmed))) return "DUPLICATE";
  return null;
}

export const ROOM_LABELS: Record<RoomType, string> = {
  salon: "Salón",
  dormitorio: "Dormitorio",
  cocina: "Cocina",
  bano: "Baño",
  comedor: "Comedor",
  despacho: "Despacho",
  infantil: "Habitación infantil",
  trastero: "Trastero",
  terraza: "Terraza",
  otro: "Otra habitación",
};

export function suggestLabel(roomType: RoomType, existing: readonly string[]): string {
  const base = ROOM_LABELS[roomType];
  if (!existing.some((e) => norm(e) === norm(base))) return base;
  for (let n = 2; ; n++) {
    const candidate = `${base} ${n}`;
    if (!existing.some((e) => norm(e) === norm(candidate))) return candidate;
  }
}

/** Solo el objeto `otro` admite un volumen del cliente (spec 02): el resto sale del catálogo. */
export function itemsFromAnalysis(analysis: RoomAnalysis): RoomRequest["items"] {
  return analysis.items.map((item) =>
    item.catalog_key === "otro"
      ? { catalog_key: item.catalog_key, quantity: item.quantity, estimated_volume_m3: item.unit_volume_m3 }
      : { catalog_key: item.catalog_key, quantity: item.quantity },
  );
}

export function roomsToPackingRequest(rooms: readonly PlanRoom[], level: ContentLevel): PackingRequest {
  return {
    content_level: level,
    rooms: rooms.map((room) => ({
      label: room.label.trim(),
      room_type: room.roomType,
      items: [...room.items],
    })),
  };
}
