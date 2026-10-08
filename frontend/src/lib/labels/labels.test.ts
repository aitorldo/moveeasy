import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";
import { FILENAMES, LAYOUT_OPTIONS, labelsErrorMessage, saveBlob } from "./labels";

describe("labelsErrorMessage", () => {
  it("429 con Retry-After da el tiempo de espera (singular y plural)", () => {
    expect(labelsErrorMessage(new ApiError(429, "RATE_LIMITED", undefined, 1))).toMatch(/Espera 1 segundo y/);
    expect(labelsErrorMessage(new ApiError(429, "RATE_LIMITED", undefined, 30))).toMatch(/Espera 30 segundos y/);
  });

  it("429 sin Retry-After pide esperar un momento", () => {
    expect(labelsErrorMessage(new ApiError(429, "RATE_LIMITED"))).toMatch(/Espera un momento/);
  });

  it("los errores de negocio usan su mensaje y nunca el texto del servidor", () => {
    expect(labelsErrorMessage(new ApiError(422, "NO_BOXES_MATCH"))).toBe("No hay cajas que etiquetar con ese filtro.");
    expect(labelsErrorMessage(new ApiError(422, "TOO_MANY_BOXES"))).toMatch(/Elige una habitación/);
    expect(labelsErrorMessage(new ApiError(500, "LABEL_RENDER_FAILED"))).toMatch(/No se pudieron generar/);
    expect(labelsErrorMessage(new ApiError(418, "ALGO_RARO"))).toMatch(/Algo ha ido mal/);
  });

  it("un error que no es de la API se trata como fallo de conexión", () => {
    expect(labelsErrorMessage(new TypeError("x"))).toMatch(/No se puede conectar/);
  });
});

describe("constantes", () => {
  it("cada formato tiene un nombre de fichero fijo en [a-z0-9-]", () => {
    expect(LAYOUT_OPTIONS.map((o) => o.value)).toEqual(["sheet_a4", "single_a6"]);
    for (const name of Object.values(FILENAMES)) expect(name).toMatch(/^moveeasy-etiquetas-[a-z0-9-]+\.pdf$/);
  });
});

describe("saveBlob", () => {
  afterEach(() => vi.restoreAllMocks());

  it("crea un enlace blob: temporal con `download`, lo pulsa y lo libera", () => {
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    vi.useFakeTimers();
    expect(saveBlob(new Blob(["%PDF"]), "a.pdf")).toBe(true);
    expect(click).toHaveBeenCalledTimes(1);
    expect(document.querySelector("a[download]")).toBeNull(); // no deja el enlace en el DOM
    vi.runAllTimers();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:x");
    vi.useRealTimers();
  });
});
