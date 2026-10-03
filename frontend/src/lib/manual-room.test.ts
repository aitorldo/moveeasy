import { describe, expect, it } from "vitest";

import { validateManualItem, validateManualRoom, MAX_ITEMS_PER_ROOM, MAX_QUANTITY } from "./manual-room";

describe("validateManualItem (spec 02: clave del catálogo, cantidad 1-50, volumen de `otro` 0,01-3,00)", () => {
  it("acepta una clave del catálogo con cantidad válida", () => {
    expect(validateManualItem({ catalogKey: "silla", quantity: "3", volume: "" })).toEqual({
      ok: true,
      item: { catalog_key: "silla", quantity: 3 },
    });
  });

  it.each([
    ["clave desconocida", { catalogKey: "no_existe", quantity: "1", volume: "" }, "UNKNOWN_KEY"],
    ["clave vacía", { catalogKey: "  ", quantity: "1", volume: "" }, "UNKNOWN_KEY"],
    ["cantidad 0", { catalogKey: "silla", quantity: "0", volume: "" }, "BAD_QUANTITY"],
    ["cantidad 51", { catalogKey: "silla", quantity: "51", volume: "" }, "BAD_QUANTITY"],
    ["cantidad decimal", { catalogKey: "silla", quantity: "1.5", volume: "" }, "BAD_QUANTITY"],
    ["cantidad no numérica", { catalogKey: "silla", quantity: "abc", volume: "" }, "BAD_QUANTITY"],
    ["cantidad vacía", { catalogKey: "silla", quantity: "", volume: "" }, "BAD_QUANTITY"],
    ["otro sin volumen", { catalogKey: "otro", quantity: "1", volume: "" }, "BAD_VOLUME"],
    ["otro con volumen 0", { catalogKey: "otro", quantity: "1", volume: "0" }, "BAD_VOLUME"],
    ["otro con volumen 0,009", { catalogKey: "otro", quantity: "1", volume: "0.009" }, "BAD_VOLUME"],
    ["otro con volumen 3,01", { catalogKey: "otro", quantity: "1", volume: "3.01" }, "BAD_VOLUME"],
    ["otro con volumen texto", { catalogKey: "otro", quantity: "1", volume: "grande" }, "BAD_VOLUME"],
  ])("rechaza %s", (_name, input, reason) => {
    expect(validateManualItem(input)).toEqual({ ok: false, reason });
  });

  it("`otro` admite 0,01 y 3,00 y la coma decimal; el volumen se normaliza a punto", () => {
    expect(validateManualItem({ catalogKey: "otro", quantity: "1", volume: "0,01" })).toMatchObject({
      ok: true,
      item: { catalog_key: "otro", quantity: 1, estimated_volume_m3: "0.01" },
    });
    expect(validateManualItem({ catalogKey: "otro", quantity: "2", volume: "3.00" })).toMatchObject({ ok: true });
  });

  it("el volumen se ignora en los objetos que no son `otro` (salen del catálogo)", () => {
    expect(validateManualItem({ catalogKey: "silla", quantity: "1", volume: "9" })).toEqual({
      ok: true,
      item: { catalog_key: "silla", quantity: 1 },
    });
  });

  it("límites alineados con el backend", () => {
    expect(MAX_QUANTITY).toBe(50);
    expect(MAX_ITEMS_PER_ROOM).toBe(100);
  });
});

describe("validateManualRoom", () => {
  const row = (catalogKey: string, quantity = "1", volume = "") => ({ catalogKey, quantity, volume });

  it("construye la habitación con etiqueta recortada", () => {
    expect(validateManualRoom({ label: " Despacho ", roomType: "despacho", rows: [row("escritorio")] }, [])).toEqual({
      ok: true,
      room: { label: "Despacho", roomType: "despacho", items: [{ catalog_key: "escritorio", quantity: 1 }] },
    });
  });

  it("etiqueta inválida o duplicada", () => {
    expect(validateManualRoom({ label: "", roomType: "salon", rows: [row("silla")] }, [])).toMatchObject({
      ok: false,
      error: { field: "label", reason: "EMPTY" },
    });
    expect(validateManualRoom({ label: "SALÓN", roomType: "salon", rows: [row("silla")] }, ["Salón"])).toMatchObject({
      ok: false,
      error: { field: "label", reason: "DUPLICATE" },
    });
  });

  it("al menos un objeto; indica la fila que falla", () => {
    expect(validateManualRoom({ label: "A", roomType: "salon", rows: [] }, [])).toMatchObject({
      ok: false,
      error: { field: "rows", reason: "NO_ITEMS" },
    });
    expect(
      validateManualRoom({ label: "A", roomType: "salon", rows: [row("silla"), row("nada")] }, []),
    ).toMatchObject({ ok: false, error: { field: "row", index: 1, reason: "UNKNOWN_KEY" } });
  });

  it("junta filas repetidas de la misma clave sumando cantidades (máx. 50)", () => {
    const ok = validateManualRoom({ label: "A", roomType: "salon", rows: [row("silla", "20"), row("silla", "10")] }, []);
    expect(ok).toMatchObject({ ok: true, room: { items: [{ catalog_key: "silla", quantity: 30 }] } });
    const over = validateManualRoom({ label: "A", roomType: "salon", rows: [row("silla", "40"), row("silla", "20")] }, []);
    expect(over).toMatchObject({ ok: false, error: { field: "row", reason: "BAD_QUANTITY" } });
  });

  it("`otro` nunca se fusiona (spec 02): varias filas `otro` son líneas separadas", () => {
    const res = validateManualRoom(
      { label: "A", roomType: "salon", rows: [row("otro", "1", "0.5"), row("otro", "1", "0.7")] },
      [],
    );
    expect(res).toMatchObject({
      ok: true,
      room: {
        items: [
          { catalog_key: "otro", quantity: 1, estimated_volume_m3: "0.5" },
          { catalog_key: "otro", quantity: 1, estimated_volume_m3: "0.7" },
        ],
      },
    });
  });

  it("máximo de objetos por habitación", () => {
    const rows = Array.from({ length: 101 }, () => row("otro", "1", "0.5"));
    expect(validateManualRoom({ label: "A", roomType: "salon", rows }, [])).toMatchObject({
      ok: false,
      error: { field: "rows", reason: "TOO_MANY_ITEMS" },
    });
  });
});
