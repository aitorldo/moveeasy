/** Datos compartidos de la mudanza (spec 13, frontend). Lógica pura, sin React. El servidor es la
 * autoridad (resuelve fuentes antiguas, valida y deriva): aquí se formatea, se valida lo evidente,
 * se arma el cambio parcial y se detectan los «datos cambiados» del planificador. */

import type { Municipality, MoveProfile, MoveProfilePatch, Planner, ScenarioId } from "@/lib/api/types";
import { MAX_FLOOR, parseWhole, SCENARIO_LABELS, type Elevator } from "@/lib/budget/budget";
import { MOVE_DATE_MESSAGES, validateMoveDate, type DateProblem } from "@/lib/planner/planner";

export type MovingMode = "company" | "self";

export const MODE_LABELS: Record<string, string> = {
  company: "Con empresa",
  self: "Por tu cuenta",
  mixed: "Combinando empresa y ayuda propia",
};

export const MODE_OPTIONS: readonly { value: MovingMode; label: string }[] = [
  { value: "company", label: "Con empresa" },
  { value: "self", label: "Por tu cuenta" },
];

export const PROFILE_MESSAGES = {
  loading: "Cargando los datos de la mudanza…",
  saving: "Guardando…",
  saved: "Datos de la mudanza guardados.",
  nothingToSave: "No hay cambios que guardar.",
  chosen: "Escenario elegido.",
  removed: "Elección quitada.",
  firstTime:
    "Indica una sola vez los datos de tu mudanza: la fecha ordena el planificador, el origen y el destino calculan el presupuesto y el escenario decide cómo te mudas.",
  needDate: "Indica la fecha de la mudanza para crear el planificador.",
  needPlaces: "Indica el origen y el destino de la mudanza para calcular el presupuesto.",
  privacy: "Solo guardamos el municipio, la planta y si hay ascensor; nunca direcciones.",
} as const;

export const scenarioName = (id: string | null | undefined): string | null =>
  id ? (SCENARIO_LABELS[id]?.name ?? null) : null;

/** ¿El perfil tiene origen y destino (lo mínimo para calcular el presupuesto)? */
export const hasPlaces = (profile: Pick<MoveProfile, "origin" | "destination">): boolean =>
  profile.origin.municipality !== null && profile.destination.municipality !== null;

// --- Formulario de la pantalla «Datos de la mudanza» -------------------------------------------

export interface PlaceForm {
  municipality: Municipality | null;
  floor: string;
  elevator: Elevator | "";
}

export interface DetailsForm {
  moveDate: string;
  origin: PlaceForm;
  destination: PlaceForm;
  /** Solo se usa sin escenario elegido */
  mode: MovingMode | "";
}

const placeForm = (place: MoveProfile["origin"]): PlaceForm => ({
  municipality: place.municipality,
  floor: place.floor === null ? "" : String(place.floor),
  elevator: place.elevator ?? "",
});

export function formFromProfile(profile: MoveProfile): DetailsForm {
  const mode = profile.moving_mode === "company" || profile.moving_mode === "self" ? profile.moving_mode : "";
  return {
    moveDate: profile.move_date ?? "",
    origin: placeForm(profile.origin),
    destination: placeForm(profile.destination),
    mode,
  };
}

export type DetailsErrors = Partial<Record<"moveDate" | "originFloor" | "destinationFloor", string>>;

const FLOOR_MESSAGE = `Indica una planta entre 0 y ${MAX_FLOOR} (0 = planta baja) o déjala vacía.`;

export function validateDetails(form: DetailsForm, original: DetailsForm, today?: string): DetailsErrors {
  const errors: DetailsErrors = {};
  // Una fecha antigua ya guardada no impide cambiar otros datos: solo se valida si cambia
  if (form.moveDate !== "" && form.moveDate !== original.moveDate) {
    const problem: DateProblem | null = validateMoveDate(form.moveDate, today);
    if (problem) errors.moveDate = MOVE_DATE_MESSAGES[problem];
  }
  for (const [key, floor] of [
    ["originFloor", form.origin.floor],
    ["destinationFloor", form.destination.floor],
  ] as const) {
    if (floor.trim() !== "" && parseWhole(floor, 0, MAX_FLOOR) === null) errors[key] = FLOOR_MESSAGE;
  }
  return errors;
}

/** Diferencias respecto a lo cargado, como cambio parcial (`null` borra). `null` si no hay ninguna. */
export function buildPatch(form: DetailsForm, original: DetailsForm, lockedMode: boolean): MoveProfilePatch | null {
  const patch: MoveProfilePatch = {};
  if (form.moveDate !== original.moveDate) patch.move_date = form.moveDate === "" ? null : form.moveDate;
  for (const side of ["origin", "destination"] as const) {
    const now = form[side];
    const before = original[side];
    const place: NonNullable<MoveProfilePatch["origin"]> = {};
    if (now.municipality?.ine_code !== before.municipality?.ine_code) place.municipality = now.municipality?.ine_code ?? null;
    if (now.floor.trim() !== before.floor.trim()) place.floor = now.floor.trim() === "" ? null : parseWhole(now.floor, 0, MAX_FLOOR);
    if (now.elevator !== before.elevator) place.elevator = now.elevator === "" ? null : now.elevator;
    if (Object.keys(place).length > 0) patch[side] = place;
  }
  if (!lockedMode && form.mode !== original.mode) patch.moving_mode = form.mode === "" ? null : form.mode;
  return Object.keys(patch).length > 0 ? patch : null;
}

// --- Datos cambiados desde que se creó el planificador (spec 13 §7.4) -------------------------

export type SharedField = "date" | "elevators" | "municipalities" | "mode";

export const SHARED_FIELD_LABELS: Record<SharedField, string> = {
  date: "la fecha",
  elevators: "los ascensores",
  municipalities: "el cambio de municipio",
  mode: "cómo te mudas",
};

/**
 * Compara el perfil resuelto con la copia que guardó el planificador al generarse: no hace falta
 * estado nuevo. Un dato que el perfil aún no tiene no cuenta como cambio (no se pregunta lo que
 * no se sabe). El modo solo cuenta cuando el perfil lo deriva de un escenario o de una elección.
 */
export function changedSharedFields(profile: MoveProfile, planner: Pick<Planner, "move_date" | "profile">): SharedField[] {
  const changed: SharedField[] = [];
  if (profile.move_date !== null && profile.move_date !== planner.move_date) changed.push("date");
  const known = (value: string | null) => value !== null && value !== "unknown";
  const origin = profile.origin.elevator;
  const destination = profile.destination.elevator;
  if (
    (known(origin) && origin !== planner.profile.elevator_origin) ||
    (known(destination) && destination !== planner.profile.elevator_destination)
  ) {
    changed.push("elevators");
  }
  if (profile.municipality_changed !== null && profile.municipality_changed !== planner.profile.change_municipality) {
    changed.push("municipalities");
  }
  const mode = profile.effective_moving_mode;
  if (mode !== null && mode !== planner.profile.moving_mode) changed.push("mode");
  return changed;
}

/**
 * Cuerpo del `PUT /planner` con los datos compartidos del perfil y las preguntas propias del
 * planificador. `fallback` es lo que respondió el usuario (o ya tenía el planificador) para lo que el
 * perfil no sabe: el modo, los ascensores y el cambio de municipio solo se preguntan si faltan.
 */
export function plannerBody(
  profile: MoveProfile,
  own: Pick<Planner["profile"], "housing_origin" | "has_pets" | "has_school_children" | "needs_storage">,
  fallback: Pick<Planner["profile"], "moving_mode" | "change_municipality" | "elevator_origin" | "elevator_destination">,
  expectedVersion?: number,
) {
  return {
    move_date: profile.move_date ?? "",
    profile: {
      ...own,
      moving_mode: profile.effective_moving_mode ?? fallback.moving_mode,
      elevator_origin: profile.origin.elevator ?? fallback.elevator_origin,
      elevator_destination: profile.destination.elevator ?? fallback.elevator_destination,
      change_municipality: profile.municipality_changed ?? fallback.change_municipality,
    },
    ...(expectedVersion === undefined ? {} : { expected_version: expectedVersion }),
  };
}

export type { ScenarioId };

// --- Textos de resumen --------------------------------------------------------------------------

type PlaceData = MoveProfile["origin"];

const NOT_SET = "Sin indicar";

export const municipalityText = (place: PlaceData): string =>
  place.municipality ? `${place.municipality.name} (${place.municipality.province_name})` : NOT_SET;

export function floorText(floor: number | null): string {
  if (floor === null) return NOT_SET;
  return floor === 0 ? "planta baja" : `planta ${floor}`;
}

export function elevatorText(elevator: PlaceData["elevator"]): string {
  if (elevator === "yes") return "con ascensor";
  if (elevator === "no") return "sin ascensor";
  return elevator === "unknown" ? "ascensor: no lo sé" : NOT_SET;
}

/** «Madrid (Madrid) · planta 3 · con ascensor» */
export const placeSummary = (place: PlaceData): string =>
  place.municipality === null && place.floor === null && place.elevator === null
    ? NOT_SET
    : [municipalityText(place), floorText(place.floor), elevatorText(place.elevator)].join(" · ");

export const municipalityChangedText = (changed: boolean | null): string =>
  changed === null ? NOT_SET : changed ? "Sí, cambias de municipio" : "No, es el mismo municipio";

export function modeText(profile: Pick<MoveProfile, "effective_moving_mode">): string {
  return profile.effective_moving_mode ? (MODE_LABELS[profile.effective_moving_mode] ?? NOT_SET) : NOT_SET;
}

/** ¿Hay algún dato indicado? Decide si es la primera vez (pantalla con campos vacíos). */
export const isProfileEmpty = (profile: MoveProfile): boolean =>
  profile.move_date === null &&
  placeSummary(profile.origin) === NOT_SET &&
  placeSummary(profile.destination) === NOT_SET &&
  profile.chosen_scenario === null &&
  profile.moving_mode === null;
