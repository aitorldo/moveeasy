/**
 * Resumen de la mudanza activa en Inicio (spec 12 §7, AC-14). Función pura: recibe lo que devuelve
 * la API, bloque a bloque, y devuelve el view-model ya formateado. Cada bloque es tolerante a fallos
 * (CL12): uno caído dice «No disponible» y el resto sigue. No calcula nada del negocio: las cajas y
 * el presupuesto los calcula el servidor; aquí solo se suman/resumen sus números.
 */

import type { Budget, MoveDetail, MoveProfile, PackingPlan, PlannerProgress } from "@/lib/api/types";
import { formatRange, SCENARIO_LABELS } from "@/lib/budget/budget";
import { formatMoveDate, plural, volumeLabel } from "@/lib/inventory/text";
import { recommendedStep, stepPath, toFlowData, withProfile, type StepKey } from "@/lib/navigation/steps";
import { STEP_LABELS } from "@/lib/navigation/breadcrumbs";
import { daysUntil } from "./days-until";

/** Resultado de cargar un bloque. `missing` = «aún no existe» (404 esperado), no un error. */
export type Block<T> = { status: "loading" } | { status: "ok"; data: T } | { status: "missing" } | { status: "error" };

export interface SummaryRaw {
  move: Block<MoveDetail>;
  plan: Block<PackingPlan>;
  budget: Block<Budget>;
  progress: Block<PlannerProgress>;
  /** Datos compartidos (spec 13): sin ellos Inicio funciona igual, solo sin «Elegido» */
  profile?: Block<MoveProfile>;
  /** ¿Hay datos de presupuesto guardados? `null` = no se pudo saber (se trata como «no») */
  hasBudgetInputs: boolean | null;
  /** ¿Hay planificador? `null` = no se pudo saber (se trata como «no») */
  hasPlanner: boolean | null;
}

export type FieldState = "ok" | "pending" | "unavailable" | "loading";
export interface Field {
  state: FieldState;
  text: string;
}
export interface ChecklistField extends Field {
  percent: number | null;
}
export interface DateField {
  text: string;
  /** «Faltan 50 días» · «Es hoy» · «Es mañana» · «Fecha pasada» · `null` sin fecha */
  daysText: string | null;
  state: "ok" | "none" | "past";
}
export interface Cta {
  step: StepKey;
  label: string;
  /** `null` si el id no es un UUID: nunca se construye una ruta con input sin validar */
  href: string | null;
}
export interface MoveSummary {
  name: string | null;
  date: DateField;
  volume: Field;
  pending: Field;
  boxes: Field;
  budget: Field;
  checklist: ChecklistField;
  cta: Cta | null;
}

const UNAVAILABLE: Field = { state: "unavailable", text: "No disponible" };
const PENDING: Field = { state: "pending", text: "Pendiente" };
const LOADING: Field = { state: "loading", text: "Cargando…" };

export const totalBoxes = (plan: Pick<PackingPlan, "boxes_planned">): number =>
  plan.boxes_planned.pequena + plan.boxes_planned.mediana + plan.boxes_planned.grande;

/** Rango global: mínimo más bajo y máximo más alto de los escenarios disponibles. */
export function budgetRange(budget: Pick<Budget, "scenarios">): { min: number; max: number } | null {
  const totals = budget.scenarios.flatMap((s) => (s.available && s.total ? [s.total] : []));
  if (totals.length === 0) return null;
  return { min: Math.min(...totals.map((t) => t.min)), max: Math.max(...totals.map((t) => t.max)) };
}

function dateField(iso: string | null, now: Date): DateField {
  const days = daysUntil(iso, now);
  const text = formatMoveDate(iso);
  if (days === null || text === null) return { text: "Sin fecha", daysText: null, state: "none" };
  if (days < 0) return { text, daysText: "Fecha pasada", state: "past" };
  if (days === 0) return { text, daysText: "Es hoy", state: "ok" };
  if (days === 1) return { text, daysText: "Es mañana", state: "ok" };
  return { text, daysText: `Faltan ${days} días`, state: "ok" };
}

function simple<T>(block: Block<T>, show: (data: T) => Field): Field {
  switch (block.status) {
    case "loading":
      return LOADING;
    case "missing":
      return PENDING;
    case "error":
      return UNAVAILABLE;
    default:
      return show(block.data);
  }
}

/** «Elegido: Por tu cuenta · de 300 € a 550 €» (spec 13 §7.5); `null` si no hay elección calculable. */
function chosenBudgetText(profile: MoveProfile | null, budget: Budget): string | null {
  const id = profile?.chosen_scenario;
  const total = budget.scenarios.find((s) => s.id === id)?.total;
  if (!id || !total) return null;
  return `Elegido: ${SCENARIO_LABELS[id]?.name ?? id} · ${formatRange(total.min, total.max)}`;
}

export function buildMoveSummary(raw: SummaryRaw, now: Date): MoveSummary {
  const { move } = raw;
  const data = move.status === "ok" ? move.data : null;
  const profile = raw.profile?.status === "ok" ? raw.profile.data : null;

  const moveField = (show: (m: MoveDetail) => Field): Field => (data ? show(data) : move.status === "loading" ? LOADING : UNAVAILABLE);

  const cta: Cta | null = data
    ? (() => {
        const step = recommendedStep(withProfile(toFlowData(data, raw.hasBudgetInputs ?? false, raw.hasPlanner ?? false), profile));
        return { step, label: `Continuar: ${STEP_LABELS[step]}`, href: stepPath(data.id, step) };
      })()
    : null;

  const checklist = simple(raw.progress, (p): Field => ({
    state: "ok",
    text: `${p.done} de ${p.total} tareas`,
  }));
  const percent = raw.progress.status === "ok" ? Math.round(raw.progress.data.percent_done) : null;

  return {
    name: data?.name ?? null,
    date: data ? dateField(profile?.move_date ?? data.move_date, now) : { text: move.status === "loading" ? "Cargando…" : "No disponible", daysText: null, state: "none" },
    volume: moveField((m) => ({ state: "ok", text: volumeLabel(m.total_volume_m3) })),
    pending: moveField((m) => ({
      state: "ok",
      text:
        m.pending_review > 0
          ? plural(m.pending_review, "objeto pendiente de revisión", "objetos pendientes de revisión")
          : "Sin objetos pendientes de revisión",
    })),
    boxes: simple(raw.plan, (plan) => {
      const n = totalBoxes(plan);
      return n === 0 ? PENDING : { state: "ok", text: plural(n, "caja", "cajas") };
    }),
    budget: simple(raw.budget, (b) => {
      const range = budgetRange(b);
      const chosen = chosenBudgetText(profile, b);
      if (chosen) return { state: "ok", text: chosen };
      return range ? { state: "ok", text: formatRange(range.min, range.max) } : UNAVAILABLE;
    }),
    checklist: { ...checklist, percent },
    cta,
  };
}
