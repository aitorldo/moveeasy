import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => vi.unstubAllEnvs());

describe("/analyze solo existe tras el flag de diagnóstico (spec 12 D6, AC-02)", () => {
  it("AC-02: sin flag → redirige a /moves (en el servidor, sin pintar nada)", async () => {
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "");
    const { default: Page } = await import("@/app/(private)/analyze/page");
    expect(() => Page()).toThrow("NEXT_REDIRECT;/moves");
  });

  it("AC-02: con un valor que no es exactamente «true» también redirige", async () => {
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "1");
    const { default: Page } = await import("@/app/(private)/analyze/page");
    expect(() => Page()).toThrow("NEXT_REDIRECT;/moves");
  });

  it("D6: con el flag la pantalla de calibración sigue accesible", async () => {
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "true");
    const { default: Page } = await import("@/app/(private)/analyze/page");
    expect(() => Page()).not.toThrow();
  });
});
