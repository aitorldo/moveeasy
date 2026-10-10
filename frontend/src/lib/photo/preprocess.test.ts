import { describe, expect, it } from "vitest";

import { ACCEPT_ATTRIBUTE, JPEG_QUALITY, numberFromEnv, MAX_INPUT_BYTES, MIN_LONG_SIDE_PX, TARGET_LONG_SIDE_PX, UPLOAD_FILE_NAME } from "./config";
import { checkInput, computeTargetSize, formatBytes, isSmallPhoto } from "./preprocess";

describe("parámetros (spec 10 §4)", () => {
  it("valores iniciales, solo del cliente", () => {
    expect([TARGET_LONG_SIDE_PX, JPEG_QUALITY, MIN_LONG_SIDE_PX, MAX_INPUT_BYTES]).toEqual([1600, 0.8, 640, 30 * 1024 * 1024]);
    expect(ACCEPT_ATTRIBUTE).toBe("image/jpeg,image/png,image/webp");
    expect(UPLOAD_FILE_NAME).toBe("foto.jpg");
  });
});

describe("computeTargetSize (casos 9.2 y 9.3)", () => {
  it.each([
    [4000, 3000, 1600, 1200],
    [3000, 4000, 1200, 1600],
    [1000, 800, 1000, 800], // no se amplía
    [1600, 1200, 1600, 1200], // justo en el objetivo
    [1, 4000, 1, 1600 ], // ancho >= 1
    [4000, 1, 1600, 1],
    [3000, 3000, 1600, 1600], // cuadrada
    [10000, 1000, 1600, 160], // panorámica extrema 10:1
  ])("%i×%i -> %i×%i", (w, h, ew, eh) => {
    expect(computeTargetSize(w, h)).toEqual({ width: ew, height: eh });
  });

  it("nunca devuelve dimensiones menores que 1 ni no enteras", () => {
    const size = computeTargetSize(100000, 7);
    expect(size.height).toBeGreaterThanOrEqual(1);
    expect(Number.isInteger(size.width) && Number.isInteger(size.height)).toBe(true);
  });

  it("usa el objetivo indicado (para la calibración)", () => {
    expect(computeTargetSize(4000, 3000, 1280)).toEqual({ width: 1280, height: 960 });
    expect(computeTargetSize(4000, 3000, 2048)).toEqual({ width: 2048, height: 1536 });
  });

  it("dimensiones inválidas lanzan", () => {
    expect(() => computeTargetSize(0, 100)).toThrow(RangeError);
    expect(() => computeTargetSize(100, -1)).toThrow(RangeError);
    expect(() => computeTargetSize(Number.NaN, 100)).toThrow(RangeError);
  });
});

describe("isSmallPhoto (caso 9.4)", () => {
  it("avisa por debajo de 640 px de lado largo y no en el límite", () => {
    expect(isSmallPhoto({ width: 639, height: 400 })).toBe(true);
    expect(isSmallPhoto({ width: 400, height: 639 })).toBe(true);
    expect(isSmallPhoto({ width: 640, height: 100 })).toBe(false);
  });
});

describe("checkInput (caso 9.8)", () => {
  const f = (name: string, type: string, size = 1000) => ({ name, type, size });

  it.each([
    ["a.jpg", "image/jpeg"],
    ["a.JPEG", "image/jpeg"],
    ["a.png", "image/png"],
    ["a.webp", "image/webp"],
    ["a.jpg", "IMAGE/JPEG"],
  ])("acepta %s (%s)", (name, type) => expect(checkInput(f(name, type))).toBeNull());

  it("rechaza HEIC, GIF y otros tipos", () => {
    expect(checkInput(f("a.heic", "image/heic"))).toBe("BAD_TYPE");
    expect(checkInput(f("a.gif", "image/gif"))).toBe("BAD_TYPE");
    expect(checkInput(f("a.pdf", "application/pdf"))).toBe("BAD_TYPE");
  });

  it("sin MIME decide la extensión", () => {
    expect(checkInput(f("a.jpg", ""))).toBeNull();
    expect(checkInput(f("a.heic", ""))).toBe("BAD_TYPE");
    expect(checkInput(f("sin-extension", ""))).toBe("BAD_TYPE");
  });

  it("vacío y demasiado grande, antes de decodificar", () => {
    expect(checkInput(f("a.jpg", "image/jpeg", 0))).toBe("EMPTY");
    expect(checkInput(f("a.jpg", "image/jpeg", MAX_INPUT_BYTES))).toBeNull();
    expect(checkInput(f("a.jpg", "image/jpeg", MAX_INPUT_BYTES + 1))).toBe("TOO_LARGE_INPUT");
  });

  it("un MIME permitido con extensión engañosa pasa: el servidor es la autoridad", () => {
    expect(checkInput(f("virus.exe", "image/png"))).toBeNull();
  });
});

describe("formatBytes", () => {
  it("MB con coma decimal y KB", () => {
    expect(formatBytes(1_258_291)).toBe("1,2 MB");
    expect(formatBytes(350 * 1024)).toBe("350 KB");
    expect(formatBytes(10)).toBe("1 KB");
  });
});

describe("numberFromEnv (solo calibración)", () => {
  it("usa el valor por defecto si falta, está vacío o no es válido", () => {
    expect(numberFromEnv(undefined, 1600, 320, 8192)).toBe(1600);
    expect(numberFromEnv("", 1600, 320, 8192)).toBe(1600);
    expect(numberFromEnv("  ", 1600, 320, 8192)).toBe(1600);
    expect(numberFromEnv("mucho", 1600, 320, 8192)).toBe(1600);
    expect(numberFromEnv("100", 1600, 320, 8192)).toBe(1600); // por debajo del mínimo
    expect(numberFromEnv("99999", 1600, 320, 8192)).toBe(1600); // por encima del máximo
  });

  it("acepta un valor en rango (1280, 2048, 0,7)", () => {
    expect(numberFromEnv("1280", 1600, 320, 8192)).toBe(1280);
    expect(numberFromEnv("2048", 1600, 320, 8192)).toBe(2048);
    expect(numberFromEnv("0.7", 0.8, 0.3, 1)).toBe(0.7);
  });
});
