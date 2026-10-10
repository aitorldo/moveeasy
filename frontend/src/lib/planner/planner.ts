/** Planificador de mudanza (spec 09, frontend). Lógica pura, sin React. El servidor es la autoridad. */

import { ApiError } from "@/lib/api/errors";
import type { PlannerItem, PlannerPhase, PlannerProfile, PlannerStatus, PlannerSummary, PlannerUrgency } from "@/lib/api/types";
import { PLANNER_PHASES } from "@/lib/api/types";
import { plural } from "@/lib/inventory/text";

export const PHASE_LABELS: Record<PlannerPhase, string> = {
  "2_months": "2 meses antes",
  "1_month": "1 mes antes",
  "1_week": "1 semana antes",
  d_day: "Día de la mudanza",
  after: "Después de la mudanza",
};

export const STATUS_LABELS: Record<PlannerStatus, string> = { pending: "Pendiente", done: "Hecha", skipped: "Omitida" };

/** Icono + texto: la urgencia nunca se comunica solo con el color (WCAG 1.4.1). */
export const URGENCY_LABELS: Record<PlannerUrgency, { icon: string; text: string }> = {
  overdue: { icon: "⚠", text: "Vencida" },
  due_soon: { icon: "⏰", text: "Vence pronto" },
  upcoming: { icon: "🗓", text: "Próxima" },
};

export const MAX_NOTE = 280;
export const MAX_TITLE = 120;
export const MAX_DAYS_AHEAD = 730;
export const MAX_DAYS_AFTER_MOVE = 60;

type Choice<T extends string> = { value: T; label: string };
export const MOVING_MODES: readonly Choice<PlannerProfile["moving_mode"]>[] = [
  { value: "company", label: "Con una empresa de mudanza" },
  { value: "self", label: "Por mi cuenta (furgoneta, ayuda de amigos)" },
  { value: "mixed", label: "Mixto: empresa para lo pesado y yo el resto" },
  { value: "unknown", label: "Aún no lo sé" },
];
export const HOUSING_ORIGINS: readonly Choice<PlannerProfile["housing_origin"]>[] = [
  { value: "rented", label: "Alquilada" },
  { value: "owned", label: "En propiedad" },
  { value: "other", label: "Otra situación" },
  { value: "unknown", label: "Prefiero no decirlo" },
];
export const ELEVATOR: readonly Choice<PlannerProfile["elevator_origin"]>[] = [
  { value: "yes", label: "Sí" },
  { value: "no", label: "No" },
  { value: "unknown", label: "No lo sé" },
];
export const FLAGS: readonly { key: "change_municipality" | "has_pets" | "has_school_children" | "needs_storage"; label: string }[] = [
  { key: "change_municipality", label: "Me cambio de municipio" },
  { key: "has_pets", label: "Tengo mascotas" },
  { key: "has_school_children", label: "Hay niños en edad escolar" },
  { key: "needs_storage", label: "Necesito un trastero o guardamuebles" },
];

export const DEFAULT_PROFILE: PlannerProfile = {
  moving_mode: "unknown",
  housing_origin: "unknown",
  elevator_origin: "unknown",
  elevator_destination: "unknown",
  change_municipality: false,
  has_pets: false,
  has_school_children: false,
  needs_storage: false,
};

// --- Fechas (sin zonas horarias: son fechas de calendario) ------------------------------------

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Fecha real del calendario: «2026-02-30» no lo es (JavaScript la desbordaría a marzo). */
function isRealDate(iso: string): boolean {
  if (!ISO_DATE.test(iso)) return false;
  const date = new Date(`${iso}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === iso;
}

/** «2026-12-15» -> «15 de diciembre de 2026». Una cadena que no es fecha se devuelve vacía. */
export function formatDate(iso: string | null | undefined): string {
  if (!iso || !isRealDate(iso)) return "";
  const date = new Date(`${iso}T00:00:00Z`);
  return new Intl.DateTimeFormat("es-ES", { dateStyle: "long", timeZone: "UTC" }).format(date);
}

/** Fecha de hoy del navegador como «AAAA-MM-DD» (calendario local). */
export function todayIso(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function addDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export type DateProblem = "EMPTY" | "INVALID" | "PAST" | "TOO_FAR";
export const MOVE_DATE_MESSAGES: Record<DateProblem, string> = {
  EMPTY: "Indica la fecha de la mudanza.",
  INVALID: "La fecha no es válida.",
  PAST: "La fecha no puede ser anterior a hoy.",
  TOO_FAR: "La fecha no puede superar los dos años desde hoy.",
};

export function validateMoveDate(value: string, today: string = todayIso()): DateProblem | null {
  if (value.trim() === "") return "EMPTY";
  if (!isRealDate(value)) return "INVALID";
  if (value < today) return "PAST";
  if (value > addDays(today, MAX_DAYS_AHEAD)) return "TOO_FAR";
  return null;
}

export type DueProblem = "EMPTY" | "INVALID" | "PAST" | "TOO_LATE";
export const DUE_DATE_MESSAGES: Record<DueProblem, string> = {
  EMPTY: "Indica una fecha.",
  INVALID: "La fecha no es válida.",
  PAST: "La fecha no puede ser anterior a hoy.",
  TOO_LATE: "La fecha no puede superar los 60 días posteriores a la mudanza.",
};

export function validateDueDate(value: string, moveDate: string, today: string = todayIso()): DueProblem | null {
  if (value.trim() === "") return "EMPTY";
  if (!isRealDate(value)) return "INVALID";
  if (value < today) return "PAST";
  if (value > addDays(moveDate, MAX_DAYS_AFTER_MOVE)) return "TOO_LATE";
  return null;
}

// --- Tareas: agrupar, progreso y mensajes ------------------------------------------------------

export interface Counts {
  total: number;
  done: number;
  skipped: number;
  overdue: number;
  percent: number;
}

/** Mismo cálculo que el servidor: hechas / (total − omitidas), 0 si el denominador es 0. */
export function computeCounts(items: readonly PlannerItem[]): Counts {
  const done = items.filter((i) => i.status === "done").length;
  const skipped = items.filter((i) => i.status === "skipped").length;
  const base = items.length - skipped;
  return {
    total: items.length,
    done,
    skipped,
    overdue: items.filter((i) => i.urgency === "overdue").length,
    percent: base > 0 ? Math.round((1000 * done) / base) / 10 : 0,
  };
}

export function progressText(c: Counts): string {
  const base = c.total - c.skipped;
  const percent = String(c.percent).replace(".", ",");
  return `${c.done} de ${base} tareas completadas (${percent} %)`;
}

export function phaseProgress(items: readonly PlannerItem[]): { phase: PlannerPhase; done: number; total: number }[] {
  return PLANNER_PHASES.map((phase) => {
    const own = items.filter((i) => i.phase === phase && i.status !== "skipped");
    return { phase, done: own.filter((i) => i.status === "done").length, total: own.length };
  });
}

export interface Filters {
  phase: PlannerPhase | "all";
  status: PlannerStatus | "all";
  urgency: PlannerUrgency | "all";
}
export const NO_FILTERS: Filters = { phase: "all", status: "all", urgency: "all" };

export function applyFilters(items: readonly PlannerItem[], f: Filters): PlannerItem[] {
  return items.filter(
    (i) =>
      (f.phase === "all" || i.phase === f.phase) &&
      (f.status === "all" || i.status === f.status) &&
      (f.urgency === "all" || i.urgency === f.urgency),
  );
}

const PRIORITY_RANK: Record<PlannerItem["priority"], number> = { high: 0, normal: 1, low: 2 };

/** Mismo orden total que el servidor (fecha, prioridad, orden del catálogo, id): estable. */
export function sortItems(items: readonly PlannerItem[]): PlannerItem[] {
  return [...items].sort(
    (a, b) =>
      a.due_date.localeCompare(b.due_date) ||
      PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority] ||
      a.sort_order - b.sort_order ||
      a.id.localeCompare(b.id),
  );
}

/** Las vencidas pendientes van destacadas aparte; el resto, por fase (en el orden del servidor). */
export function splitItems(items: readonly PlannerItem[]): {
  overdue: PlannerItem[];
  phases: { phase: PlannerPhase; items: PlannerItem[] }[];
} {
  const overdue = items.filter((i) => i.urgency === "overdue");
  const rest = items.filter((i) => i.urgency !== "overdue");
  return {
    overdue,
    phases: PLANNER_PHASES.map((phase) => ({ phase, items: rest.filter((i) => i.phase === phase) })).filter((g) => g.items.length > 0),
  };
}

/** Anuncio `aria-live` al marcar o desmarcar: «Tarea completada. 12 de 30». */
export function toggleAnnouncement(status: PlannerStatus, c: Counts): string {
  const base = c.total - c.skipped;
  const tail = `${c.done} de ${base}`;
  if (status === "done") return `Tarea completada. ${tail}`;
  if (status === "skipped") return `Tarea omitida. ${tail}`;
  return `Tarea marcada como pendiente. ${tail}`;
}

/** Resumen del efecto de un cambio de fecha o perfil para el diálogo de confirmación. */
export function summaryText(s: PlannerSummary): string {
  const parts: string[] = [];
  if (s.created > 0) parts.push(`se añadirán ${plural(s.created, "tarea", "tareas")}`);
  if (s.removed > 0) parts.push(`se quitarán ${plural(s.removed, "tarea pendiente", "tareas pendientes")}`);
  if (s.updated > 0) parts.push(`se actualizarán ${plural(s.updated, "fecha o texto", "fechas o textos")} de tareas pendientes`);
  if (parts.length === 0) return "No cambiará ninguna tarea.";
  const text = parts.join(", ");
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}. Lo que ya has hecho, omitido, reprogramado o añadido tú no se toca.`;
}

export function regenerateText(s: PlannerSummary): string {
  if (s.created + s.updated + s.removed === 0) return "El checklist ya estaba al día.";
  return `Checklist actualizado: ${s.created} añadidas, ${s.updated} actualizadas, ${s.removed} quitadas.`;
}

export const PLANNER_MESSAGES = {
  loading: "Cargando el planificador…",
  gone: "Esta mudanza ya no existe. Volviendo a tus mudanzas…",
} as const;

/** Mensaje de un error de acción (429 con el tiempo de espera). Nunca texto del servidor. */
export function plannerErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429 || error.code === "RATE_LIMITED") {
      const seconds = error.retryAfterSeconds;
      return seconds
        ? `Demasiadas peticiones. Espera ${seconds} ${seconds === 1 ? "segundo" : "segundos"} y vuelve a intentarlo.`
        : "Demasiadas peticiones. Espera un momento y vuelve a intentarlo.";
    }
    return error.userMessage;
  }
  return new ApiError(0, "NETWORK_ERROR").userMessage;
}

export const APP_LINKS: Record<string, string> = {
  box_labels: "Abrir etiquetas de cajas",
  box_estimate: "Estimar cajas",
  budget: "Ver presupuesto",
};

/** `app_link` -> ruta de la pantalla, dentro de la mudanza. Un valor desconocido (un servidor más
 * nuevo que este cliente) no da enlace en vez de un enlace roto o un fallo (spec 11 §11). */
const APP_LINK_ROUTES: Record<string, string> = {
  box_labels: "packing",
  box_estimate: "packing",
  budget: "budget",
};

export function appLinkHref(moveId: string, link: string | null | undefined): string | null {
  if (!link || !Object.prototype.hasOwnProperty.call(APP_LINK_ROUTES, link)) return null;
  return `/moves/${encodeURIComponent(moveId)}/${APP_LINK_ROUTES[link]}`;
}
