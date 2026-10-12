/**
 * Última habitación abierta POR MUDANZA (spec 12 §8, R8.3). Es una conveniencia del cliente, como
 * `lastMove`: el id guardado nunca es de confianza y solo vale si figura entre las habitaciones de
 * esa mudanza que devuelve la API (A01). Cualquier fallo del almacenamiento (modo privado, bloqueado)
 * se trata como «no hay nada guardado». Se borra al cerrar sesión (A07).
 */

import { browserStorage, isUuid } from "@/lib/navigation/last-move";

export const LAST_ROOM_PREFIX = "moveeasy.lastRoom:";

/** Lo mínimo de `Storage` que usa este servicio (permite probarlo sin navegador). */
export interface RoomStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
  key(index: number): string | null;
  readonly length: number;
}

export interface RoomRef {
  id: string;
  name: string;
}

export interface LastRoomStore {
  read(moveId: string): string | null;
  remember(moveId: string, roomId: string): void;
  clear(moveId: string): void;
  clearAll(): void;
}

export function createLastRoom(storage: RoomStorage | null = browserStorage() as RoomStorage | null): LastRoomStore {
  const keyOf = (moveId: string) => `${LAST_ROOM_PREFIX}${moveId}`;
  function clear(moveId: string): void {
    if (!isUuid(moveId)) return;
    try {
      storage?.removeItem(keyOf(moveId));
    } catch {
      // sin almacenamiento: nada que limpiar
    }
  }
  return {
    read(moveId) {
      if (!isUuid(moveId)) return null;
      let raw: string | null = null;
      try {
        raw = storage?.getItem(keyOf(moveId)) ?? null;
      } catch {
        return null;
      }
      if (raw === null) return null;
      if (isUuid(raw)) return raw;
      clear(moveId); // un valor manipulado nunca llega a una URL
      return null;
    },
    remember(moveId, roomId) {
      if (!isUuid(moveId) || !isUuid(roomId)) return;
      try {
        storage?.setItem(keyOf(moveId), roomId);
      } catch {
        // cuota o bloqueo: la app funciona igual sin recordar
      }
    },
    clear,
    clearAll() {
      try {
        if (!storage) return;
        for (let i = storage.length - 1; i >= 0; i -= 1) {
          const key = storage.key(i);
          if (key?.startsWith(LAST_ROOM_PREFIX)) storage.removeItem(key);
        }
      } catch {
        // sin almacenamiento: nada que limpiar
      }
    },
  };
}

/** La última habitación abierta de `moveId`, solo si sigue siendo una de sus habitaciones. */
export function resolveLastRoom(moveId: string, rooms: readonly RoomRef[], store: LastRoomStore): RoomRef | null {
  const stored = store.read(moveId);
  if (stored === null) return null;
  const found = rooms.find((room) => room.id === stored);
  if (found) return found;
  store.clear(moveId); // borrada o ajena: se descarta en silencio
  return null;
}
