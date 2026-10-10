import { describe, expect, it } from "vitest";

import {
  DEFAULT_FORM,
  formatDataDate,
  formatEuros,
  formatKm,
  formatRange,
  formatVolume,
  fromStored,
  moveActive,
  municipalityLabel,
  parseWhole,
  resultsAnnouncement,
  searchableQuery,
  toBody,
  unavailableMaterialsText,
  validateForm,
  type FormState,
} from "./budget";

const nbsp = (s: string) => s.replace(/ /g, " ");

describe("formato es-ES (AC-12)", () => {
  it("céntimos a euros sin decimales y con separador de miles", () => {
    expect(nbsp(formatEuros(123000))).toBe("1230 €".replace("1230", "1.230").replace("1.230", "1230"));
    expect(nbsp(formatEuros(99000))).toBe("990 €");
    expect(nbsp(formatEuros(0))).toBe("0 €");
  });

  it("rangos accesibles en texto", () => {
    expect(nbsp(formatRange(90000, 120000))).toMatch(/^de 900 € a 1\.?200 €$/);
  });

  it("km, volumen y fecha", () => {
    expect(nbsp(formatKm(1250))).toMatch(/^1\.?250 km$/);
    expect(nbsp(formatVolume("21.50"))).toBe("21,5 m³");
    expect(formatVolume("x")).toBe("");
    expect(formatDataDate("2026-09-20")).toBe("20 de septiembre de 2026");
    expect(formatDataDate("2026-9-2")).toBe("");
    expect(formatDataDate("ayer")).toBe("");
  });
});

describe("parseWhole / validación (casos 5, 6, 9, 12)", () => {
  it.each([["0", 0], ["30", 30], [" 7 ", 7]])("acepta %s", (text, value) => expect(parseWhole(text, 0, 30)).toBe(value));
  it.each(["", "-1", "31", "2.5", "2,5", "abc", "1e2", "+3", " "])("rechaza %j", (text) => expect(parseWhole(text, 0, 30)).toBeNull());

  it("formulario por defecto válido", () => expect(validateForm(DEFAULT_FORM)).toEqual({}));

  it("plantas, km y ayudantes fuera de rango dan mensajes accionables", () => {
    const form: FormState = { ...DEFAULT_FORM, originFloor: "31", destinationFloor: "-1", distanceOverride: "3001", helpers: "7" };
    const errors = validateForm(form);
    expect(Object.keys(errors).sort()).toEqual(["destinationFloor", "distanceOverride", "helpers", "originFloor"]);
    expect(errors.originFloor).toMatch(/entre 0 y 30/);
    expect(errors.distanceOverride).toMatch(/entre 1 y 3000/);
    expect(errors.helpers).toMatch(/entre 0 y 6/);
  });

  it("el km vacío es válido (sin corrección) y 0 no lo es", () => {
    expect(validateForm({ ...DEFAULT_FORM, distanceOverride: "" })).toEqual({});
    expect(validateForm({ ...DEFAULT_FORM, distanceOverride: "0" }).distanceOverride).toBeDefined();
    expect(validateForm({ ...DEFAULT_FORM, distanceOverride: "1" })).toEqual({});
    expect(validateForm({ ...DEFAULT_FORM, distanceOverride: "3000" })).toEqual({});
  });
});

describe("toBody / fromStored", () => {
  it("construye el cuerpo de la API con números enteros", () => {
    const body = toBody({ ...DEFAULT_FORM, originFloor: "3", originElevator: "no", distanceOverride: "620", disassembly: true, helpers: "2", helpersPaid: true }, "28901", "08901");
    expect(body).toEqual({
      origin_municipality: "28901",
      destination_municipality: "08901",
      origin_floor: 3,
      destination_floor: 0,
      origin_elevator: "no",
      destination_elevator: "unknown",
      distance_km_override: 620,
      needs_disassembly_assembly: true,
      diy_helpers: 2,
      diy_helpers_paid: true,
    });
  });

  it("sin corrección de km envía null", () => {
    expect(toBody(DEFAULT_FORM, "28901", "08901").distance_km_override).toBeNull();
  });

  it("fromStored es la inversa y tolera un ascensor desconocido", () => {
    const stored = {
      origin_floor: 5, destination_floor: 2, origin_elevator: "no", destination_elevator: "raro",
      distance_km_override: null, needs_disassembly_assembly: true, diy_helpers: 1, diy_helpers_paid: false,
    };
    expect(fromStored(stored)).toEqual({
      originFloor: "5", destinationFloor: "2", originElevator: "no", destinationElevator: "unknown",
      distanceOverride: "", disassembly: true, helpers: "1", helpersPaid: false,
    });
  });
});

describe("combobox", () => {
  it("la consulta se recorta y debe tener entre 2 y 60 caracteres", () => {
    expect(searchableQuery("  ma ")).toBe("ma");
    expect(searchableQuery("m")).toBeNull();
    expect(searchableQuery("   ")).toBeNull();
    expect(searchableQuery("x".repeat(60))).not.toBeNull();
    expect(searchableQuery("x".repeat(61))).toBeNull();
  });

  it("las flechas dan la vuelta y sin opciones no hay activa", () => {
    expect(moveActive(-1, 3, "ArrowDown")).toBe(0);
    expect(moveActive(0, 3, "ArrowDown")).toBe(1);
    expect(moveActive(2, 3, "ArrowDown")).toBe(0);
    expect(moveActive(-1, 3, "ArrowUp")).toBe(2);
    expect(moveActive(0, 3, "ArrowUp")).toBe(2);
    expect(moveActive(2, 3, "ArrowUp")).toBe(1);
    expect(moveActive(0, 0, "ArrowDown")).toBe(-1);
  });

  it("anuncia el número de resultados", () => {
    expect(resultsAnnouncement(0, "xx")).toMatch(/No hay municipios/);
    expect(resultsAnnouncement(1, "x")).toMatch(/^1 municipio disponible/);
    expect(resultsAnnouncement(5, "x")).toMatch(/^5 municipios disponibles/);
  });

  it("etiqueta de municipio con provincia", () => {
    expect(municipalityLabel({ name: "Getafe", province_name: "Madrid" })).toBe("Getafe (Madrid)");
  });
});

describe("materiales sin precio", () => {
  it("lista legible o nada", () => {
    expect(unavailableMaterialsText([])).toBe("");
    expect(unavailableMaterialsText(["etiqueta", "rotulador"])).toBe("No incluye: etiquetas, rotuladores.");
    expect(unavailableMaterialsText(["raro"])).toBe("No incluye: raro.");
  });
});
