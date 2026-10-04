import { describe, expect, it } from "vitest";

import type { CatalogEntry, Item, ItemGroup } from "@/lib/api/types";
import {
  categoryLabel,
  editPatch,
  fillLevelOf,
  filterGroups,
  itemTags,
  NO_FILTERS,
  parseDimension,
  parseQuantity,
  parseVolume,
  pluralUnit,
  quantityLabel,
} from "./items";

const item = (over: Partial<Item> = {}): Item => ({
  id: "i1",
  room_id: "r1",
  catalog_key: "silla",
  catalog_key_obsolete: false,
  name: "Silla",
  category: "mueble",
  quantity: 2,
  approximate: false,
  unit_volume_m3: "0.2",
  total_volume_m3: "0.40",
  volume_source: "catalog",
  dimensions_cm: null,
  fragile: false,
  boxable: false,
  source: "manual",
  status: "confirmed",
  notes: "",
  catalog_snapshot_version: "2.0.0",
  edited: false,
  created_at: "2026-10-04T10:00:00Z",
  updated_at: "2026-10-04T10:00:00Z",
  ...over,
});
const entry = (over: Partial<CatalogEntry> = {}): CatalogEntry => ({
  key: "ropa_armario_2_puertas",
  name: "Ropa de armario de 2 puertas",
  category: "ropa",
  unit: "fardo",
  volume_m3: "0.015",
  fragile_default: false,
  boxable: true,
  preferred_box: "grande",
  aliases: [],
  bulk: true,
  container: "armario",
  fill_levels: { bajo: 12, medio: 20, alto: 30 },
  ...over,
});

describe("cantidades aproximadas (spec 06 §9)", () => {
  it("test_approximate_quantity_shows_approx_sign_and_catalog_unit", () => {
    const books = entry({ key: "libro", unit: "libro", fill_levels: null });
    expect(quantityLabel(item({ approximate: true, quantity: 70 }), books)).toBe("≈ 70 libros");
    expect(quantityLabel(item({ approximate: true, quantity: 20 }), entry({ fill_levels: null }))).toBe(
      "≈ 20 fardos de ropa",
    );
  });
  it("una cantidad exacta se muestra como número normal", () => {
    expect(quantityLabel(item({ quantity: 4 }), undefined)).toBe("4");
  });
  it("sin entrada de catálogo, una aproximada usa «unidades»", () => {
    expect(quantityLabel(item({ approximate: true, quantity: 12 }), undefined)).toBe("≈ 12 unidades");
  });
  it("el llenado solo se muestra si sigue aproximado Y coincide EXACTAMENTE con una franja", () => {
    const e = entry();
    expect(fillLevelOf(item({ approximate: true, quantity: 20 }), e)).toBe("medio");
    expect(fillLevelOf(item({ approximate: true, quantity: 12 }), e)).toBe("bajo");
    expect(fillLevelOf(item({ approximate: true, quantity: 21 }), e)).toBeNull(); // corregida a mano
    expect(fillLevelOf(item({ approximate: false, quantity: 20 }), e)).toBeNull(); // ya no aproximada
    expect(fillLevelOf(item({ approximate: true, quantity: 20 }), entry({ fill_levels: null }))).toBeNull();
    expect(fillLevelOf(item({ approximate: true, quantity: 20 }), undefined)).toBeNull();
    expect(quantityLabel(item({ approximate: true, quantity: 20 }), e)).toBe("≈ 20 fardos de ropa (llenado medio)");
  });
  it("plural de las unidades del catálogo", () => {
    expect(pluralUnit("libro", 1)).toBe("libro");
    expect(pluralUnit("libro", 2)).toBe("libros");
    expect(pluralUnit("par", 3)).toBe("pares");
    expect(pluralUnit("cajon", 2)).toBe("cajones");
    expect(pluralUnit("cajon", 1)).toBe("cajón");
    expect(pluralUnit("pieza", 5)).toBe("piezas");
  });
});

describe("etiquetas con texto", () => {
  it("origen, revisión, delicado, aproximada y clave retirada", () => {
    expect(itemTags(item())).toEqual(["Manual"]);
    expect(
      itemTags(item({ source: "ai", status: "needs_review", fragile: true, approximate: true, catalog_key_obsolete: true })),
    ).toEqual(["IA", "Revisar", "Delicado", "Cantidad aproximada", "Clave retirada del catálogo"]);
  });
  it("categorías desconocidas se muestran tal cual", () => {
    expect(categoryLabel("libros")).toBe("Libros");
    expect(categoryLabel("nueva_categoria")).toBe("nueva_categoria");
  });
});

describe("filtros", () => {
  const groups: ItemGroup[] = [
    {
      category: "mueble",
      item_count: 2,
      total_volume_m3: "0.60",
      items: [item(), item({ id: "i2", name: "Cómoda blanca", fragile: true, source: "ai" })],
    },
    {
      category: "otro",
      item_count: 1,
      total_volume_m3: "0.00",
      items: [item({ id: "i3", name: "Cosa rara", category: "otro", status: "needs_review", source: "ai" })],
    },
  ];
  it("sin filtros devuelve todo", () => {
    expect(filterGroups(groups, NO_FILTERS)).toEqual(groups);
  });
  it("por texto sin tildes ni mayúsculas", () => {
    const out = filterGroups(groups, { ...NO_FILTERS, text: "COMODA" });
    expect(out).toHaveLength(1);
    expect(out[0]?.items.map((i) => i.id)).toEqual(["i2"]);
  });
  it("por categoría, por revisión, por delicados y por origen", () => {
    expect(filterGroups(groups, { ...NO_FILTERS, category: "otro" }).map((g) => g.category)).toEqual(["otro"]);
    expect(filterGroups(groups, { ...NO_FILTERS, kind: "review" })[0]?.items.map((i) => i.id)).toEqual(["i3"]);
    expect(filterGroups(groups, { ...NO_FILTERS, kind: "fragile" })[0]?.items.map((i) => i.id)).toEqual(["i2"]);
    expect(filterGroups(groups, { ...NO_FILTERS, kind: "manual" })[0]?.items.map((i) => i.id)).toEqual(["i1"]);
    expect(filterGroups(groups, { ...NO_FILTERS, kind: "ai" }).flatMap((g) => g.items.map((i) => i.id))).toEqual(["i2", "i3"]);
  });
  it("sin coincidencias, lista vacía; el texto es literal (no una expresión regular)", () => {
    expect(filterGroups(groups, { ...NO_FILTERS, text: "zzz" })).toEqual([]);
    expect(filterGroups(groups, { ...NO_FILTERS, text: ".*" })).toEqual([]);
  });
});

describe("validación numérica", () => {
  it("parseQuantity: entero de 1 a 50 (1000 en granel)", () => {
    expect(parseQuantity("3")).toEqual({ value: 3 });
    expect(parseQuantity(" 50 ")).toEqual({ value: 50 });
    expect(parseQuantity("51")).toEqual({ problem: "OUT_OF_RANGE" });
    expect(parseQuantity("1000", 1000)).toEqual({ value: 1000 });
    expect(parseQuantity("1001", 1000)).toEqual({ problem: "OUT_OF_RANGE" });
    expect(parseQuantity("0")).toEqual({ problem: "OUT_OF_RANGE" });
    expect(parseQuantity("-2")).toEqual({ problem: "OUT_OF_RANGE" });
    expect(parseQuantity("1.5")).toEqual({ problem: "NOT_INTEGER" });
    expect(parseQuantity("")).toEqual({ problem: "EMPTY" });
    expect(parseQuantity("abc")).toEqual({ problem: "NOT_NUMBER" });
    expect(parseQuantity("1e3")).toEqual({ problem: "NOT_NUMBER" });
  });
  it("parseVolume: coma o punto, entre 0 y 5", () => {
    expect(parseVolume("0,25")).toBe("0.25");
    expect(parseVolume("0.001")).toBe("0.001");
    expect(parseVolume("5")).toBe("5");
    expect(parseVolume("0")).toBeNull();
    expect(parseVolume("5.1")).toBeNull();
    expect(parseVolume("-1")).toBeNull();
    expect(parseVolume("NaN")).toBeNull();
    expect(parseVolume("1e2")).toBeNull();
    expect(parseVolume("0.1234567")).toBeNull();
  });
});

describe("medidas", () => {
  it("parseDimension: cm con coma o punto, entre 0 y 1000", () => {
    expect(parseDimension("50")).toBe("50");
    expect(parseDimension("50,5")).toBe("50.5");
    expect(parseDimension("1000")).toBe("1000");
    expect(parseDimension("0")).toBeNull();
    expect(parseDimension("1001")).toBeNull();
    expect(parseDimension("-3")).toBeNull();
    expect(parseDimension("abc")).toBeNull();
    expect(parseDimension("")).toBeNull();
    expect(parseDimension("1e2")).toBeNull();
  });
});

describe("editPatch: solo lo modificado", () => {
  const base = { name: "Silla", quantity: 2, fragile: false, boxable: false, notes: "" };
  it("sin cambios, parche vacío", () => {
    expect(editPatch(item(), base)).toEqual({});
  });
  it("manda solo los campos que cambian", () => {
    expect(editPatch(item(), { ...base, quantity: 5, fragile: true })).toEqual({ quantity: 5, fragile: true });
    expect(editPatch(item(), { ...base, name: "  Silla roja " })).toEqual({ name: "Silla roja" });
  });
  it("test_editing_approximate_quantity: reenviar la misma cantidad aproximada NO la confirma", () => {
    expect(editPatch(item({ approximate: true, quantity: 70 }), { ...base, quantity: 70 })).toEqual({});
    expect(editPatch(item({ approximate: true, quantity: 70 }), { ...base, quantity: 65 })).toEqual({ quantity: 65 });
  });
  it("el volumen solo viaja si cambia (y se compara sin ceros de más)", () => {
    const custom = item({ catalog_key: null, volume_source: "user", unit_volume_m3: "0.2" });
    expect(editPatch(custom, { ...base, unitVolume: "0.20" })).toEqual({});
    expect(editPatch(custom, { ...base, unitVolume: "0.5" })).toEqual({ unit_volume_m3: "0.5" });
  });
});
