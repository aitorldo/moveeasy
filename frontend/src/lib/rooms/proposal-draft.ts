/**
 * Borrador de la propuesta de IA en `sessionStorage` (spec 12 R6.4; AC-16, AC-17; CL7). Es una capa
 * de PERSISTENCIA de `ProposalProvider` (la fuente de verdad sigue en memoria), no un segundo estado.
 *
 * Privacidad (A04): se guarda SOLO el JSON de los objetos propuestos. Nada de fotos ni derivados. No
 * se usa una lista de campos prohibidos: el esquema es una lista cerrada de campos PERMITIDOS y se
 * rechaza cualquier cadena que parezca una imagen (`data:`, `blob:`, base64 largo).
 *
 * Lo guardado NO es de confianza (lo puede manipular el usuario o un XSS): al leer se parsea con
 * tolerancia a errores, se valida contra el esquema y los límites, y lo inválido se descarta en
 * silencio. El borrador lleva una versión de esquema para poder invalidar formatos antiguos.
 */

import type { ItemCategory } from "@/lib/api/types";
import type { ProposalEntry } from "@/lib/inventory/proposal";
import { isUuid } from "@/lib/navigation/last-move";

export const DRAFT_PREFIX = "moveeasy.proposal:";
export const DRAFT_VERSION = 1;
export const DRAFT_MAX_ENTRIES = 100;
export const DRAFT_MAX_BYTES = 100_000;
const MAX_WARNINGS = 20;

/** Lo mínimo de `Storage` que usa este servicio (permite probarlo sin navegador). */
export interface DraftStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
  key(index: number): string | null;
  readonly length: number;
}

export interface RoomProposalDraft {
  entries: ProposalEntry[];
  warnings: string[];
}

export function browserSessionStorage(): DraftStorage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null;
  }
}

// --- Esquema estricto -----------------------------------------------------------------------

const CATEGORIES: readonly ItemCategory[] = [
  "mueble", "electrodomestico", "voluminoso", "otro", "libros", "ropa", "textil", "calzado", "cuadros",
  "espejos", "menaje", "cristaleria", "electrodomestico_pequeno", "electronica", "juguetes", "decoracion",
  "plantas", "oficina",
]; // prettier-ignore

const ENTRY_KEYS = [
  "approximate", "boxable", "catalogKey", "category", "confidenceLevel", "custom", "dimensions", "fragile",
  "name", "quantity", "uid", "unitVolume",
] as const; // prettier-ignore
const CUSTOM_KEYS = ["boxable", "dimensions", "fragile", "name", "unitVolume"] as const;
const DIMENSION_KEYS = ["depth_cm", "height_cm", "width_cm"] as const;

const DECIMAL = /^\d{1,6}(\.\d{1,4})?$/;
const KEY = /^[a-z0-9_]{1,64}$/;
const CONFIDENCE = /^[a-z_]{0,30}$/;
const MAX_NAME = 200;
const MAX_QUANTITY = 1000;
const MAX_DIMENSION = 100_000;

/** ¿Parece una imagen o un blob? (`data:`, `blob:` o una racha larga de base64) */
export function looksLikeImage(text: string): boolean {
  return /^\s*(data|blob):/i.test(text) || /[A-Za-z0-9+/]{150,}={0,2}/.test(text);
}

type Json = Record<string, unknown>;
const isObject = (value: unknown): value is Json => typeof value === "object" && value !== null && !Array.isArray(value);
const hasExactKeys = (value: Json, keys: readonly string[]) =>
  Object.keys(value).length === keys.length && keys.every((k) => Object.hasOwn(value, k));
const isText = (value: unknown, max: number): value is string =>
  typeof value === "string" && value.trim() !== "" && value.length <= max && !looksLikeImage(value);

function validDimensions(value: unknown): boolean {
  if (value === null) return true;
  if (!isObject(value) || !hasExactKeys(value, DIMENSION_KEYS)) return false;
  return DIMENSION_KEYS.every((k) => {
    const v = value[k];
    if (typeof v === "number") return Number.isFinite(v) && v > 0 && v <= MAX_DIMENSION;
    return typeof v === "string" && DECIMAL.test(v) && Number(v) > 0 && Number(v) <= MAX_DIMENSION;
  });
}

const validVolume = (value: unknown) => value === null || (typeof value === "string" && DECIMAL.test(value));

function validCustom(value: unknown): boolean {
  if (value === null) return true;
  if (!isObject(value) || !hasExactKeys(value, CUSTOM_KEYS)) return false;
  return (
    isText(value.name, MAX_NAME) &&
    validVolume(value.unitVolume) &&
    validDimensions(value.dimensions) &&
    typeof value.fragile === "boolean" &&
    typeof value.boxable === "boolean"
  );
}

function validEntry(value: unknown): value is ProposalEntry {
  if (!isObject(value) || !hasExactKeys(value, ENTRY_KEYS)) return false;
  return (
    isText(value.uid, 64) &&
    (value.catalogKey === null || (typeof value.catalogKey === "string" && KEY.test(value.catalogKey))) &&
    isText(value.name, MAX_NAME) &&
    Number.isInteger(value.quantity) &&
    (value.quantity as number) >= 1 &&
    (value.quantity as number) <= MAX_QUANTITY &&
    typeof value.approximate === "boolean" &&
    (value.category === null || CATEGORIES.includes(value.category as ItemCategory)) &&
    typeof value.fragile === "boolean" &&
    (value.boxable === null || typeof value.boxable === "boolean") &&
    validDimensions(value.dimensions) &&
    validVolume(value.unitVolume) &&
    typeof value.confidenceLevel === "string" &&
    CONFIDENCE.test(value.confidenceLevel) &&
    validCustom(value.custom)
  );
}

function validProposal(value: unknown): value is RoomProposalDraft {
  if (!isObject(value)) return false;
  const { entries, warnings } = value;
  return (
    Array.isArray(entries) &&
    entries.length >= 1 &&
    entries.length <= DRAFT_MAX_ENTRIES &&
    entries.every(validEntry) &&
    Array.isArray(warnings) &&
    warnings.length <= MAX_WARNINGS &&
    warnings.every((w) => isText(w, 100))
  );
}

/** Contenido del borrador ya validado, o `null` si no es de fiar. */
export function parseDraft(raw: string | null): RoomProposalDraft | null {
  if (raw === null || raw.length > DRAFT_MAX_BYTES) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isObject(parsed) || !hasExactKeys(parsed, ["entries", "v", "warnings"]) || parsed.v !== DRAFT_VERSION) return null;
  return validProposal(parsed) ? { entries: parsed.entries as ProposalEntry[], warnings: parsed.warnings as string[] } : null;
}

// --- Servicio -------------------------------------------------------------------------------

export interface ProposalDraftStore {
  save(moveId: string, roomId: string, proposal: RoomProposalDraft): void;
  load(moveId: string, roomId: string): RoomProposalDraft | null;
  clear(moveId: string, roomId: string): void;
  clearAll(): void;
}

export function createProposalDraft(storage: DraftStorage | null = browserSessionStorage()): ProposalDraftStore {
  const keyOf = (moveId: string, roomId: string) => `${DRAFT_PREFIX}${moveId}:${roomId}`;
  const usable = (moveId: string, roomId: string) => isUuid(moveId) && isUuid(roomId);

  function clear(moveId: string, roomId: string): void {
    if (!usable(moveId, roomId)) return;
    try {
      storage?.removeItem(keyOf(moveId, roomId));
    } catch {
      // sin almacenamiento: nada que borrar
    }
  }

  return {
    save(moveId, roomId, proposal) {
      if (!usable(moveId, roomId)) return;
      if (proposal.entries.length === 0) return clear(moveId, roomId);
      const body = { entries: proposal.entries, v: DRAFT_VERSION, warnings: proposal.warnings };
      if (!validProposal(body)) return; // nunca se guarda algo que el esquema no admitiría
      const text = JSON.stringify(body);
      if (text.length > DRAFT_MAX_BYTES) return;
      try {
        storage?.setItem(keyOf(moveId, roomId), text);
      } catch {
        // cuota llena o bloqueado: la pantalla funciona igual sin persistencia
      }
    },
    load(moveId, roomId) {
      if (!usable(moveId, roomId)) return null;
      let raw: string | null = null;
      try {
        raw = storage?.getItem(keyOf(moveId, roomId)) ?? null;
      } catch {
        return null;
      }
      if (raw === null) return null;
      const draft = parseDraft(raw);
      if (draft === null) clear(moveId, roomId); // inválido, antiguo o manipulado: se descarta
      return draft;
    },
    clear,
    clearAll() {
      try {
        if (!storage) return;
        for (let i = storage.length - 1; i >= 0; i -= 1) {
          const key = storage.key(i);
          if (key?.startsWith(DRAFT_PREFIX)) storage.removeItem(key);
        }
      } catch {
        // sin almacenamiento: nada que limpiar
      }
    },
  };
}
