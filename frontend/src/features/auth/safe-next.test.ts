import { describe, expect, it } from "vitest";

import { safeNext } from "./safe-next";

describe("safeNext", () => {
  it.each([
    ["/", "/"],
    ["/analyze", "/analyze"],
    ["/packing?x=1", "/packing?x=1"],
    ["/account#perfil", "/account#perfil"],
  ])("acepta la ruta interna %j", (raw, expected) => {
    expect(safeNext(raw)).toBe(expected);
  });

  it("test_next_param_rejects_external_urls", () => {
    for (const raw of [
      "https://otro-sitio.com",
      "http://otro-sitio.com/x",
      "//otro-sitio.com",
      "///otro-sitio.com",
      "/\\otro-sitio.com",
      "\\\\otro-sitio.com",
      "javascript:alert(1)",
      "data:text/html,<script>1</script>",
      "otro-sitio.com",
      "analyze",
      " //otro-sitio.com",
      "/\t/otro-sitio.com",
      "/\n/otro-sitio.com",
      "/%5Cotro-sitio.com",
      "",
      "   ",
    ]) {
      expect(safeNext(raw), JSON.stringify(raw)).toBe("/");
    }
  });

  it("valores que no son una cadena -> /", () => {
    for (const raw of [null, undefined, ["/analyze"], 5, {}]) {
      expect(safeNext(raw as never)).toBe("/");
    }
  });

  it("no devuelve a /login ni /register (evita bucles)", () => {
    expect(safeNext("/login")).toBe("/");
    expect(safeNext("/login?next=/analyze")).toBe("/");
    expect(safeNext("/register")).toBe("/");
  });

  it("rechaza rutas absurdamente largas", () => {
    expect(safeNext(`/${"a".repeat(3000)}`)).toBe("/");
  });
});
