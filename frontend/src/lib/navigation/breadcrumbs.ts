/**
 * Migas de pan (spec 12, R5.6 y R10.4). Función pura: ruta + nombres → migas de escritorio y miga
 * corta de móvil. No escapa nada: los nombres son texto y React los escapa al pintarlos (A03).
 */

import { isUuid } from "./last-move";

export type StepKey = "details" | "rooms" | "packing" | "budget" | "planner";

export interface RouteInfo {
  moveId: string | null;
  step: StepKey | null;
  roomId: string | null;
}

export interface Crumb {
  label: string;
  /** `null` en la última miga (página actual) */
  href: string | null;
}

export interface Breadcrumbs {
  items: Crumb[];
  /** Nivel superior para móvil (`‹ {mudanza}`); `null` si no hay migas */
  short: Crumb | null;
}

export const STEP_LABELS: Record<StepKey, string> = {
  details: "Datos de la mudanza",
  rooms: "Habitaciones",
  packing: "Cajas y materiales",
  budget: "Presupuesto",
  planner: "Planificador",
};

const NONE: RouteInfo = { moveId: null, step: null, roomId: null };

export function parseRoute(pathname: string): RouteInfo {
  const parts = pathname.split("/").filter(Boolean);
  if (parts[0] !== "moves" || !isUuid(parts[1])) return NONE;
  const moveId = parts[1];
  const step = parts[2] && parts[2] in STEP_LABELS ? (parts[2] as StepKey) : null;
  if (step === null) return { moveId, step: null, roomId: null };
  const roomId = step === "rooms" && isUuid(parts[3]) ? parts[3] : null;
  return { moveId, step, roomId };
}

export function buildBreadcrumbs(
  route: RouteInfo,
  names: { moveName: string | null; roomName: string | null },
): Breadcrumbs {
  const { moveId, step, roomId } = route;
  if (moveId === null) return { items: [], short: null };

  const moveHref = `/moves/${moveId}`;
  const moveLabel = names.moveName ?? "Mudanza";
  const all: Crumb[] = [{ label: "Mudanzas", href: "/moves" }, { label: moveLabel, href: moveHref }];
  if (step !== null) all.push({ label: STEP_LABELS[step], href: `${moveHref}/${step}` });
  if (roomId !== null) all.push({ label: names.roomName ?? "Habitación", href: null });

  const items = all.map((crumb, i) => (i === all.length - 1 ? { ...crumb, href: null } : crumb));
  // R5.6: móvil, solo el nivel superior. En la mudanza misma ese nivel es la lista.
  const short = step === null ? { label: "Mudanzas", href: "/moves" } : { label: moveLabel, href: moveHref };
  return { items, short };
}
