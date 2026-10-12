import { describe, expect, it } from "vitest";

import { INITIAL_ITEMS_MAX, INITIAL_ITEM_MAX_QUANTITY, validateInitialItems } from "./initial-items";

// Alta de habitación con «objetos iniciales» (spec 12 fase B: absorbe ManualRoomForm de la spec 04 §5).
// Los límites son los de la spec 02 / 06: clave del catálogo, cantidad 1-50, volumen de `otro` 0,01-3,00.

const row = (catalogKey: string, quantity = "1", volume = "") => ({ catalogKey, quantity, volume });

describe("validateInitialItems: filas válidas", () => {
  it("sin filas es válido (el bloque es opcional) y no genera entradas", () => {
    expect(validateInitialItems([])).toEqual({ ok: true, entries: [] });
  });

  it("una clave del catálogo se convierte en una entrada catalogada con sus datos del catálogo", () => {
    const result = validateInitialItems([row("silla", "3")]);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.entries).toHaveLength(1);
    expect(result.entries[0]).toMatchObject({ catalogKey: "silla", quantity: 3, approximate: false, custom: null });
    expect(result.entries[0]?.name).toBeTruthy();
    expect(result.entries[0]?.unitVolume).toMatch(/^\d/);
  });

  it("`otro` admite 0,01 y 3,00 y la coma decimal; se convierte en un personalizado con ese volumen", () => {
    for (const volume of ["0,01", "3.00", "1,5"]) {
      const result = validateInitialItems([row("otro", "1", volume)]);
      expect(result.ok, volume).toBe(true);
    }
    const result = validateInitialItems([row("otro", "2", "0,25")]);
    if (!result.ok) throw new Error("debería ser válido");
    expect(result.entries[0]).toMatchObject({
      catalogKey: null,
      quantity: 2,
      unitVolume: "0.25",
      custom: { unitVolume: "0.25", dimensions: null },
    });
  });

  it("el volumen se ignora en objetos que no son `otro` (salen del catálogo)", () => {
    const result = validateInitialItems([row("silla", "1", "9")]);
    expect(result.ok).toBe(true);
  });

  it("junta filas repetidas de la misma clave sumando cantidades (máx. 50), como hace el servidor", () => {
    const merged = validateInitialItems([row("silla", "20"), row("silla", "10")]);
    if (!merged.ok) throw new Error("debería ser válido");
    expect(merged.entries).toHaveLength(1);
    expect(merged.entries[0]?.quantity).toBe(30);
    expect(validateInitialItems([row("silla", "40"), row("silla", "20")])).toMatchObject({
      ok: false,
      error: { field: "row", index: 1, reason: "BAD_QUANTITY" },
    });
  });

  it("`otro` nunca se fusiona: varias filas `otro` son líneas separadas", () => {
    const result = validateInitialItems([row("otro", "1", "0.5"), row("otro", "1", "0.5")]);
    if (!result.ok) throw new Error("debería ser válido");
    expect(result.entries).toHaveLength(2);
  });

  it("cada entrada tiene un uid distinto", () => {
    const result = validateInitialItems([row("silla"), row("mesa_comedor"), row("otro", "1", "1")]);
    if (!result.ok) throw new Error("debería ser válido");
    expect(new Set(result.entries.map((e) => e.uid)).size).toBe(result.entries.length);
  });
});

describe("validateInitialItems: rechazos con la fila que falla (R10: errores accesibles)", () => {
  it.each([
    ["clave desconocida", row("no_existe"), "UNKNOWN_KEY"],
    ["clave vacía", row("  "), "UNKNOWN_KEY"],
    ["cantidad 0", row("silla", "0"), "BAD_QUANTITY"],
    ["cantidad 51", row("silla", "51"), "BAD_QUANTITY"],
    ["cantidad decimal", row("silla", "1.5"), "BAD_QUANTITY"],
    ["cantidad no numérica", row("silla", "abc"), "BAD_QUANTITY"],
    ["cantidad vacía", row("silla", ""), "BAD_QUANTITY"],
    ["otro sin volumen", row("otro", "1", ""), "BAD_VOLUME"],
    ["otro con volumen 0", row("otro", "1", "0"), "BAD_VOLUME"],
    ["otro con volumen 0,009", row("otro", "1", "0.009"), "BAD_VOLUME"],
    ["otro con volumen 3,01", row("otro", "1", "3.01"), "BAD_VOLUME"],
    ["otro con volumen texto", row("otro", "1", "grande"), "BAD_VOLUME"],
  ])("rechaza %s", (_name, bad, reason) => {
    expect(validateInitialItems([row("mesa_comedor"), bad])).toEqual({
      ok: false,
      error: { field: "row", index: 1, reason },
    });
  });

  it("más de 100 filas", () => {
    const many = Array.from({ length: INITIAL_ITEMS_MAX + 1 }, () => row("silla", "1"));
    expect(validateInitialItems(many)).toEqual({ ok: false, error: { field: "rows", reason: "TOO_MANY_ITEMS" } });
  });

  it("límites alineados con el backend", () => {
    expect(INITIAL_ITEM_MAX_QUANTITY).toBe(50);
    expect(INITIAL_ITEMS_MAX).toBe(100);
  });
});
