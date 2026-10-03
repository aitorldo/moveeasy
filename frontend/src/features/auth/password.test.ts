import { describe, expect, it } from "vitest";

import { validateEmail, validatePassword } from "./password";

describe("validatePassword (política de la spec 03, RN-1: 12-128 caracteres, sin composición)", () => {
  it("acepta 12 y 128 caracteres, sin reglas de composición", () => {
    expect(validatePassword("abcdefghijkl")).toBeNull();
    expect(validatePassword("a".repeat(128))).toBeNull();
  });

  it("cuenta caracteres, no unidades UTF-16 (un emoji es 1)", () => {
    expect(validatePassword("😀".repeat(12))).toBeNull();
    expect(validatePassword("😀".repeat(11))).toBe("TOO_SHORT");
    expect(validatePassword("😀".repeat(129))).toBe("TOO_LONG");
  });

  it.each([
    ["corta-11-ch", "TOO_SHORT"],
    ["a".repeat(129), "TOO_LONG"],
    [" ".repeat(20), "BLANK"],
    ["\t\n ".repeat(6), "BLANK"],
    ["", "BLANK"],
  ])("%j -> %s", (value, reason) => {
    expect(validatePassword(value)).toBe(reason);
  });
});

describe("validateEmail (la autoridad es el servidor; esto solo evita peticiones evidentemente inválidas)", () => {
  it.each(["ana@example.com", "a.b+c@sub.example.co", "  ana@example.com  "])("acepta %j", (v) => {
    expect(validateEmail(v)).toBeNull();
  });
  it.each(["", "sin-arroba", "a@b", "a b@example.com", "@example.com", "a@", `${"x".repeat(250)}@e.co`])(
    "rechaza %j",
    (v) => {
      expect(validateEmail(v)).not.toBeNull();
    },
  );
});
