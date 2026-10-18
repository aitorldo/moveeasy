import { describe, expect, it } from "vitest";

import { MATERIAL_LABELS } from "./plan";
import { materialRenderFor } from "./material-image";

describe("materialRenderFor (spec 14i §3.6)", () => {
  it.each([
    ["cinta_adhesiva", "packing-tape"],
    ["plastico_burbuja", "bubble-wrap"],
    ["cantonera", "corner-guard"],
    ["etiqueta", "moving-label"],
  ])("%s → %s", (material, render) => {
    expect(materialRenderFor(material)).toBe(render);
  });

  it("los materiales reales sin render devuelven null (icono de respaldo)", () => {
    for (const material of ["rotulador", "papel_embalar", "film_estirable", "manta_proteccion"]) {
      expect(Object.keys(MATERIAL_LABELS)).toContain(material);
      expect(materialRenderFor(material)).toBeNull();
    }
  });

  it("un material desconocido, vacío o heredado de Object devuelve null", () => {
    for (const material of ["cuerda", "", "constructor", "__proto__", "toString"]) expect(materialRenderFor(material)).toBeNull();
  });

  it("todo material real o tiene render o es uno de los cuatro sin él", () => {
    const withoutRender = Object.keys(MATERIAL_LABELS).filter((m) => materialRenderFor(m) === null);
    expect(withoutRender.sort()).toEqual(["film_estirable", "manta_proteccion", "papel_embalar", "rotulador"]);
  });
});
