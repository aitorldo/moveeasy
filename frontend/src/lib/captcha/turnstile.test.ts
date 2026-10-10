/** Cargador de Turnstile (spec 03c §9, AC-09). jsdom no ejecuta scripts: se simula la carga. */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { loadTurnstile, resetTurnstileLoaderForTests, TURNSTILE_SCRIPT_URL } from "./turnstile";

const fakeApi = { render: vi.fn(), reset: vi.fn(), remove: vi.fn() };

function scripts() {
  return Array.from(document.querySelectorAll<HTMLScriptElement>("script")).filter((s) => s.src.includes("turnstile"));
}
function script(): HTMLScriptElement {
  const [first] = scripts();
  if (!first) throw new Error("no hay script de turnstile");
  return first;
}

beforeEach(() => resetTurnstileLoaderForTests());
afterEach(() => {
  resetTurnstileLoaderForTests();
  vi.useRealTimers();
});

describe("loadTurnstile", () => {
  it("usa la URL oficial exacta, con renderizado explícito, y una sola vez", async () => {
    expect(TURNSTILE_SCRIPT_URL).toBe("https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit");
    const first = loadTurnstile();
    const second = loadTurnstile();
    expect(second).toBe(first);
    expect(scripts()).toHaveLength(1);
    expect(script().src).toBe(TURNSTILE_SCRIPT_URL);
    window.turnstile = fakeApi;
    script().dispatchEvent(new Event("load"));
    await expect(first).resolves.toBe(fakeApi);
  });

  it("si ya está cargado no vuelve a pedir el script", async () => {
    window.turnstile = fakeApi;
    await expect(loadTurnstile()).resolves.toBe(fakeApi);
    expect(scripts()).toHaveLength(0);
  });

  it("rechaza si el script no carga (bloqueador, red) y permite reintentar", async () => {
    const failed = loadTurnstile();
    script().dispatchEvent(new Event("error"));
    await expect(failed).rejects.toThrow();
    expect(scripts()).toHaveLength(0);
    const retry = loadTurnstile();
    expect(scripts()).toHaveLength(1);
    window.turnstile = fakeApi;
    script().dispatchEvent(new Event("load"));
    await expect(retry).resolves.toBe(fakeApi);
  });

  it("rechaza si tarda demasiado", async () => {
    vi.useFakeTimers();
    const slow = loadTurnstile(1000);
    const assertion = expect(slow).rejects.toThrow();
    await vi.advanceTimersByTimeAsync(1001);
    await assertion;
  });

  it("rechaza si el script carga pero no expone el API", async () => {
    const odd = loadTurnstile();
    script().dispatchEvent(new Event("load"));
    await expect(odd).rejects.toThrow();
  });
});
