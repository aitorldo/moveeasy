import { describe, expect, it } from "vitest";

import { createLastMove, LAST_MOVE_KEY, resolveActiveMove, type StorageLike } from "./last-move";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
const OWN = [
  { id: A, name: "Piso Madrid" },
  { id: B, name: "Trastero" },
];

function memoryStorage(initial: Record<string, string> = {}): StorageLike & { data: Record<string, string> } {
  const data = { ...initial };
  return {
    data,
    getItem: (k) => data[k] ?? null,
    setItem: (k, v) => void (data[k] = v),
    removeItem: (k) => void delete data[k],
  };
}

const broken: StorageLike = {
  getItem: () => {
    throw new Error("SecurityError");
  },
  setItem: () => {
    throw new Error("QuotaExceededError");
  },
  removeItem: () => {
    throw new Error("SecurityError");
  },
};

describe("lastMove: almacén (R5.3, R5.11)", () => {
  it("R5.3: recuerda y lee el id bajo la clave moveeasy.lastMoveId", () => {
    const storage = memoryStorage();
    const store = createLastMove(storage);
    store.remember(A);
    expect(LAST_MOVE_KEY).toBe("moveeasy.lastMoveId");
    expect(storage.data[LAST_MOVE_KEY]).toBe(A);
    expect(store.read()).toBe(A);
  });

  it("R5.11/A03: un valor que no es un UUID se descarta y se borra (nunca llega a una URL)", () => {
    const storage = memoryStorage({ [LAST_MOVE_KEY]: "../../etc/passwd" });
    const store = createLastMove(storage);
    expect(store.read()).toBeNull();
    expect(storage.data[LAST_MOVE_KEY]).toBeUndefined();
  });

  it("R5.11: remember ignora un id que no es UUID", () => {
    const storage = memoryStorage();
    createLastMove(storage).remember("<script>");
    expect(storage.data).toEqual({});
  });

  it("AC-07: clear elimina la clave", () => {
    const storage = memoryStorage({ [LAST_MOVE_KEY]: A });
    createLastMove(storage).clear();
    expect(storage.data).toEqual({});
  });

  it("localStorage no disponible (modo privado, bloqueado): no lanza y se comporta como vacío", () => {
    const store = createLastMove(broken);
    expect(() => store.remember(A)).not.toThrow();
    expect(store.read()).toBeNull();
    expect(() => store.clear()).not.toThrow();
  });

  it("sin almacenamiento (null, p. ej. render en servidor): no lanza", () => {
    const store = createLastMove(null);
    store.remember(A);
    expect(store.read()).toBeNull();
    store.clear();
  });
});

describe("lastMove: resolución de la mudanza activa (R5.3, R5.4, R5.5, R5.10)", () => {
  it("R5.3: con mudanza en la URL es la activa y se guarda como última abierta", () => {
    const store = createLastMove(memoryStorage());
    const result = resolveActiveMove({ moves: OWN, urlMoveId: B, store });
    expect(result).toEqual({ active: OWN[1], notFound: false });
    expect(store.read()).toBe(B);
  });

  it("R5.4: fuera de una mudanza la activa es la última abierta si figura en la lista propia", () => {
    const store = createLastMove(memoryStorage({ [LAST_MOVE_KEY]: A }));
    expect(resolveActiveMove({ moves: OWN, urlMoveId: null, store })).toEqual({ active: OWN[0], notFound: false });
  });

  it("AC-05/CL2: un id inexistente (borrada) se descarta en silencio y se limpia", () => {
    const storage = memoryStorage({ [LAST_MOVE_KEY]: "33333333-3333-4333-8333-333333333333" });
    const result = resolveActiveMove({ moves: OWN, urlMoveId: null, store: createLastMove(storage) });
    expect(result).toEqual({ active: null, notFound: false });
    expect(storage.data[LAST_MOVE_KEY]).toBeUndefined();
  });

  it("AC-05/A01: un id de OTRO usuario (no está en mi lista) se descarta igual que uno inexistente", () => {
    const foreign = "44444444-4444-4444-8444-444444444444";
    const storage = memoryStorage({ [LAST_MOVE_KEY]: foreign });
    const result = resolveActiveMove({ moves: OWN, urlMoveId: null, store: createLastMove(storage) });
    expect(result.active).toBeNull();
    expect(storage.data).toEqual({});
  });

  it("R5.9/CL9/AC-06: id de la URL que no es mío → notFound, sin activa y NO se guarda", () => {
    const foreign = "44444444-4444-4444-8444-444444444444";
    const storage = memoryStorage();
    const result = resolveActiveMove({ moves: OWN, urlMoveId: foreign, store: createLastMove(storage) });
    expect(result).toEqual({ active: null, notFound: true });
    expect(storage.data).toEqual({});
  });

  it("R5.9/CL9: si la URL apunta a una mudanza borrada que era la última, se limpia", () => {
    const gone = "33333333-3333-4333-8333-333333333333";
    const storage = memoryStorage({ [LAST_MOVE_KEY]: gone });
    const result = resolveActiveMove({ moves: OWN, urlMoveId: gone, store: createLastMove(storage) });
    expect(result.notFound).toBe(true);
    expect(storage.data).toEqual({});
  });

  it("CL11: dos pestañas, cada una usa su URL; el almacén guarda solo la última escrita", () => {
    const store = createLastMove(memoryStorage());
    expect(resolveActiveMove({ moves: OWN, urlMoveId: A, store }).active).toEqual(OWN[0]);
    expect(resolveActiveMove({ moves: OWN, urlMoveId: B, store }).active).toEqual(OWN[1]);
    expect(resolveActiveMove({ moves: OWN, urlMoveId: A, store }).active).toEqual(OWN[0]);
    expect(store.read()).toBe(A);
  });

  it("R5.2: sin mudanzas no hay activa y se limpia lo guardado", () => {
    const storage = memoryStorage({ [LAST_MOVE_KEY]: A });
    expect(resolveActiveMove({ moves: [], urlMoveId: null, store: createLastMove(storage) }).active).toBeNull();
    expect(storage.data).toEqual({});
  });

  it("localStorage roto: la activa de la URL sigue funcionando", () => {
    const result = resolveActiveMove({ moves: OWN, urlMoveId: A, store: createLastMove(broken) });
    expect(result.active).toEqual(OWN[0]);
  });
});
