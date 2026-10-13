/** Presupuesto orientativo de mudanza (spec 11, frontend). Lógica pura, sin React. El servidor es la
 * autoridad: aquí solo se formatea, se valida lo evidente y se traducen códigos a español. */

import type { BudgetInputsBody, MoveProfile } from "@/lib/api/types";

export type Elevator = BudgetInputsBody["origin_elevator"];

export const MAX_FLOOR = 30;
export const MIN_KM = 1;
export const MAX_KM = 3000;
export const MAX_HELPERS = 6;
export const MIN_QUERY = 2;
export const MAX_QUERY = 60;
export const SUGGESTION_LIMIT = 8;
/** Lista desplegable sin texto: los municipios del catálogo, los más poblados primero. */
export const BROWSE_LIMIT = 50;
export const SEARCH_DEBOUNCE_MS = 250;

export const ELEVATOR_OPTIONS: readonly { value: Elevator; label: string }[] = [
  { value: "yes", label: "Sí" },
  { value: "no", label: "No" },
  { value: "unknown", label: "No lo sé" },
];

export const SCENARIO_LABELS: Record<string, { name: string; summary: string }> = {
  company_full: { name: "Empresa con embalaje", summary: "La empresa embala, carga, transporta y descarga." },
  company_transport: {
    name: "Empresa solo transporte",
    summary: "La empresa carga, transporta y descarga; tú pones los materiales.",
  },
  diy: { name: "Por tu cuenta", summary: "Furgoneta de alquiler, combustible y materiales." },
};

export const WARNING_MESSAGES: Record<string, string> = {
  TARIFF_STALE: "Los precios de referencia son antiguos: pueden haber cambiado. Pide presupuestos actualizados.",
  TARIFF_SYNTHETIC: "Datos de prueba: los importes NO son reales.",
  DISTANCE_ESTIMATED: "La distancia es aproximada (línea recta entre municipios con un factor de carretera). Puedes corregirla.",
  ELEVATOR_UNKNOWN: "No sabes si hay ascensor: el rango se amplía para cubrir ambos casos.",
  MANY_TRIPS: "Por tu cuenta harías muchos viajes: valora si compensa.",
  LOW_INVENTORY_CONFIDENCE: "El inventario incluye objetos por revisar o con volumen estimado: el volumen puede variar.",
  ZONE_DEFAULT_APPLIED: "No tenemos un ajuste de precio para tu provincia: se usa el general.",
};

export const REASON_MESSAGES: Record<string, string> = {
  DIY_NOT_REASONABLE: "Con este volumen no es razonable hacerlo por tu cuenta: haría falta demasiados viajes.",
};

export const MATERIAL_LABELS: Record<string, string> = {
  rotulador: "rotuladores",
  etiqueta: "etiquetas",
  caja_pequena: "cajas pequeñas",
  caja_mediana: "cajas medianas",
  caja_grande: "cajas grandes",
  papel_embalar: "papel de embalar",
  cinta_adhesiva: "cinta adhesiva",
  plastico_burbuja: "plástico de burbuja",
  film_estirable: "film estirable",
  manta_proteccion: "mantas de protección",
  cantonera: "cantoneras",
};

export const BUDGET_MESSAGES = {
  loading: "Cargando el presupuesto…",
  calculating: "Calculando el presupuesto…",
  calculated: "Presupuesto calculado. Mira la tabla de resultados.",
  saved: "Datos guardados.",
  saveFirst: "Guarda los datos para calcular el presupuesto.",
  needMunicipalities: "Elige un municipio de origen y otro de destino de las sugerencias.",
  needPlaces: "Indica el origen y el destino de la mudanza para calcular el presupuesto.",
  scenarioChosen: "Escenario elegido. Los importes no cambian.",
  scenarioRemoved: "Elección quitada. Los importes no cambian.",
  noInventory: "Aún no hay inventario del que calcular el presupuesto.",
  searchFailed: "No se pudo buscar municipios. Inténtalo de nuevo.",
  privacy: "Solo guardamos el municipio de origen y destino, nunca direcciones. Si usas el mapa de empresas cercanas, se envía a Google solo el municipio y la provincia de origen.",
} as const;

// --- Importes --------------------------------------------------------------------------------

const euro = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });

/** Céntimos enteros -> «1.230 €» (es-ES). Los totales ya vienen redondeados a 10 € por la API. */
export function formatEuros(cents: number): string {
  return euro.format(cents / 100);
}

/** «De 900 € a 1.200 €» para el texto accesible de un rango. */
export function formatRange(min: number, max: number): string {
  return `de ${formatEuros(min)} a ${formatEuros(max)}`;
}

export function formatKm(km: number): string {
  return `${new Intl.NumberFormat("es-ES").format(km)} km`;
}

/** Fecha ISO «2026-09-20» -> «20 de septiembre de 2026». Una cadena que no es fecha se devuelve vacía. */
export function formatDataDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return "";
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleDateString("es-ES", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

export function formatVolume(volume: string): string {
  const value = Number(volume);
  return Number.isFinite(value) ? `${new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1 }).format(value)} m³` : "";
}

// --- Formulario ------------------------------------------------------------------------------

export interface FormState {
  originFloor: string;
  destinationFloor: string;
  originElevator: Elevator;
  destinationElevator: Elevator;
  distanceOverride: string;
  disassembly: boolean;
  helpers: string;
  helpersPaid: boolean;
}

export const DEFAULT_FORM: FormState = {
  originFloor: "0",
  destinationFloor: "0",
  originElevator: "unknown",
  destinationElevator: "unknown",
  distanceOverride: "",
  disassembly: false,
  helpers: "0",
  helpersPaid: false,
};

export type FieldName = "originFloor" | "destinationFloor" | "distanceOverride" | "helpers";
export type FormErrors = Partial<Record<FieldName, string>>;

const WHOLE = /^\d+$/;

/** Entero en [low, high] o `null`: «2.5», «-1», «abc» y vacío no son enteros válidos. */
export function parseWhole(text: string, low: number, high: number): number | null {
  const trimmed = text.trim();
  if (!WHOLE.test(trimmed)) return null;
  const value = Number(trimmed);
  return value >= low && value <= high ? value : null;
}

export function validateForm(form: FormState): FormErrors {
  const errors: FormErrors = {};
  if (parseWhole(form.originFloor, 0, MAX_FLOOR) === null) errors.originFloor = `Indica una planta entre 0 y ${MAX_FLOOR} (0 = planta baja).`;
  if (parseWhole(form.destinationFloor, 0, MAX_FLOOR) === null) errors.destinationFloor = `Indica una planta entre 0 y ${MAX_FLOOR} (0 = planta baja).`;
  if (form.distanceOverride.trim() !== "" && parseWhole(form.distanceOverride, MIN_KM, MAX_KM) === null) {
    errors.distanceOverride = `Indica los km como un número entero entre ${MIN_KM} y ${MAX_KM}, o déjalo vacío.`;
  }
  if (parseWhole(form.helpers, 0, MAX_HELPERS) === null) errors.helpers = `Indica entre 0 y ${MAX_HELPERS} ayudantes.`;
  return errors;
}

export function toBody(form: FormState, origin: string, destination: string): BudgetInputsBody {
  return {
    origin_municipality: origin,
    destination_municipality: destination,
    origin_floor: parseWhole(form.originFloor, 0, MAX_FLOOR) ?? 0,
    destination_floor: parseWhole(form.destinationFloor, 0, MAX_FLOOR) ?? 0,
    origin_elevator: form.originElevator,
    destination_elevator: form.destinationElevator,
    distance_km_override: form.distanceOverride.trim() === "" ? null : parseWhole(form.distanceOverride, MIN_KM, MAX_KM),
    needs_disassembly_assembly: form.disassembly,
    diy_helpers: parseWhole(form.helpers, 0, MAX_HELPERS) ?? 0,
    diy_helpers_paid: form.helpersPaid,
  };
}

/**
 * Cuerpo del `PUT /budget/inputs` (spec 13): los datos del presupuesto salen del formulario y los
 * compartidos (municipios, plantas, ascensores) del perfil. `null` si faltan origen o destino.
 */
export function toBodyFromProfile(form: FormState, profile: Pick<MoveProfile, "origin" | "destination">): BudgetInputsBody | null {
  const { origin, destination } = profile;
  if (!origin.municipality || !destination.municipality) return null;
  return {
    ...toBody(form, origin.municipality.ine_code, destination.municipality.ine_code),
    origin_floor: origin.floor ?? 0,
    destination_floor: destination.floor ?? 0,
    origin_elevator: origin.elevator ?? "unknown",
    destination_elevator: destination.elevator ?? "unknown",
  };
}

export function fromStored(stored: {
  origin_floor: number;
  destination_floor: number;
  origin_elevator: string;
  destination_elevator: string;
  distance_km_override: number | null;
  needs_disassembly_assembly: boolean;
  diy_helpers: number;
  diy_helpers_paid: boolean;
}): FormState {
  const elevator = (value: string): Elevator => (value === "yes" || value === "no" ? value : "unknown");
  return {
    originFloor: String(stored.origin_floor),
    destinationFloor: String(stored.destination_floor),
    originElevator: elevator(stored.origin_elevator),
    destinationElevator: elevator(stored.destination_elevator),
    distanceOverride: stored.distance_km_override === null ? "" : String(stored.distance_km_override),
    disassembly: stored.needs_disassembly_assembly,
    helpers: String(stored.diy_helpers),
    helpersPaid: stored.diy_helpers_paid,
  };
}

// --- Combobox (patrón ARIA) --------------------------------------------------------------------

/** Texto que se envía al buscador: recortado; `null` si no llega al mínimo o supera el máximo (con
 * menos de 2 letras se muestra la lista desplegable de municipios, no una búsqueda). */
export function searchableQuery(text: string): string | null {
  const trimmed = text.trim();
  return trimmed.length >= MIN_QUERY && trimmed.length <= MAX_QUERY ? trimmed : null;
}

/** Flecha abajo/arriba con vuelta al principio/final. `-1` = ninguna opción activa. */
export function moveActive(current: number, count: number, key: "ArrowDown" | "ArrowUp"): number {
  if (count <= 0) return -1;
  if (key === "ArrowDown") return current < 0 || current >= count - 1 ? 0 : current + 1;
  return current <= 0 ? count - 1 : current - 1;
}

export function resultsAnnouncement(count: number, query: string): string {
  if (query === "") return `${count} municipios en la lista. Usa las flechas para elegir o escribe para filtrar.`;
  if (count === 0) return `No hay municipios que coincidan con «${query}».`;
  return count === 1 ? "1 municipio disponible. Usa las flechas para elegirlo." : `${count} municipios disponibles. Usa las flechas para elegir.`;
}

export function municipalityLabel(m: { name: string; province_name: string }): string {
  return `${m.name} (${m.province_name})`;
}

// --- Errores ------------------------------------------------------------------------------------

export function unavailableMaterialsText(codes: readonly string[]): string {
  if (codes.length === 0) return "";
  return `No incluye: ${codes.map((c) => MATERIAL_LABELS[c] ?? c).join(", ")}.`;
}
