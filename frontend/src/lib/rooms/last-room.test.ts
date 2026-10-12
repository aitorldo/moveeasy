import { describe, expect, it } from "vitest";

import { createLastRoom, LAST_ROOM_PREFIX, resolveLastRoom } from "./last-room";

// Spec 12 R8.3: última habitación abierta por mudanza, solo conveniencia; nunca de confianza.

const M1 = "11111111-1111-4111-8111-111111111111";
const M2 = "22222222-2222-4222-8222-222222222222";
const R1 = "55555555-5555-4555-8555-555555555555";
const R2 = "66666666-6666-4666-8666-666666666666";
const FOREIGN = "77777777-7777-4777-8777-777777777777";
const ROOMS = [
  { id: R1, name: "Salón" },
  { id: R2, name: "Cocina" },
];

function memoryStorage(initial: Record<string, string> = {}) {
  const data = { ...initial };
  return {
    data,
    getItem: (k: string) => data[k] ?? null,
    setItem: (k: string, v: string) => void (data[k] = v),
    removeItem: (k: string) => void delete data[k],
    key: (i: number) => Object.keys(data)[i] ?? null,
    get length() {
      return Object.keys(data).length;
    },
  };
}
const broken = {
  getItem: () => {
    throw new Error("SecurityError");
  },
  setItem: () => {
    throw new Error("QuotaExceededError");
  },
  removeItem: () => {
    throw new Error("SecurityError");
  },
  key: () => {
    throw new Error("SecurityError");
  },
  length: 0,
};

describe("lastRoom: almacén por mudanza (R8.3)", () => {
  it("recuerda y lee la última habitación bajo una clave POR MUDANZA", () => {
    const storage = memoryStorage();
    const store = createLastRoom(storage);
    store.remember(M1, R1);
    store.remember(M2, R2);
    expect(storage.data[`${LAST_ROOM_PREFIX}${M1}`]).toBe(R1);
    expect(store.read(M1)).toBe(R1);
    expect(store.read(M2)).toBe(R2);
  });

  it("A03/A01: un valor o una mudanza que no son UUID se descartan (nunca llegan a una URL)", () => {
    const storage = memoryStorage({ [`${LAST_ROOM_PREFIX}${M1}`]: "../../etc/passwd" });
    const store = createLastRoom(storage);
    expect(store.read(M1)).toBeNull();
    expect(storage.data[`${LAST_ROOM_PREFIX}${M1}`]).toBeUndefined();
    store.remember("no-uuid", R1);
    store.remember(M1, "<script>");
    expect(Object.keys(storage.data)).toEqual([]);
  });

  it("clear(move) borra solo esa mudanza y clearAll() borra todas (A07)", () => {
    const storage = memoryStorage({ otra: "x" });
    const store = createLastRoom(storage);
    store.remember(M1, R1);
    store.remember(M2, R2);
    store.clear(M1);
    expect(store.read(M1)).toBeNull();
    expect(store.read(M2)).toBe(R2);
    store.clearAll();
    expect(store.read(M2)).toBeNull();
    expect(storage.data).toEqual({ otra: "x" }); // no toca claves ajenas
  });

  it("almacenamiento no disponible: no lanza y se comporta como vacío", () => {
    const store = createLastRoom(broken);
    expect(() => store.remember(M1, R1)).not.toThrow();
    expect(store.read(M1)).toBeNull();
    expect(() => store.clear(M1)).not.toThrow();
    expect(() => store.clearAll()).not.toThrow();
  });

  it("sin almacenamiento (null): no lanza", () => {
    const store = createLastRoom(null);
    store.remember(M1, R1);
    expect(store.read(M1)).toBeNull();
    store.clearAll();
  });
});

describe("resolveLastRoom: se valida contra las habitaciones de ESTA mudanza (A01)", () => {
  it("válida: devuelve la habitación", () => {
    const store = createLastRoom(memoryStorage());
    store.remember(M1, R2);
    expect(resolveLastRoom(M1, ROOMS, store)).toEqual(ROOMS[1]);
  });

  it("sin nada guardado: null", () => {
    expect(resolveLastRoom(M1, ROOMS, createLastRoom(memoryStorage()))).toBeNull();
  });

  it("inexistente (borrada) o de otra mudanza: se descarta en silencio y se limpia", () => {
    const storage = memoryStorage();
    const store = createLastRoom(storage);
    store.remember(M1, FOREIGN);
    expect(resolveLastRoom(M1, ROOMS, store)).toBeNull();
    expect(storage.data[`${LAST_ROOM_PREFIX}${M1}`]).toBeUndefined();
  });

  it("mudanza sin habitaciones (CL3): null y se limpia", () => {
    const storage = memoryStorage();
    const store = createLastRoom(storage);
    store.remember(M1, R1);
    expect(resolveLastRoom(M1, [], store)).toBeNull();
    expect(storage.data).toEqual({});
  });
});
