import { describe, expect, it } from "vitest";

import { buildCsp, generateNonce, HSTS_HEADER, SECURITY_HEADERS, securityHeaders } from "./csp";

const directives = (csp: string) =>
  Object.fromEntries(
    csp.split(";").map((d) => {
      const [name, ...values] = d.trim().split(/\s+/);
      return [name, values];
    }),
  );

describe("buildCsp en producción (RN-10)", () => {
  const csp = buildCsp({ nonce: "abc123", dev: false });
  const d = directives(csp);

  it("scripts solo propios y con nonce, sin unsafe-inline ni unsafe-eval", () => {
    expect(d["script-src"]).toEqual(["'self'", "'nonce-abc123'"]);
    expect(csp).not.toContain("unsafe-inline");
    expect(csp).not.toContain("unsafe-eval");
  });

  it("conexiones solo al mismo origen, imágenes propias y blob:", () => {
    expect(d["connect-src"]).toEqual(["'self'"]);
    expect(d["img-src"]).toEqual(["'self'", "blob:"]);
    expect(d["default-src"]).toEqual(["'self'"]);
  });

  it("sin objetos, sin <base> ajeno, formularios al mismo origen y sin ser enmarcada", () => {
    expect(d["object-src"]).toEqual(["'none'"]);
    expect(d["base-uri"]).toEqual(["'self'"]);
    expect(d["form-action"]).toEqual(["'self'"]);
    expect(d["frame-ancestors"]).toEqual(["'none'"]);
  });

  it("no usa wildcards ni orígenes externos", () => {
    expect(csp).not.toMatch(/\*|https?:\/\//);
  });

  it("no incluye upgrade-insecure-requests (rompería http://localhost del pro local)", () => {
    expect(csp).not.toContain("upgrade-insecure-requests");
  });
});

describe("buildCsp en desarrollo (se relaja solo lo que exige el servidor de desarrollo)", () => {
  const csp = buildCsp({ nonce: "abc123", dev: true });
  const d = directives(csp);
  it("permite eval (React en dev) y el websocket de recarga, y nada más", () => {
    expect(d["script-src"]).toContain("'unsafe-eval'");
    expect(d["connect-src"]).toEqual(["'self'", "ws:", "wss:"]);
    expect(d["frame-ancestors"]).toEqual(["'none'"]);
    expect(csp).not.toContain("'unsafe-inline'");
  });
});

describe("generateNonce", () => {
  it("es aleatorio, base64 y de al menos 128 bits", () => {
    const nonces = new Set(Array.from({ length: 50 }, () => generateNonce()));
    expect(nonces.size).toBe(50);
    for (const n of nonces) expect(n).toMatch(/^[A-Za-z0-9+/]{22,}={0,2}$/);
  });
});

describe("cabeceras de seguridad estáticas", () => {
  const byName = Object.fromEntries(SECURITY_HEADERS.map((h) => [h.key, h.value]));
  it("nosniff, referrer, permissions-policy restrictiva y anti-framing", () => {
    expect(byName["X-Content-Type-Options"]).toBe("nosniff");
    expect(byName["Referrer-Policy"]).toBe("no-referrer");
    expect(byName["X-Frame-Options"]).toBe("DENY");
    for (const feature of ["camera=()", "microphone=()", "geolocation=()", "payment=()", "usb=()"]) {
      expect(byName["Permissions-Policy"]).toContain(feature);
    }
    expect(byName["Cross-Origin-Opener-Policy"]).toBe("same-origin");
  });
});

describe("buildCsp en la pantalla de registro (spec 03c §9)", () => {
  const d = directives(buildCsp({ nonce: "abc123", dev: false, captcha: true }));
  const ORIGIN = "https://challenges.cloudflare.com";

  it("permite solo el origen de Turnstile en script, frame y conexión", () => {
    expect(d["script-src"]).toEqual(["'self'", "'nonce-abc123'", ORIGIN]);
    expect(d["frame-src"]).toEqual([ORIGIN]);
    expect(d["connect-src"]).toEqual(["'self'", ORIGIN]);
  });

  it("sigue sin unsafe-inline, unsafe-eval ni comodines", () => {
    const csp = buildCsp({ nonce: "abc123", dev: false, captcha: true });
    expect(csp).not.toMatch(/unsafe-inline|unsafe-eval|\*/);
    expect(d["frame-ancestors"]).toEqual(["'none'"]);
  });

  it("sin captcha (resto de pantallas) no hay ningún origen externo ni frame-src", () => {
    const other = buildCsp({ nonce: "abc123", dev: false });
    expect(other).not.toContain("cloudflare");
    expect(directives(other)["frame-src"]).toBeUndefined();
  });
});

describe("buildCsp en la pantalla del presupuesto (spec 11b §5)", () => {
  it("permite solo el origen de Google en frame-src, sin tocar script ni conexión", () => {
    const csp = buildCsp({ nonce: "abc123", dev: false, providersMap: true });
    const d = directives(csp);
    expect(d["frame-src"]).toEqual(["https://www.google.com"]);
    expect(d["script-src"]).toEqual(["'self'", "'nonce-abc123'"]);
    expect(d["connect-src"]).toEqual(["'self'"]);
    expect(csp).not.toMatch(/unsafe-inline|unsafe-eval|\*/);
  });

  it("sin providersMap no hay frame-src", () => {
    expect(directives(buildCsp({ nonce: "abc123", dev: false }))["frame-src"]).toBeUndefined();
  });
});

describe("HSTS (spec 05b RN-14, CA-21)", () => {
  it("la cabecera es max-age de un año con includeSubDomains", () => {
    expect(HSTS_HEADER).toEqual({
      key: "Strict-Transport-Security",
      value: "max-age=31536000; includeSubDomains",
    });
  });

  it("producción la envía junto al resto de cabeceras de seguridad", () => {
    const headers = securityHeaders(true);
    expect(headers).toContainEqual(HSTS_HEADER);
    for (const h of SECURITY_HEADERS) expect(headers).toContainEqual(h);
  });

  it("el servidor de desarrollo no la envía (no se fija HSTS sobre un túnel de pruebas)", () => {
    const keys = securityHeaders(false).map((h) => h.key);
    expect(keys).not.toContain("Strict-Transport-Security");
    expect(keys.length).toBe(SECURITY_HEADERS.length);
  });

  it("las cabeceras estáticas base no la incluyen: solo se añade en producción", () => {
    expect(SECURITY_HEADERS.map((h) => h.key)).not.toContain("Strict-Transport-Security");
  });
});
