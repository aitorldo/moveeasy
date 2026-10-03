import { describe, expect, it } from "vitest";

import { decodeJwtClaims, maskToken } from "./token";

const b64 = (o: unknown) => btoa(JSON.stringify(o)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const jwt = (payload: unknown) => `${b64({ alg: "HS256" })}.${b64(payload)}.firma`;

describe("decodeJwtClaims", () => {
  it("devuelve solo sub y exp (sin verificar: es solo para mostrar)", () => {
    expect(decodeJwtClaims(jwt({ sub: "u1", exp: 123, iss: "x", aud: "y", type: "access" }))).toEqual({
      sub: "u1",
      exp: 123,
    });
  });

  it.each(["", "abc", "a.b", "a.%%%.c", `x.${b64([1])}.z`, `x.${b64("texto")}.z`])(
    "%j -> null",
    (token) => {
      expect(decodeJwtClaims(token)).toBeNull();
    },
  );

  it("ignora claims con tipo equivocado", () => {
    expect(decodeJwtClaims(jwt({ sub: 5, exp: "mañana" }))).toEqual({});
  });
});

describe("maskToken", () => {
  it("nunca devuelve el token completo", () => {
    const token = jwt({ sub: "u1", exp: 1 });
    const masked = maskToken(token);
    expect(masked).not.toBe(token);
    expect(masked.length).toBeLessThan(20);
    expect(masked).toContain("…");
  });
  it("un token corto se oculta entero", () => {
    expect(maskToken("abc")).toBe("…");
  });
});
