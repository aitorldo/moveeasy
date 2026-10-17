import { NextRequest } from "next/server";
import { describe, expect, it, vi } from "vitest";

import { config, proxy } from "./proxy";

describe("proxy (CSP por petición)", () => {
  it("pone una CSP con nonce distinto en cada petición y la pasa a Next en la petición", () => {
    const a = proxy(new NextRequest("http://localhost:3001/login"));
    const b = proxy(new NextRequest("http://localhost:3001/login"));
    const cspA = a.headers.get("content-security-policy") ?? "";
    const cspB = b.headers.get("content-security-policy") ?? "";
    expect(cspA).toMatch(/script-src 'self' 'nonce-[A-Za-z0-9+/=]+'/);
    expect(cspA).not.toBe(cspB);
    // Next recibe la CSP en las cabeceras de la petición reescritas
    expect(a.headers.get("x-middleware-override-headers")).toContain("content-security-policy");
  });

  it("el script de terceros (Turnstile) solo se permite en /register (spec 03c)", () => {
    const csp = (path: string) =>
      proxy(new NextRequest(`http://localhost:3001${path}`)).headers.get("content-security-policy") ?? "";
    expect(csp("/register")).toContain("https://challenges.cloudflare.com");
    for (const path of ["/login", "/", "/moves", "/register/otra"]) {
      expect(csp(path), path).not.toContain("cloudflare");
    }
  });

  it("en producción no relaja nada", () => {
    vi.stubEnv("NODE_ENV", "production");
    const csp = proxy(new NextRequest("http://localhost:3001/")).headers.get("content-security-policy") ?? "";
    expect(csp).not.toContain("unsafe-eval");
    vi.unstubAllEnvs();
  });

  it("test_diagnostics_is_a_real_404_when_disabled: 404 de verdad, no un 200 blando", () => {
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "");
    for (const path of ["/diagnostics", "/diagnostics/"]) {
      expect(proxy(new NextRequest(`http://localhost:3001${path}`)).status, path).toBe(404);
    }
    expect(proxy(new NextRequest("http://localhost:3001/diagnosticsx")).status).toBe(200);
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "true");
    expect(proxy(new NextRequest("http://localhost:3001/diagnostics")).status).toBe(200);
    vi.unstubAllEnvs();
  });

  it("no se aplica a la API, los estáticos, las imágenes ni el icono", () => {
    const pattern = new RegExp(`^${(config.matcher[0] as { source: string }).source}$`);
    for (const path of ["/api/v1/auth/login", "/health/ready", "/_next/static/x.js", "/icon.png", "/apple-icon.png", "/favicon.ico", "/images/brand/moveeasy-logo.svg", "/images/login-hero-full.webp"]) {
      expect(pattern.test(path), path).toBe(false);
    }
    for (const path of ["/", "/login", "/analyze"]) expect(pattern.test(path), path).toBe(true);
  });
});
