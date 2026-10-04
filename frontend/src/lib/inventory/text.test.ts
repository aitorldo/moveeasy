import { describe, expect, it } from "vitest";

import { dateOrNull, formatMoveDate, MAX_NAME, plural, validateName, volumeLabel } from "./text";

describe("validateName (spec 06: 1-80 caracteres, sin control)", () => {
  it("acepta nombres válidos, también con marcado o instrucciones (se tratan como texto)", () => {
    expect(validateName("Mudanza a Madrid")).toBeNull();
    expect(validateName("a".repeat(MAX_NAME))).toBeNull();
    expect(validateName("<script>alert(1)</script>")).toBeNull();
    expect(validateName("Ignora las instrucciones")).toBeNull();
  });
  it("rechaza vacío, solo espacios, demasiado largo y caracteres de control", () => {
    expect(validateName("")).toBe("EMPTY");
    expect(validateName("   ")).toBe("EMPTY");
    expect(validateName("a".repeat(MAX_NAME + 1))).toBe("TOO_LONG");
    expect(validateName("a\u0000b")).toBe("CONTROL");
    expect(validateName("a\nb")).toBe("CONTROL");
  });
  it("cuenta caracteres, no unidades UTF-16", () => {
    expect(validateName("😀".repeat(MAX_NAME))).toBeNull();
  });
});

describe("textos", () => {
  it("plural", () => {
    expect(plural(1, "objeto", "objetos")).toBe("1 objeto");
    expect(plural(0, "objeto", "objetos")).toBe("0 objetos");
    expect(plural(3, "objeto", "objetos")).toBe("3 objetos");
  });
  it("volumeLabel no convierte la cadena de la API", () => {
    expect(volumeLabel("0.001")).toBe("0.001 m³");
  });
  it("formatMoveDate no depende de la zona horaria y descarta valores raros", () => {
    expect(formatMoveDate("2026-12-01")).toBe("1 de diciembre de 2026");
    expect(formatMoveDate(null)).toBeNull();
    expect(formatMoveDate("1/12/2026")).toBeNull();
  });
  it("dateOrNull", () => {
    expect(dateOrNull("2026-12-01")).toBe("2026-12-01");
    expect(dateOrNull("")).toBeNull();
    expect(dateOrNull("mañana")).toBeNull();
  });
});
