/**
 * Pestaña activa de la habitación (spec 12 §8, R8.2): «Objetos» o «Analizar con IA». Va en la URL
 * (`?tab=objects|analyze`) para poder recargar, compartir y volver atrás. El valor de la URL no es de
 * confianza: solo vale si está en la lista cerrada; cualquier otra cosa cae en «Objetos».
 */

import { isUuid } from "@/lib/navigation/last-move";

export const ROOM_TABS = ["objects", "analyze"] as const;
export type RoomTab = (typeof ROOM_TABS)[number];
export const DEFAULT_ROOM_TAB: RoomTab = "objects";

export const ROOM_TAB_LABELS: Record<RoomTab, string> = {
  objects: "Objetos",
  analyze: "Analizar con IA",
};

export function parseRoomTab(raw: string | null | undefined): RoomTab {
  return (ROOM_TABS as readonly string[]).includes(raw ?? "") ? (raw as RoomTab) : DEFAULT_ROOM_TAB;
}

/** Ruta de una habitación conservando la pestaña. Solo con UUID: nunca con input sin validar. */
export function roomHref(moveId: string, roomId: string, tab: RoomTab): string | null {
  if (!isUuid(moveId) || !isUuid(roomId)) return null;
  const base = `/moves/${moveId}/rooms/${roomId}`;
  return tab === DEFAULT_ROOM_TAB ? base : `${base}?tab=${tab}`;
}
