/**
 * Última mudanza abierta (spec 12, R5.3–R5.5, R5.10, R5.11). Es una CONVENIENCIA del cliente, nunca
 * una fuente de verdad: el id guardado solo vale si figura en la lista de mudanzas del propio
 * usuario que devuelve la API (que ya filtra por propietario, A01). Cualquier fallo del almacenamiento
 * (modo privado, bloqueado, cuota) se trata como «no hay nada guardado».
 */

export const LAST_MOVE_KEY = "moveeasy.lastMoveId";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const isUuid = (value: unknown): value is string => typeof value === "string" && UUID.test(value);

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export interface MoveRef {
  id: string;
  name: string;
  /** Fecha de la mudanza (AAAA-MM-DD) si la lista la trae; Inicio la muestra en «Otras mudanzas» */
  moveDate?: string | null;
}

export interface LastMoveStore {
  read(): string | null;
  remember(moveId: string): void;
  clear(): void;
}

/** `localStorage` del navegador, o `null` si no existe o su acceso lanza. */
export function browserStorage(): StorageLike | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function createLastMove(storage: StorageLike | null = browserStorage()): LastMoveStore {
  function clear(): void {
    try {
      storage?.removeItem(LAST_MOVE_KEY);
    } catch {
      // sin almacenamiento: no hay nada que limpiar
    }
  }
  return {
    read() {
      let raw: string | null = null;
      try {
        raw = storage?.getItem(LAST_MOVE_KEY) ?? null;
      } catch {
        return null;
      }
      if (raw === null) return null;
      if (isUuid(raw)) return raw;
      clear(); // un valor manipulado nunca llega a una URL
      return null;
    },
    remember(moveId) {
      if (!isUuid(moveId)) return;
      try {
        storage?.setItem(LAST_MOVE_KEY, moveId);
      } catch {
        // cuota o bloqueo: la app funciona igual sin recordar
      }
    },
    clear,
  };
}

export interface ActiveMove {
  active: MoveRef | null;
  /** La mudanza de la URL no existe o no es del usuario (la API no distingue ambos casos). */
  notFound: boolean;
}

/**
 * Decide la mudanza activa. `moves` es la lista del propio usuario (única fuente de validación).
 * No debe llamarse si la lista no se pudo cargar: un error de red no autoriza a borrar nada.
 */
export function resolveActiveMove({
  moves,
  urlMoveId,
  store,
}: {
  moves: readonly MoveRef[];
  urlMoveId: string | null;
  store: LastMoveStore;
}): ActiveMove {
  if (urlMoveId !== null) {
    const found = moves.find((m) => m.id === urlMoveId);
    if (found) {
      store.remember(found.id);
      return { active: found, notFound: false };
    }
    if (store.read() === urlMoveId) store.clear();
    return { active: null, notFound: true };
  }
  const stored = store.read();
  if (stored === null) return { active: null, notFound: false };
  const found = moves.find((m) => m.id === stored);
  if (found) return { active: found, notFound: false };
  store.clear(); // R5.5: descartado en silencio
  return { active: null, notFound: false };
}
