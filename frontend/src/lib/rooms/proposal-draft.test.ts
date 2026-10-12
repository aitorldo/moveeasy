import { describe, expect, it } from "vitest";

import type { ProposalEntry } from "@/lib/inventory/proposal";
import {
  createProposalDraft,
  DRAFT_MAX_BYTES,
  DRAFT_MAX_ENTRIES,
  DRAFT_PREFIX,
  DRAFT_VERSION,
  type DraftStorage,
} from "./proposal-draft";

// Spec 12 R6.4, AC-16, AC-17, CL7, A04: borrador de la propuesta de IA en sessionStorage.
// Solo el JSON de los objetos propuestos; NUNCA fotos. Lo guardado es NO fiable al leerlo.

const M = "11111111-1111-4111-8111-111111111111";
const R = "55555555-5555-4555-8555-555555555555";
const R2 = "66666666-6666-4666-8666-666666666666";
const KEY = `${DRAFT_PREFIX}${M}:${R}`;

const entry = (over: Partial<ProposalEntry> = {}): ProposalEntry => ({
  uid: "a1b2c3d4-0000-4000-8000-000000000001",
  catalogKey: "silla",
  name: "Silla de comedor",
  quantity: 4,
  approximate: false,
  category: "mueble",
  fragile: false,
  boxable: null,
  dimensions: null,
  unitVolume: "0.20",
  confidenceLevel: "high",
  custom: null,
  ...over,
});
const proposal = (entries: ProposalEntry[] = [entry()], warnings: string[] = ["LOW_CONFIDENCE"]) => ({ entries, warnings });

function memoryStorage(initial: Record<string, string> = {}): DraftStorage & { data: Record<string, string> } {
  const data = { ...initial };
  return {
    data,
    getItem: (k) => data[k] ?? null,
    setItem: (k, v) => void (data[k] = v),
    removeItem: (k) => void delete data[k],
    key: (i) => Object.keys(data)[i] ?? null,
    get length() {
      return Object.keys(data).length;
    },
  };
}
const raw = (storage: { data: Record<string, string> }) => storage.data[KEY] ?? "";

describe("guardar y recuperar (AC-16, CL7)", () => {
  it("guarda y recupera la propuesta tal cual, con clave por mudanza y habitación", () => {
    const storage = memoryStorage();
    const draft = createProposalDraft(storage);
    draft.save(M, R, proposal([entry(), entry({ uid: "u2", catalogKey: null, name: "Cosa rara", unitVolume: null })]));
    expect(Object.keys(storage.data)).toEqual([KEY]);
    expect(draft.load(M, R)).toEqual(
      proposal([entry(), entry({ uid: "u2", catalogKey: null, name: "Cosa rara", unitVolume: null })]),
    );
  });

  it("incluye una versión de esquema para invalidar formatos antiguos", () => {
    const storage = memoryStorage();
    createProposalDraft(storage).save(M, R, proposal());
    expect(JSON.parse(raw(storage)).v).toBe(DRAFT_VERSION);
  });

  it("recupera objetos personalizados y medidas", () => {
    const storage = memoryStorage();
    const custom = entry({
      catalogKey: null,
      custom: { name: "Baúl", unitVolume: null, dimensions: { width_cm: 80, depth_cm: 40, height_cm: 50 }, fragile: true, boxable: false },
      dimensions: { width_cm: "80", depth_cm: "40", height_cm: "50" },
    });
    const draft = createProposalDraft(storage);
    draft.save(M, R, proposal([custom], []));
    expect(draft.load(M, R)?.entries[0]).toEqual(custom);
  });

  it("una propuesta vacía borra el borrador en vez de guardar nada", () => {
    const storage = memoryStorage();
    const draft = createProposalDraft(storage);
    draft.save(M, R, proposal());
    draft.save(M, R, proposal([], []));
    expect(storage.data).toEqual({});
    expect(draft.load(M, R)).toBeNull();
  });

  it("sin borrador guardado: null", () => {
    expect(createProposalDraft(memoryStorage()).load(M, R)).toBeNull();
  });

  it("las claves son por mudanza Y habitación", () => {
    const storage = memoryStorage();
    const draft = createProposalDraft(storage);
    draft.save(M, R, proposal());
    expect(draft.load(M, R2)).toBeNull();
  });
});

describe("AC-17: NUNCA fotos ni nada derivado de ellas (esquema estricto de campos permitidos)", () => {
  const withExtra = (extra: Record<string, unknown>) => {
    const storage = memoryStorage({
      [KEY]: JSON.stringify({ v: DRAFT_VERSION, entries: [{ ...entry(), ...extra }], warnings: [] }),
    });
    return createProposalDraft(storage);
  };

  it.each([
    ["campo extra «photo»", { photo: "x" }],
    ["campo extra «image»", { image: "abc" }],
    ["campo extra «preview»", { preview: "blob:http://localhost/1" }],
    ["campo desconocido cualquiera", { cualquiera: 1 }],
  ])("rechaza %s (lista de campos PERMITIDOS, no de prohibidos)", (_name, extra) => {
    expect(withExtra(extra).load(M, R)).toBeNull();
  });

  it.each([
    ["data: URI", "data:image/jpeg;base64,/9j/4AAQSkZJRg=="],
    ["data: en mayúsculas", "DATA:image/png;base64,AAAA"],
    ["blob:", "blob:http://localhost:3000/abc-123"],
    ["base64 largo", "A".repeat(300)],
    ["base64 largo con símbolos", `${"Zm9vYmFy".repeat(40)}==`],
  ])("save y load rechazan una cadena que parece imagen: %s", (_name, text) => {
    const storage = memoryStorage();
    const draft = createProposalDraft(storage);
    draft.save(M, R, proposal([entry({ name: text })]));
    expect(storage.data).toEqual({}); // no se guarda
    const planted = memoryStorage({ [KEY]: JSON.stringify({ v: DRAFT_VERSION, entries: [{ ...entry(), name: text }], warnings: [] }) });
    expect(createProposalDraft(planted).load(M, R)).toBeNull(); // y si alguien lo planta, se descarta
  });

  it("también rechaza imágenes escondidas en warnings, unitVolume, categoría o custom", () => {
    const evil = "data:image/png;base64,AAAA";
    for (const bad of [
      { warnings: [evil] },
      { entries: [entry({ unitVolume: evil })] },
      { entries: [entry({ custom: { name: evil, unitVolume: null, dimensions: null, fragile: false, boxable: true } })] },
    ]) {
      const storage = memoryStorage();
      createProposalDraft(storage).save(M, R, { ...proposal(), ...bad });
      expect(storage.data, JSON.stringify(bad).slice(0, 40)).toEqual({});
    }
  });

  it("lo realmente guardado no contiene nada que parezca una imagen", () => {
    const storage = memoryStorage();
    createProposalDraft(storage).save(M, R, proposal());
    const saved = raw(storage);
    expect(saved).not.toMatch(/data:|blob:|base64|[A-Za-z0-9+/=]{200,}/i);
    expect(Object.keys(JSON.parse(saved).entries[0]).sort()).toEqual(
      ["approximate", "boxable", "catalogKey", "category", "confidenceLevel", "custom", "dimensions", "fragile", "name", "quantity", "uid", "unitVolume"].sort(),
    );
  });
});

describe("el contenido guardado es NO fiable: se valida y se descarta en silencio", () => {
  const plant = (value: string) => createProposalDraft(memoryStorage({ [KEY]: value }));

  it("JSON corrupto o no objeto", () => {
    for (const bad of ["{no es json", "null", "[]", "5", '"texto"', ""]) expect(plant(bad).load(M, R), bad).toBeNull();
  });

  it("versión de esquema antigua o futura", () => {
    for (const v of [0, DRAFT_VERSION + 1, "1", null]) {
      expect(plant(JSON.stringify({ v, entries: [entry()], warnings: [] })).load(M, R)).toBeNull();
    }
  });

  it("tipos erróneos, cantidades fuera de rango y categorías desconocidas", () => {
    for (const bad of [
      entry({ quantity: 0 }),
      entry({ quantity: 1001 }),
      entry({ quantity: 1.5 }),
      entry({ quantity: "4" as unknown as number }),
      entry({ category: "inventada" as never }),
      entry({ name: "" }),
      entry({ name: "x".repeat(201) }),
      entry({ approximate: "si" as never }),
      entry({ uid: "" }),
      entry({ unitVolume: "mucho" }),
      entry({ dimensions: { width_cm: "a", depth_cm: "1", height_cm: "1" } }),
    ]) {
      expect(plant(JSON.stringify({ v: DRAFT_VERSION, entries: [bad], warnings: [] })).load(M, R), JSON.stringify(bad).slice(0, 50)).toBeNull();
    }
  });

  it("límites de tamaño: demasiadas entradas o demasiados bytes", () => {
    const many = Array.from({ length: DRAFT_MAX_ENTRIES + 1 }, (_, i) => entry({ uid: `u${i}` }));
    const storage = memoryStorage();
    createProposalDraft(storage).save(M, R, proposal(many));
    expect(storage.data).toEqual({});
    const huge = JSON.stringify({ v: DRAFT_VERSION, entries: [entry()], warnings: [], relleno: "x".repeat(DRAFT_MAX_BYTES) });
    expect(plant(huge).load(M, R)).toBeNull();
  });

  it("una entrada inválida invalida TODO el borrador (no se recupera a medias)", () => {
    const mixed = JSON.stringify({ v: DRAFT_VERSION, entries: [entry(), entry({ quantity: -1, uid: "u2" })], warnings: [] });
    expect(plant(mixed).load(M, R)).toBeNull();
  });

  it("al descartar un borrador inválido también se borra la clave", () => {
    const storage = memoryStorage({ [KEY]: "{roto" });
    createProposalDraft(storage).load(M, R);
    expect(storage.data).toEqual({});
  });

  it("A03: el texto se devuelve tal cual (lo escapa React al pintarlo)", () => {
    const storage = memoryStorage();
    const draft = createProposalDraft(storage);
    draft.save(M, R, proposal([entry({ name: "<b>negrita</b> & más" })]));
    expect(draft.load(M, R)?.entries[0]?.name).toBe("<b>negrita</b> & más");
  });

  it("ids que no son UUID no forman clave", () => {
    const storage = memoryStorage();
    const draft = createProposalDraft(storage);
    draft.save("no-uuid", R, proposal());
    draft.save(M, "../x", proposal());
    expect(storage.data).toEqual({});
    expect(draft.load("no-uuid", R)).toBeNull();
  });
});

describe("borrar y limpiar (AC-07, AC-16)", () => {
  it("clear(move, room) borra solo ese borrador", () => {
    const storage = memoryStorage();
    const draft = createProposalDraft(storage);
    draft.save(M, R, proposal());
    draft.save(M, R2, proposal());
    draft.clear(M, R);
    expect(draft.load(M, R)).toBeNull();
    expect(draft.load(M, R2)).not.toBeNull();
  });

  it("clearAll() (cierre de sesión) borra todos los borradores y solo esos", () => {
    const storage = memoryStorage({ ajena: "1" });
    const draft = createProposalDraft(storage);
    draft.save(M, R, proposal());
    draft.save(M, R2, proposal());
    draft.clearAll();
    expect(storage.data).toEqual({ ajena: "1" });
  });
});

describe("fallos de almacenamiento: la pantalla funciona igual, sin error", () => {
  const broken: DraftStorage = {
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
    length: 1,
  };

  it("cuota llena, modo privado o bloqueado: ninguna operación lanza", () => {
    const draft = createProposalDraft(broken);
    expect(() => draft.save(M, R, proposal())).not.toThrow();
    expect(draft.load(M, R)).toBeNull();
    expect(() => draft.clear(M, R)).not.toThrow();
    expect(() => draft.clearAll()).not.toThrow();
  });

  it("sin almacenamiento (null): no lanza", () => {
    const draft = createProposalDraft(null);
    draft.save(M, R, proposal());
    expect(draft.load(M, R)).toBeNull();
    draft.clearAll();
  });
});
