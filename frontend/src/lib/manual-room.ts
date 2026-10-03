/** Entrada manual de una habitación (spec 04 §5, spec 02). El servidor sigue siendo la autoridad. */

import type { RoomRequest, RoomType } from "./api/types";
import { CATALOG } from "./catalog/catalog.generated";
import { MAX_ROOMS, validateLabel, type LabelProblem } from "./plan";
import type { PlanRoom } from "./plan";

export const MAX_QUANTITY = 50;
export const MAX_ITEMS_PER_ROOM = 100;
export const OTHER_KEY = "otro";
const MIN_VOLUME = 0.01;
const MAX_VOLUME = 3.0;

const KEYS = new Set(CATALOG.map((i) => i.key));

export interface RowInput {
  catalogKey: string;
  quantity: string;
  volume: string;
}

export type ItemProblem = "UNKNOWN_KEY" | "BAD_QUANTITY" | "BAD_VOLUME";
export type ItemResult = { ok: true; item: RoomRequest["items"][number] } | { ok: false; reason: ItemProblem };

export const ITEM_MESSAGES: Record<ItemProblem, string> = {
  UNKNOWN_KEY: "Elige un objeto de la lista.",
  BAD_QUANTITY: `La cantidad debe ser un número entero entre 1 y ${MAX_QUANTITY}.`,
  BAD_VOLUME: "El volumen de «Otro objeto» debe estar entre 0,01 y 3,00 m³.",
};

export function validateManualItem(row: RowInput): ItemResult {
  const key = row.catalogKey.trim();
  if (!KEYS.has(key)) return { ok: false, reason: "UNKNOWN_KEY" };
  const quantity = Number(row.quantity.trim());
  if (!/^\d+$/.test(row.quantity.trim()) || quantity < 1 || quantity > MAX_QUANTITY) {
    return { ok: false, reason: "BAD_QUANTITY" };
  }
  if (key !== OTHER_KEY) return { ok: true, item: { catalog_key: key, quantity } };
  const text = row.volume.trim().replace(",", ".");
  const volume = Number(text);
  if (!/^\d+(\.\d{1,2})?$/.test(text) || !(volume >= MIN_VOLUME && volume <= MAX_VOLUME)) {
    return { ok: false, reason: "BAD_VOLUME" };
  }
  return { ok: true, item: { catalog_key: key, quantity, estimated_volume_m3: text } };
}

export type RoomError =
  | { field: "label"; reason: LabelProblem }
  | { field: "rows"; reason: "NO_ITEMS" | "TOO_MANY_ITEMS" }
  | { field: "row"; index: number; reason: ItemProblem };

export function validateManualRoom(
  input: { label: string; roomType: RoomType; rows: readonly RowInput[] },
  existingLabels: readonly string[],
): { ok: true; room: PlanRoom } | { ok: false; error: RoomError } {
  const labelProblem = validateLabel(input.label, existingLabels);
  if (labelProblem) return { ok: false, error: { field: "label", reason: labelProblem } };
  if (input.rows.length === 0) return { ok: false, error: { field: "rows", reason: "NO_ITEMS" } };
  if (input.rows.length > MAX_ITEMS_PER_ROOM) return { ok: false, error: { field: "rows", reason: "TOO_MANY_ITEMS" } };

  const items: RoomRequest["items"] = [];
  const positions = new Map<string, number>();
  for (const [index, row] of input.rows.entries()) {
    const result = validateManualItem(row);
    if (!result.ok) return { ok: false, error: { field: "row", index, reason: result.reason } };
    const { item } = result;
    const at = positions.get(item.catalog_key);
    if (item.catalog_key !== OTHER_KEY && at !== undefined) {
      // Claves repetidas (salvo `otro`) se fusionan sumando cantidades, como hace el servidor
      const merged = (items[at] as { quantity: number }).quantity + item.quantity;
      if (merged > MAX_QUANTITY) return { ok: false, error: { field: "row", index, reason: "BAD_QUANTITY" } };
      (items[at] as { quantity: number }).quantity = merged;
    } else {
      positions.set(item.catalog_key, items.length);
      items.push(item);
    }
  }
  return { ok: true, room: { label: input.label.trim(), roomType: input.roomType, items } };
}

export { MAX_ROOMS };
