/**
 * Objetos iniciales de una habitación nueva (spec 12, fase B): absorbe la entrada manual de la
 * antigua pantalla /packing (spec 04 §5). Lógica pura y sin red: valida las filas y las convierte en
 * entradas de propuesta que se guardan con `saveProposal`, como cualquier otra propuesta. El
 * servidor sigue siendo la autoridad sobre claves, cantidades y volúmenes.
 */

import type { ItemCategory } from "@/lib/api/types";
import { CATALOG } from "@/lib/catalog/catalog.generated";
import type { ProposalEntry } from "./proposal";

export const INITIAL_ITEM_MAX_QUANTITY = 50;
export const INITIAL_ITEMS_MAX = 100;
export const OTHER_KEY = "otro";
const MIN_VOLUME = 0.01;
const MAX_VOLUME = 3.0;

const BY_KEY = new Map(CATALOG.map((item) => [item.key, item]));

export interface RowInput {
  catalogKey: string;
  quantity: string;
  volume: string;
}

export type ItemProblem = "UNKNOWN_KEY" | "BAD_QUANTITY" | "BAD_VOLUME";

export type InitialItemsError =
  | { field: "rows"; reason: "TOO_MANY_ITEMS" }
  | { field: "row"; index: number; reason: ItemProblem };

export const ITEM_MESSAGES: Record<ItemProblem, string> = {
  UNKNOWN_KEY: "Elige un objeto de la lista.",
  BAD_QUANTITY: `La cantidad debe ser un número entero entre 1 y ${INITIAL_ITEM_MAX_QUANTITY}.`,
  BAD_VOLUME: "El volumen de «Otro objeto» debe estar entre 0,01 y 3,00 m³.",
};

export function messageFor(error: InitialItemsError): string {
  if (error.field === "rows") return `Máximo ${INITIAL_ITEMS_MAX} objetos por habitación.`;
  return `Objeto ${error.index + 1}: ${ITEM_MESSAGES[error.reason]}`;
}

const uid = (n: number) => `initial-${n}`;

export function validateInitialItems(
  rows: readonly RowInput[],
): { ok: true; entries: ProposalEntry[] } | { ok: false; error: InitialItemsError } {
  if (rows.length > INITIAL_ITEMS_MAX) return { ok: false, error: { field: "rows", reason: "TOO_MANY_ITEMS" } };

  const entries: ProposalEntry[] = [];
  const positions = new Map<string, number>();
  for (const [index, row] of rows.entries()) {
    const key = row.catalogKey.trim();
    const item = BY_KEY.get(key);
    const fail = (reason: ItemProblem) => ({ ok: false as const, error: { field: "row" as const, index, reason } });
    if (!item) return fail("UNKNOWN_KEY");
    const quantityText = row.quantity.trim();
    const quantity = Number(quantityText);
    if (!/^\d+$/.test(quantityText) || quantity < 1 || quantity > INITIAL_ITEM_MAX_QUANTITY) return fail("BAD_QUANTITY");

    if (key === OTHER_KEY) {
      const text = row.volume.trim().replace(",", ".");
      const volume = Number(text);
      if (!/^\d+(\.\d{1,2})?$/.test(text) || !(volume >= MIN_VOLUME && volume <= MAX_VOLUME)) return fail("BAD_VOLUME");
      entries.push({
        uid: uid(index),
        catalogKey: null,
        name: item.name,
        quantity,
        approximate: false,
        category: item.category as ItemCategory,
        fragile: false,
        boxable: null,
        dimensions: null,
        unitVolume: text,
        confidenceLevel: "",
        custom: { name: item.name, unitVolume: text, dimensions: null, fragile: false, boxable: true },
      });
      continue;
    }

    const at = positions.get(key);
    if (at !== undefined) {
      // Claves repetidas (salvo `otro`) se fusionan sumando cantidades, como hace el servidor
      const current = entries[at] as ProposalEntry;
      const merged = current.quantity + quantity;
      if (merged > INITIAL_ITEM_MAX_QUANTITY) return fail("BAD_QUANTITY");
      entries[at] = { ...current, quantity: merged };
    } else {
      positions.set(key, entries.length);
      entries.push({
        uid: uid(index),
        catalogKey: key,
        name: item.name,
        quantity,
        approximate: false,
        category: item.category as ItemCategory,
        fragile: item.fragile,
        boxable: null,
        dimensions: null,
        unitVolume: item.volume_m3,
        confidenceLevel: "",
        custom: null,
      });
    }
  }
  return { ok: true, entries };
}
