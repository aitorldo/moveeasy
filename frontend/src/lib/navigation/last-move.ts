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
  /** Última actividad (renombrar, fecha, habitaciones u objetos; el servidor la mantiene, R5.12) */
  updatedAt?: string;
  createdAt?: string;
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

const time = (iso: string | undefined): number => {
  const value = iso ? Date.parse(iso) : Number.NaN;
  return Number.isNaN(value) ? Number.NEGATIVE_INFINITY : value;
};

/**
 * Mudanza por defecto (spec 12, R5.12): la modificada más recientemente según la API; con la misma
 * fecha de modificación, la creada más recientemente (CL14); y, si aun así empatan, la de menor id,
 * para que no dependa del orden del listado. Las fechas ausentes o inválidas cuentan como las más
 * antiguas. Solo se usa lo que devuelve la API para el usuario autenticado.
 */
export function pickDefaultMove(moves: readonly MoveRef[]): MoveRef | null {
  // `cmp > 0` = `a` va antes que `b`. Se compara con < y > (no con restas: -Infinity - -Infinity es NaN)
  const cmp = (a: number, b: number) => (a > b ? 1 : a < b ? -1 : 0);
  const precedes = (a: MoveRef, b: MoveRef): boolean => {
    const order = cmp(time(a.updatedAt), time(b.updatedAt)) || cmp(time(a.createdAt), time(b.createdAt));
    return order !== 0 ? order > 0 : a.id < b.id;
  };
  return moves.reduce<MoveRef | null>((best, move) => (best === null || precedes(move, best) ? move : best), null);
}

export interface ActiveMove {
  active: MoveRef | null;
  /** La mudanza de la URL no existe o no es del usuario (la API no distingue ambos casos). */
  notFound: boolean;
  /** La activa es la elegida por defecto (R5.12), no la última abierta ni la de la URL */
  isDefault: boolean;
}

/**
 * Decide la mudanza activa. `moves` es la lista del propio usuario (única fuente de validación).
 * Precedencia: la de la URL (R5.3) > la última abierta válida (R5.4) > la modificada más recientemente
 * (R5.12). La elegida por defecto NO se guarda como «última abierta» hasta que el usuario entra en una
 * mudanza. No debe llamarse si la lista no se pudo cargar: un error de red no autoriza a borrar nada.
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
      return { active: found, notFound: false, isDefault: false };
    }
    if (store.read() === urlMoveId) store.clear();
    return { active: null, notFound: true, isDefault: false };
  }
  const stored = store.read();
  if (stored !== null) {
    const found = moves.find((m) => m.id === stored);
    if (found) return { active: found, notFound: false, isDefault: false };
    store.clear(); // R5.5: descartado en silencio
  }
  const fallback = pickDefaultMove(moves);
  return { active: fallback, notFound: false, isDefault: fallback !== null };
}
