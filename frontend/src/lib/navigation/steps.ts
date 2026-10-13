/**
 * Pasos del flujo guiado de una mudanza (spec 12, §6). Funciones puras: los componentes solo
 * pintan lo que devuelven. El stepper es ORIENTATIVO (D3): un aviso nunca bloquea un paso.
 */

import { isUuid } from "./last-move";
import { STEP_LABELS, type StepKey } from "./breadcrumbs";

export type { StepKey };

/** Orden del negocio (D4). Spec 13: «Datos de la mudanza» es el primer paso, antes de Habitaciones. */
export const STEP_ORDER: readonly StepKey[] = ["details", "rooms", "packing", "budget", "planner"];

/** Lo mínimo que hace falta saber de una mudanza para calcular el estado de sus pasos */
export interface FlowData {
  moveDate: string | null;
  rooms: readonly { itemCount: number }[];
  hasBudgetInputs: boolean;
  hasPlanner: boolean;
  /**
   * Spec 13: ¿fecha, origen y destino indicados? `undefined` = el perfil aún no se ha cargado: ni se
   * da el paso por completado ni se recomienda (no se redirige a ciegas).
   */
  hasDetails?: boolean;
}

export type StepStatus = "completed" | "current" | "pending" | "warning";

export interface StepWarning {
  /** Texto corto para «Falta: {reason}» en el stepper */
  reason: string;
  /** Frase completa para el aviso del paso (`role="status"`) */
  message: string;
  /** Paso al que enlaza el aviso; `null` si el problema se resuelve en el propio paso */
  fixStep: StepKey | null;
}

export interface StepState {
  step: StepKey;
  label: string;
  completed: boolean;
  current: boolean;
  warning: StepWarning | null;
  /** Estado a mostrar (texto + icono): en curso > completado > aviso > pendiente */
  status: StepStatus;
}

/** Estado de los pasos a partir de lo que devuelve la API (lo comparten el stepper y el resumen de Inicio). */
export function toFlowData(
  move: { move_date: string | null; rooms: readonly { item_count: number }[] },
  hasBudgetInputs: boolean,
  hasPlanner: boolean,
): FlowData {
  return {
    moveDate: move.move_date,
    rooms: move.rooms.map((room) => ({ itemCount: room.item_count })),
    hasBudgetInputs,
    hasPlanner,
  };
}

/** Une el estado de los pasos con el perfil resuelto (spec 13): datos completos = fecha, origen y destino. */
export function withProfile(
  data: FlowData,
  profile: { move_date: string | null; origin: { municipality: unknown }; destination: { municipality: unknown } } | null,
): FlowData {
  if (profile === null) return data;
  const places = profile.origin.municipality !== null && profile.destination.municipality !== null;
  return { ...data, moveDate: profile.move_date ?? data.moveDate, hasDetails: profile.move_date !== null && places };
}

const hasObjects = (data: FlowData) => data.rooms.some((room) => room.itemCount > 0);

/**
 * Regla aislada (spec 12 §16, pregunta 2): presupuesto «completado» = datos guardados Y objetos con
 * los que calcular. El resultado no se guarda (spec 11, D3), así que «calculado» es «calculable»;
 * no se llama a `GET /budget` (limitado y con 503 posibles) solo para pintar el stepper.
 */
export function isBudgetComplete(data: FlowData): boolean {
  return data.hasBudgetInputs && hasObjects(data);
}

const COMPLETED: Record<StepKey, (data: FlowData) => boolean> = {
  details: (data) => data.hasDetails === true,
  rooms: hasObjects,
  packing: hasObjects,
  budget: isBudgetComplete,
  planner: (data) => data.hasPlanner,
};

const WARNINGS: Record<StepKey, (data: FlowData) => StepWarning | null> = {
  details: () => null, // primer paso: nada que lo preceda
  rooms: () => null,
  packing: (data) =>
    hasObjects(data)
      ? null
      : { reason: "objetos en las habitaciones", message: "Añade objetos para calcular cajas", fixStep: "rooms" },
  budget: (data) =>
    hasObjects(data)
      ? null
      : { reason: "cajas y volumen", message: "Calcula cajas y volumen primero", fixStep: "packing" },
  planner: (data) =>
    data.hasPlanner || data.moveDate
      ? null
      : { reason: "fecha de mudanza", message: "Indica la fecha de mudanza", fixStep: null },
};

export function deriveStepStates(data: FlowData, currentStep: StepKey | null): StepState[] {
  return STEP_ORDER.map((step) => {
    const completed = COMPLETED[step](data);
    const warning = WARNINGS[step](data);
    const current = step === currentStep;
    const status: StepStatus = current ? "current" : completed ? "completed" : warning ? "warning" : "pending";
    return { step, label: STEP_LABELS[step], completed, current, warning, status };
  });
}

/** Primer paso no completado en el orden 1→4; con todos completados, el 4 (§6.4). */
export function recommendedStep(data: FlowData): StepKey {
  // Con el perfil sin cargar no se recomienda «Datos de la mudanza»: se sigue con el primer paso conocido
  const known = STEP_ORDER.filter((step) => step !== "details" || data.hasDetails !== undefined);
  return known.find((step) => !COMPLETED[step](data)) ?? "planner";
}

export interface StepLink {
  step: StepKey;
  label: string;
}

function neighbour(step: StepKey, offset: -1 | 1): StepLink | null {
  const target = STEP_ORDER[STEP_ORDER.indexOf(step) + offset];
  return target ? { step: target, label: STEP_LABELS[target] } : null;
}
export const previousStep = (step: StepKey) => neighbour(step, -1);
export const nextStep = (step: StepKey) => neighbour(step, 1);

/** Ruta de «Datos de la mudanza» (primer paso), con el paso al que volver tras editar (`?next=`). */
export function detailsPath(moveId: string, next?: StepKey): string | null {
  const base = stepPath(moveId, "details");
  const nextPath = next ? stepPath(moveId, next) : null;
  return base && nextPath ? `${base}?next=${encodeURIComponent(nextPath)}` : base;
}

/** Ruta de un paso. Solo con un UUID: nada construido con input sin validar (open redirect). */
export function stepPath(moveId: string, step: StepKey): string | null {
  return isUuid(moveId) ? `/moves/${moveId}/${step}` : null;
}
