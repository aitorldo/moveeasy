import { describe, expect, it } from "vitest";

import type { RoomAnalysis } from "./api/types";
import { itemsFromAnalysis, MAX_ROOMS, splitForPacking, roomsToPackingRequest, suggestLabel, validateLabel } from "./plan";

const analysis = (items: Partial<RoomAnalysis["items"][number]>[]): RoomAnalysis => ({
  room_type: "salon",
  catalog_version: "1.0.0",
  total_volume_m3: "1.00",
  warnings: [],
  items: items.map((i) => ({
    catalog_key: "silla",
    name: "Silla",
    quantity: 1,
    unit_volume_m3: "0.20",
    total_volume_m3: "0.20",
    confidence: 0.9,
    confidence_level: "alta",
    is_estimated: false,
    fragile: false,
    // campos añadidos por la spec 06 (aditivos); el análisis antiguo no los usa
    approximate: false,
    status: "confirmed",
    unit_volume_known: true,
    boxable: false,
    ...i,
  })),
});

describe("validateLabel (spec 02: 1-60 caracteres, única sin distinguir mayúsculas ni espacios)", () => {
  it("acepta etiquetas válidas", () => {
    expect(validateLabel("Salón", [])).toBeNull();
    expect(validateLabel("a".repeat(60), [])).toBeNull();
  });
  it("rechaza vacía, solo espacios y demasiado larga", () => {
    expect(validateLabel("", [])).toBe("EMPTY");
    expect(validateLabel("   ", [])).toBe("EMPTY");
    expect(validateLabel("a".repeat(61), [])).toBe("TOO_LONG");
  });
  it("detecta duplicados sin distinguir mayúsculas ni espacios extremos", () => {
    expect(validateLabel("  SALÓN ", ["Salón"])).toBe("DUPLICATE");
    expect(validateLabel("Salón 2", ["Salón"])).toBeNull();
  });
  it("cuenta caracteres, no unidades UTF-16", () => {
    expect(validateLabel("😀".repeat(60), [])).toBeNull();
    expect(validateLabel("😀".repeat(61), [])).toBe("TOO_LONG");
  });
});

describe("suggestLabel", () => {
  it("propone un nombre libre a partir del tipo de habitación", () => {
    expect(suggestLabel("salon", [])).toBe("Salón");
    expect(suggestLabel("salon", ["Salón"])).toBe("Salón 2");
    expect(suggestLabel("salon", ["Salón", "salón 2"])).toBe("Salón 3");
    expect(suggestLabel("bano", [])).toBe("Baño");
  });
});

describe("itemsFromAnalysis", () => {
  it("convierte los objetos del análisis; el volumen solo viaja con `otro`", () => {
    const items = itemsFromAnalysis(
      analysis([
        { catalog_key: "silla", quantity: 3 },
        { catalog_key: "otro", quantity: 2, unit_volume_m3: "0.40", is_estimated: true },
      ]),
    );
    expect(items).toEqual([
      { catalog_key: "silla", quantity: 3 },
      { catalog_key: "otro", quantity: 2, estimated_volume_m3: "0.40" },
    ]);
  });
});

describe("roomsToPackingRequest", () => {
  it("arma la petición de la spec 02", () => {
    const req = roomsToPackingRequest(
      [
        { label: " Salón ", roomType: "salon", items: [{ catalog_key: "silla", quantity: 1 }] },
        { label: "Cocina", roomType: "cocina", items: [] },
      ],
      "normal",
    );
    expect(req).toEqual({
      content_level: "normal",
      rooms: [
        { label: "Salón", room_type: "salon", items: [{ catalog_key: "silla", quantity: 1 }] },
        { label: "Cocina", room_type: "cocina", items: [] },
      ],
    });
  });
  it("el máximo de habitaciones coincide con el backend (30)", () => {
    expect(MAX_ROOMS).toBe(30);
  });
});

describe("puente análisis → /packing con el contrato ampliado (spec 06)", () => {
  it("excluye, con su motivo, lo que /packing/estimate no admite: más de 50 unidades y sin volumen", () => {
    const a = analysis([
      { catalog_key: "silla", name: "Silla", quantity: 4 },
      { catalog_key: "libros_estanteria", name: "Libros en estantería", label: "Libros del salón", quantity: 90, approximate: true },
      { catalog_key: "otro", name: "Otro objeto", label: "Cosa rara", quantity: 1, status: "needs_review", unit_volume_known: false },
      { catalog_key: "otro", name: "Otro objeto", quantity: 1, status: "needs_review", unit_volume_m3: "0.03", unit_volume_exact_m3: "0.025" },
    ]);
    const { items, excluded } = splitForPacking(a);
    expect(items).toEqual([
      { catalog_key: "silla", quantity: 4 },
      { catalog_key: "otro", quantity: 1, estimated_volume_m3: "0.025" },
    ]);
    expect(excluded).toEqual([
      { name: "Libros del salón", reason: "OVER_LIMIT" },
      { name: "Cosa rara", reason: "NO_VOLUME" },
    ]);
    expect(itemsFromAnalysis(a)).toEqual(items);
  });
  it("50 unidades todavía se envían", () => {
    expect(splitForPacking(analysis([{ quantity: 50 }])).excluded).toEqual([]);
  });
});
