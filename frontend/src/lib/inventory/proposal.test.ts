import { describe, expect, it } from "vitest";

import type { CatalogEntry, DetectedItem, RoomAnalysis } from "@/lib/api/types";
import {
  acceptCustom,
  assignToCatalog,
  customPatches,
  needsReview,
  proposalFromAnalysis,
  toImportItems,
  totalVolume,
  withQuantity,
} from "./proposal";

const det = (over: Partial<DetectedItem> = {}): DetectedItem => ({
  catalog_key: "silla",
  name: "Silla",
  quantity: 4,
  unit_volume_m3: "0.20",
  total_volume_m3: "0.80",
  confidence: 0.9,
  confidence_level: "alta",
  is_estimated: false,
  fragile: false,
  label: "Sillas del comedor",
  category: "mueble",
  approximate: false,
  status: "confirmed",
  volume_source: "catalog",
  unit_volume_exact_m3: "0.2",
  unit_volume_known: true,
  boxable: false,
  dimensions_cm: null,
  ...over,
});
const analysis = (items: DetectedItem[]): RoomAnalysis => ({
  room_type: "salon",
  catalog_version: "2.0.0",
  total_volume_m3: "1.00",
  warnings: [],
  items,
});
let n = 0;
const uid = () => `u${++n}`;
const UNCAT = det({
  catalog_key: "otro",
  name: "Otro objeto",
  label: "Escultura <b>rara</b>",
  status: "needs_review",
  quantity: 1,
  unit_volume_m3: "0.03",
  unit_volume_exact_m3: "0.025",
  category: "decoracion",
  dimensions_cm: { width_cm: "25", depth_cm: "25", height_cm: "40" },
  volume_source: "model_estimate",
  is_estimated: true,
});
const CAT = (over: Partial<CatalogEntry> = {}): CatalogEntry => ({
  key: "jarron",
  name: "Jarrón",
  category: "decoracion",
  unit: "pieza",
  volume_m3: "0.007",
  fragile_default: true,
  boxable: true,
  preferred_box: "mediana",
  aliases: [],
  bulk: false,
  container: null,
  fill_levels: null,
  ...over,
});

describe("proposalFromAnalysis", () => {
  it("usa la etiqueta del modelo como texto y marca los sin catalogar", () => {
    const [chairs, sculpture] = proposalFromAnalysis(analysis([det(), UNCAT]), uid);
    expect(chairs).toMatchObject({ catalogKey: "silla", name: "Sillas del comedor", quantity: 4, custom: null });
    expect(needsReview(chairs!)).toBe(false);
    expect(sculpture).toMatchObject({ catalogKey: null, name: "Escultura <b>rara</b>", unitVolume: "0.025" });
    expect(needsReview(sculpture!)).toBe(true);
    expect(sculpture?.dimensions).toEqual({ width_cm: "25", depth_cm: "25", height_cm: "40" });
  });
  it("sin volumen conocido no inventa uno", () => {
    const [e] = proposalFromAnalysis(analysis([{ ...UNCAT, unit_volume_known: false, unit_volume_exact_m3: "0" }]), uid);
    expect(e?.unitVolume).toBeNull();
    expect(totalVolume(e!)).toBeNull();
  });
  it("sin etiqueta usa el nombre", () => {
    const [e] = proposalFromAnalysis(analysis([det({ label: null })]), uid);
    expect(e?.name).toBe("Silla");
  });
  it("uids distintos por objeto", () => {
    const entries = proposalFromAnalysis(analysis([det(), det()]), uid);
    expect(new Set(entries.map((e) => e.uid)).size).toBe(2);
  });
});

describe("resolver sin catalogar (RN-8)", () => {
  const [, uncat] = proposalFromAnalysis(analysis([det(), UNCAT]), uid) as [unknown, ReturnType<typeof proposalFromAnalysis>[number]];
  it("asignar al catálogo adopta su volumen, nombre y atributos y deja de estar pendiente", () => {
    const out = assignToCatalog(uncat, CAT());
    expect(out).toMatchObject({ catalogKey: "jarron", name: "Jarrón", unitVolume: "0.007", fragile: true, dimensions: null });
    expect(needsReview(out)).toBe(false);
    expect(totalVolume(out)).toBe("0.01");
  });
  it("asignar recorta la cantidad al máximo de la entrada (50, o 1000 a granel)", () => {
    expect(assignToCatalog({ ...uncat, quantity: 80 }, CAT()).quantity).toBe(50);
    expect(assignToCatalog({ ...uncat, quantity: 80 }, CAT({ bulk: true })).quantity).toBe(80);
  });
  it("aceptar como personalizado deja de estar pendiente y conserva lo escrito", () => {
    const out = acceptCustom(uncat, { name: "Mi escultura", unitVolume: "0.3", dimensions: null, fragile: true, boxable: false });
    expect(needsReview(out)).toBe(false);
    expect(out).toMatchObject({ catalogKey: null, name: "Mi escultura", unitVolume: "0.3", fragile: true });
  });
});

describe("cantidades", () => {
  const [chairs] = proposalFromAnalysis(analysis([det({ approximate: true, quantity: 90 })]), uid);
  it("corregir una cantidad aproximada la hace exacta; la misma cantidad no cambia nada", () => {
    expect(withQuantity(chairs!, 70)).toMatchObject({ quantity: 70, approximate: false });
    expect(withQuantity(chairs!, 90)).toBe(chairs);
  });
});

describe("toImportItems: sin volúmenes, el backend los calcula", () => {
  it("catálogo, sin catalogar y personalizado", () => {
    const entries = proposalFromAnalysis(analysis([det({ approximate: true, quantity: 90, catalog_key: "libros_estanteria" }), UNCAT]), uid);
    const custom = acceptCustom(entries[1]!, { name: "Mi escultura", unitVolume: null, dimensions: { width_cm: "10", depth_cm: "10", height_cm: "10" }, fragile: true, boxable: true });
    const body = toImportItems([entries[0]!, entries[1]!, custom]);
    expect(body[0]).toEqual({
      catalog_key: "libros_estanteria", name: "Sillas del comedor", quantity: 90, approximate: true, fragile: false,
      notes: "", category: "mueble", boxable: false,
    });
    expect(body[1]).toMatchObject({ catalog_key: null, approximate: false, dimensions_cm: { width_cm: "25", depth_cm: "25", height_cm: "40" } });
    expect(body[2]).toMatchObject({ catalog_key: null, name: "Mi escultura", fragile: true, boxable: true, dimensions_cm: { width_cm: "10", depth_cm: "10", height_cm: "10" } });
    for (const item of body) expect(Object.keys(item)).not.toContain("unit_volume_m3");
  });
  it("el nombre y los textos del modelo viajan tal cual (texto)", () => {
    const [e] = proposalFromAnalysis(analysis([UNCAT]), uid);
    expect(toImportItems([e!])[0]?.name).toBe("Escultura <b>rara</b>");
  });
});

describe("customPatches", () => {
  const entries = proposalFromAnalysis(analysis([det(), UNCAT, UNCAT]), uid);
  it("una resolución por objeto aceptado, con su índice, y volumen O medidas", () => {
    const a = acceptCustom(entries[1]!, { name: "A", unitVolume: "0.3", dimensions: null, fragile: false, boxable: false });
    const b = acceptCustom(entries[2]!, { name: "B", unitVolume: null, dimensions: { width_cm: "5", depth_cm: "5", height_cm: "5" }, fragile: true, boxable: true });
    const patches = customPatches([entries[0]!, a, b]);
    expect(patches.map((p) => p.index)).toEqual([1, 2]);
    expect(patches[0]?.body).toEqual({ action: "accept_custom", name: "A", fragile: false, boxable: false, unit_volume_m3: "0.3" });
    expect(patches[1]?.body).toEqual({ action: "accept_custom", name: "B", fragile: true, boxable: true, dimensions_cm: { width_cm: "5", depth_cm: "5", height_cm: "5" } });
  });
  it("sin personalizados no hay parches", () => {
    expect(customPatches(entries)).toEqual([]);
  });
});
