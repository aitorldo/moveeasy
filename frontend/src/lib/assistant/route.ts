/**
 * Contexto de pantalla del asistente (spec 07a §9): la ruta actual como PLANTILLA (sin ids) y, si
 * procede, el `move_id`. Los ids de campo salen de los `data-help-id` del DOM.
 */

import { FIELD_HELP_IDS } from "./field-help.generated";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export interface ScreenInfo {
  /** Plantilla conocida por el servidor (`/moves/[id]`...). `/` si la pantalla no tiene ayuda. */
  route: string;
  /** Mudanza de la pantalla (UUID en la URL) o `null`. El servidor comprueba que es del usuario. */
  moveId: string | null;
}

export function screenFromPath(pathname: string): ScreenInfo {
  const path = pathname.split(/[?#]/)[0] ?? "/";
  const parts = path.split("/").filter(Boolean);
  if (parts[0] === "moves" && parts[1] !== undefined && UUID.test(parts[1])) {
    const moveId = parts[1];
    if (parts.length === 2) return { route: "/moves/[id]", moveId };
    if (parts.length === 4 && parts[2] === "rooms" && parts[3] !== "") {
      return { route: "/moves/[id]/rooms/[roomId]", moveId };
    }
    if (parts.length === 3 && parts[2] === "packing") return { route: "/moves/[id]/packing", moveId };
    if (parts.length === 3 && parts[2] === "planner") return { route: "/moves/[id]/planner", moveId };
    if (parts.length === 3 && parts[2] === "budget") return { route: "/moves/[id]/budget", moveId };
    return { route: "/", moveId: null };
  }
  const route = `/${parts.join("/")}`;
  return { route: route in FIELD_HELP_IDS && !route.includes("[") ? route : "/", moveId: null };
}

/** `field_id` solo si la ruta lo conoce: un desfase se detecta en tests, no con un 422 al usuario. */
export function knownFieldId(route: string, fieldId: string | null): string | null {
  return fieldId !== null && (FIELD_HELP_IDS[route] ?? []).includes(fieldId) ? fieldId : null;
}
