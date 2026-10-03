import { describe, expect, it } from "vitest";

import { MAX_IMAGE_BYTES, validateImageSelection } from "./files";

const file = (name: string, type: string, size = 1000) => {
  const f = new File([new Uint8Array(Math.min(size, 10))], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
};

describe("validateImageSelection (spec 01: JPEG/PNG/WEBP, máx. 10 MB, una foto por análisis)", () => {
  it("el límite coincide con el del backend (10 MB)", () => {
    expect(MAX_IMAGE_BYTES).toBe(10 * 1024 * 1024);
  });

  it.each([
    ["foto.jpg", "image/jpeg"],
    ["foto.jpeg", "image/jpeg"],
    ["foto.png", "image/png"],
    ["foto.webp", "image/webp"],
  ])("acepta %s (%s)", (name, type) => {
    expect(validateImageSelection([file(name, type)])).toBeNull();
  });

  it("acepta exactamente 10 MB y rechaza un byte más", () => {
    expect(validateImageSelection([file("a.jpg", "image/jpeg", MAX_IMAGE_BYTES)])).toBeNull();
    expect(validateImageSelection([file("a.jpg", "image/jpeg", MAX_IMAGE_BYTES + 1)])).toBe("TOO_LARGE");
  });

  it("test_file_validation_rejects_type_size_and_count", () => {
    expect(validateImageSelection([])).toBe("NO_FILE");
    expect(validateImageSelection([file("a.jpg", "image/jpeg"), file("b.jpg", "image/jpeg")])).toBe("TOO_MANY");
    expect(validateImageSelection([file("a.heic", "image/heic")])).toBe("BAD_TYPE");
    expect(validateImageSelection([file("a.gif", "image/gif")])).toBe("BAD_TYPE");
    expect(validateImageSelection([file("a.pdf", "application/pdf")])).toBe("BAD_TYPE");
    expect(validateImageSelection([file("a.jpg", "image/jpeg", MAX_IMAGE_BYTES + 5)])).toBe("TOO_LARGE");
    expect(validateImageSelection([file("a.jpg", "image/jpeg", 0)])).toBe("EMPTY");
  });

  it("sin MIME (algunos navegadores) se decide por la extensión", () => {
    expect(validateImageSelection([file("a.jpg", "")])).toBeNull();
    expect(validateImageSelection([file("a.heic", "")])).toBe("BAD_TYPE");
    expect(validateImageSelection([file("sin-extension", "")])).toBe("BAD_TYPE");
  });

  it("un MIME permitido con extensión engañosa pasa (el servidor es la autoridad, spec 04 §10)", () => {
    expect(validateImageSelection([file("virus.exe", "image/png")])).toBeNull();
  });
});
