/** Guardado de una propuesta: importación atómica + resolución encadenada (spec 06 RN-8, RN-9). */

import { ApiError } from "@/lib/api/errors";
import type { ImportMode, ImportResult, UpdateItemBody } from "@/lib/api/types";
import { customPatches, toImportItems, type ProposalEntry } from "./proposal";

export interface SaveDeps {
  importItems: (roomId: string, body: { mode: ImportMode; items: ReturnType<typeof toImportItems> }) => Promise<ImportResult>;
  updateItem: (itemId: string, body: UpdateItemBody) => Promise<unknown>;
}

export interface SaveFailure {
  uid: string;
  name: string;
  error: ApiError | null;
}

export interface SaveResult {
  result: ImportResult;
  /** Aceptados como personalizados que SÍ se resolvieron. */
  resolved: number;
  /** Se guardaron pero quedan «sin catalogar» (su `PATCH accept_custom` falló). */
  failed: SaveFailure[];
}

/**
 * 1) Importa TODA la propuesta (si falla, no se guardó nada y el error se propaga: no hay estado
 * a medias). 2) Aplica `accept_custom` a cada objeto aceptado como personalizado, usando los ids
 * alineados 1:1 con la propuesta. Si alguno falla, ese objeto queda en «sin catalogar» y se
 * informa; NUNCA se repite el import (duplicaría objetos).
 */
export async function saveProposal(
  deps: SaveDeps,
  roomId: string,
  mode: ImportMode,
  entries: readonly ProposalEntry[],
): Promise<SaveResult> {
  const result = await deps.importItems(roomId, { mode, items: toImportItems(entries) });
  const patches = customPatches(entries);
  const failed: SaveFailure[] = [];
  let resolved = 0;
  for (const patch of patches) {
    const id = result.item_ids[patch.index];
    if (id === undefined || result.item_ids.length !== entries.length) {
      failed.push({ uid: patch.uid, name: patch.name, error: null }); // respuesta inesperada
      continue;
    }
    try {
      await deps.updateItem(id, patch.body);
      resolved += 1;
    } catch (e) {
      failed.push({ uid: patch.uid, name: patch.name, error: e instanceof ApiError ? e : null });
    }
  }
  return { result, resolved, failed };
}
