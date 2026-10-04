/** Objetos del inventario (spec 06 §9): etiquetas, cantidades aproximadas, filtros y validaciones. */

import type { CatalogEntry, Item, ItemCategory, ItemGroup, UpdateItemBody } from "@/lib/api/types";

export const CATEGORY_LABELS: Record<ItemCategory, string> = {
  mueble: "Muebles",
  electrodomestico: "Electrodomésticos",
  voluminoso: "Objetos voluminosos",
  otro: "Otros",
  libros: "Libros",
  ropa: "Ropa",
  textil: "Textil y ropa de cama",
  calzado: "Calzado",
  cuadros: "Cuadros",
  espejos: "Espejos",
  menaje: "Menaje",
  cristaleria: "Cristalería",
  electrodomestico_pequeno: "Electrodomésticos pequeños",
  electronica: "Electrónica",
  juguetes: "Juguetes",
  decoracion: "Decoración",
  plantas: "Plantas",
  oficina: "Oficina",
};

export const categoryLabel = (category: string): string => CATEGORY_LABELS[category as ItemCategory] ?? category;

// --- Cantidades aproximadas ---------------------------------------------------------------------

/** Plural de una unidad del catálogo ("libro" → "libros", "cajon" → "cajones", "par" → "pares"). */
export function pluralUnit(unit: string, n: number): string {
  if (n === 1) return unit === "cajon" ? "cajón" : unit;
  if (unit === "cajon") return "cajones";
  if (/[aeiouáéíóú]$/.test(unit)) return `${unit}s`;
  return `${unit}es`;
}

// Qué lleva cada unidad para leerse sola: "≈ 20 fardos de ropa"
const UNIT_CONTEXT: Record<string, string> = { fardo: " de ropa" };

const LEVEL_LABELS: Record<string, string> = { bajo: "bajo", medio: "medio", alto: "alto" };

/** Franja de llenado SOLO si el objeto sigue aproximado y su cantidad es EXACTAMENTE la representativa. */
export function fillLevelOf(item: Pick<Item, "approximate" | "quantity">, entry: CatalogEntry | undefined): string | null {
  if (!item.approximate || !entry?.fill_levels) return null;
  const hit = Object.entries(entry.fill_levels).find(([, representative]) => representative === item.quantity);
  return hit ? (LEVEL_LABELS[hit[0]] ?? null) : null;
}

/** "≈ 70 libros", "≈ 20 fardos de ropa (llenado medio)" o, si es exacta, solo el número. */
export function quantityLabel(item: Pick<Item, "approximate" | "quantity">, entry: CatalogEntry | undefined): string {
  if (!item.approximate) return String(item.quantity);
  const unit = entry ? pluralUnit(entry.unit, item.quantity) : "unidades";
  const context = entry ? (UNIT_CONTEXT[entry.unit] ?? "") : "";
  const level = fillLevelOf(item, entry);
  return `≈ ${item.quantity} ${unit}${context}${level ? ` (llenado ${level})` : ""}`;
}

// --- Etiquetas con texto (nunca solo color) -----------------------------------------------------

export function itemTags(item: Item): string[] {
  const tags = [item.source === "ai" ? "IA" : "Manual"];
  if (item.status === "needs_review") tags.push("Revisar");
  if (item.fragile) tags.push("Delicado");
  if (item.approximate) tags.push("Cantidad aproximada");
  if (item.catalog_key_obsolete) tags.push("Clave retirada del catálogo");
  return tags;
}

// --- Filtros ------------------------------------------------------------------------------------

export type ItemFilter = "all" | "review" | "fragile" | "ai" | "manual";
export const FILTER_LABELS: Record<ItemFilter, string> = {
  all: "Todos",
  review: "Pendientes de revisión",
  fragile: "Delicados",
  ai: "Detectados por IA",
  manual: "Añadidos a mano",
};

const matches: Record<ItemFilter, (i: Item) => boolean> = {
  all: () => true,
  review: (i) => i.status === "needs_review",
  fragile: (i) => i.fragile,
  ai: (i) => i.source === "ai",
  manual: (i) => i.source === "manual",
};

const fold = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

export interface Filters {
  text: string;
  category: ItemCategory | "all";
  kind: ItemFilter;
}
export const NO_FILTERS: Filters = { text: "", category: "all", kind: "all" };

/** Filtra los grupos por texto (sin tildes ni mayúsculas), categoría y tipo; descarta los vacíos. */
export function filterGroups(groups: readonly ItemGroup[], filters: Filters): ItemGroup[] {
  const needle = fold(filters.text.trim());
  return groups
    .filter((g) => filters.category === "all" || g.category === filters.category)
    .map((g) => ({
      ...g,
      items: g.items.filter((i) => matches[filters.kind](i) && (needle === "" || fold(i.name).includes(needle))),
    }))
    .filter((g) => g.items.length > 0);
}

// --- Validación de campos numéricos -------------------------------------------------------------

export const MAX_QUANTITY = 50;
export const MAX_BULK_QUANTITY = 1000;
export const MAX_UNIT_VOLUME = 5;

export type NumberProblem = "EMPTY" | "NOT_INTEGER" | "OUT_OF_RANGE" | "NOT_NUMBER";
export const QUANTITY_MESSAGES: Record<NumberProblem, string> = {
  EMPTY: "Indica una cantidad.",
  NOT_INTEGER: "La cantidad debe ser un número entero.",
  OUT_OF_RANGE: "La cantidad está fuera del rango permitido.",
  NOT_NUMBER: "La cantidad debe ser un número.",
};

/** Cantidad entera de 1 a `max` (50, o 1000 en entradas a granel). */
export function parseQuantity(raw: string, max: number = MAX_QUANTITY): { value: number } | { problem: NumberProblem } {
  const text = raw.trim();
  if (text === "") return { problem: "EMPTY" };
  if (!/^-?\d+(\.\d+)?$/.test(text)) return { problem: "NOT_NUMBER" };
  if (!/^-?\d+$/.test(text)) return { problem: "NOT_INTEGER" };
  const value = Number(text);
  return value >= 1 && value <= max ? { value } : { problem: "OUT_OF_RANGE" };
}

export const VOLUME_MESSAGE = `Indica un volumen entre 0 y ${MAX_UNIT_VOLUME} m³ (por ejemplo 0,25).`;

/** Volumen unitario en m³ con coma o punto. Devuelve la cadena normalizada con punto, o null. */
export function parseVolume(raw: string): string | null {
  const text = raw.trim().replace(",", ".");
  if (!/^\d+(\.\d{1,6})?$/.test(text)) return null;
  const value = Number(text);
  return value > 0 && value <= MAX_UNIT_VOLUME ? text : null;
}

export const MAX_DIMENSION_CM = 1000;
export const DIMENSION_MESSAGE = `Indica medidas en centímetros mayores que 0 y de hasta ${MAX_DIMENSION_CM}.`;

/** Una medida en cm con coma o punto (> 0 y <= 1000). Devuelve la cadena con punto, o null. */
export function parseDimension(raw: string): string | null {
  const text = raw.trim().replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(text)) return null;
  const value = Number(text);
  return value > 0 && value <= MAX_DIMENSION_CM ? text : null;
}

// --- Edición: solo viaja lo que cambia ----------------------------------------------------------

export interface ItemEdit {
  name: string;
  quantity: number;
  fragile: boolean;
  boxable: boolean;
  notes: string;
  /** Solo en objetos que no son de catálogo; cadena con punto. */
  unitVolume?: string;
}

/** Cuerpo del PATCH con SOLO los campos modificados (los demás no se tocan: RN-10). */
export function editPatch(original: Item, edit: ItemEdit): UpdateItemBody {
  const patch: UpdateItemBody = {};
  if (edit.name.trim() !== original.name) patch.name = edit.name.trim();
  if (edit.quantity !== original.quantity) patch.quantity = edit.quantity;
  if (edit.fragile !== original.fragile) patch.fragile = edit.fragile;
  if (edit.boxable !== original.boxable) patch.boxable = edit.boxable;
  if (edit.notes !== original.notes) patch.notes = edit.notes;
  if (edit.unitVolume !== undefined && String(Number(edit.unitVolume)) !== normalizedVolume(original.unit_volume_m3)) {
    patch.unit_volume_m3 = edit.unitVolume;
  }
  return patch;
}

const normalizedVolume = (v: string | null): string | undefined => (v === null ? undefined : String(Number(v)));
