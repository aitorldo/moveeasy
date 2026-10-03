import { describe, expect, it, vi } from "vitest";

import { browserLocks, createRefresher, REFRESH_LOCK_NAME, type LockManagerLike, type RefreshResult } from "./refresher";

/** LockManager falso compartido entre "pestañas": exclusivo y en orden de llegada. */
class FakeLocks implements LockManagerLike {
  private tail: Promise<unknown> = Promise.resolve();
  requested: string[] = [];
  async request<T>(name: string, callback: () => Promise<T>): Promise<T> {
    this.requested.push(name);
    const run = this.tail.then(callback, callback);
    this.tail = run.catch(() => undefined);
    return run;
  }
}

/**
 * Servidor falso con la semántica ESTRICTA del backend (spec 03, RN-5/RN-18): una cookie ya usada
 * revoca la familia. La cookie del navegador es compartida por todas las pestañas.
 */
class FakeServer {
  cookie = "c0";
  used = new Set<string>();
  revoked = false;
  calls: string[] = [];
  inFlight = 0;
  maxInFlight = 0;
  private n = 0;

  doRefresh = async (): Promise<RefreshResult> => {
    const sent = this.cookie; // el navegador adjunta la cookie al crear la petición
    this.calls.push(sent);
    this.inFlight++;
    this.maxInFlight = Math.max(this.maxInFlight, this.inFlight);
    await new Promise((resolve) => setTimeout(resolve, 5));
    this.inFlight--;
    if (this.revoked || this.used.has(sent)) {
      this.revoked = true; // reutilización: se revoca toda la familia
      throw new Error("401");
    }
    this.used.add(sent);
    this.cookie = `c${++this.n}`; // Set-Cookie con la cookie rotada
    return { accessToken: `access-${this.n}`, expiresIn: 900 };
  };
}

describe("single-flight por pestaña", () => {
  it("test_refresh_single_flight_shares_one_request", async () => {
    const doRefresh = vi.fn(async () => ({ accessToken: "a", expiresIn: 900 }));
    const refresher = createRefresher({ doRefresh, locks: null });
    const results = await Promise.all([refresher.refresh(), refresher.refresh(), refresher.refresh()]);
    expect(doRefresh).toHaveBeenCalledTimes(1);
    expect(results.every((r) => r.accessToken === "a")).toBe(true);
  });

  it("tras terminar, una nueva llamada hace un refresh nuevo", async () => {
    const doRefresh = vi.fn(async () => ({ accessToken: "a", expiresIn: 900 }));
    const refresher = createRefresher({ doRefresh, locks: null });
    await refresher.refresh();
    await refresher.refresh();
    expect(doRefresh).toHaveBeenCalledTimes(2);
  });

  it("un fallo llega a todos los que esperaban y no se cachea", async () => {
    const doRefresh = vi
      .fn<() => Promise<RefreshResult>>()
      .mockRejectedValueOnce(new Error("401"))
      .mockResolvedValueOnce({ accessToken: "b", expiresIn: 900 });
    const refresher = createRefresher({ doRefresh, locks: null });
    const settled = await Promise.allSettled([refresher.refresh(), refresher.refresh()]);
    expect(settled.map((s) => s.status)).toEqual(["rejected", "rejected"]);
    expect(doRefresh).toHaveBeenCalledTimes(1);
    await expect(refresher.refresh()).resolves.toMatchObject({ accessToken: "b" });
  });
});

describe("serializado entre pestañas con navigator.locks", () => {
  it("test_refresh_serialized_across_tabs_with_locks: dos pestañas a la vez no reutilizan la cookie", async () => {
    const server = new FakeServer();
    const locks = new FakeLocks();
    const tabA = createRefresher({ doRefresh: server.doRefresh, locks });
    const tabB = createRefresher({ doRefresh: server.doRefresh, locks });

    const [a, b] = await Promise.all([tabA.refresh(), tabB.refresh()]);

    expect(a.accessToken).not.toBe(b.accessToken); // dos refresh secuenciales, ambos válidos
    expect(server.revoked).toBe(false);
    expect(server.maxInFlight).toBe(1); // nunca dos en vuelo a la vez
    expect(new Set(server.calls).size).toBe(server.calls.length); // ninguna cookie repetida
    expect(locks.requested).toEqual([REFRESH_LOCK_NAME, REFRESH_LOCK_NAME]);
  });

  it("varias pestañas y varias llamadas por pestaña: una petición por pestaña, en cola", async () => {
    const server = new FakeServer();
    const locks = new FakeLocks();
    const tabs = [1, 2, 3].map(() => createRefresher({ doRefresh: server.doRefresh, locks }));
    await Promise.all(tabs.flatMap((t) => [t.refresh(), t.refresh()]));
    expect(server.calls).toHaveLength(3); // single-flight dentro de cada pestaña
    expect(server.revoked).toBe(false);
  });

  it("CONTROL: sin locks, dos pestañas simultáneas reutilizan la cookie y se cierra la sesión", async () => {
    const server = new FakeServer();
    const tabA = createRefresher({ doRefresh: server.doRefresh, locks: null });
    const tabB = createRefresher({ doRefresh: server.doRefresh, locks: null });
    const settled = await Promise.allSettled([tabA.refresh(), tabB.refresh()]);
    expect(settled.map((s) => s.status).sort()).toEqual(["fulfilled", "rejected"]);
    expect(server.revoked).toBe(true); // por eso existen los locks (RN-18)
  });

  it("si el gestor de locks falla, sigue con el refresh de la pestaña (degradación documentada)", async () => {
    const broken: LockManagerLike = {
      request: () => Promise.reject(new TypeError("locks no disponibles")),
    };
    const doRefresh = vi.fn(async () => ({ accessToken: "a", expiresIn: 900 }));
    const refresher = createRefresher({ doRefresh, locks: broken });
    await expect(refresher.refresh()).resolves.toMatchObject({ accessToken: "a" });
    expect(doRefresh).toHaveBeenCalledTimes(1);
  });

  it("un error del propio refresh dentro del lock NO se reintenta sin lock", async () => {
    const doRefresh = vi.fn(async () => {
      throw new Error("401");
    });
    const refresher = createRefresher({ doRefresh, locks: new FakeLocks() });
    await expect(refresher.refresh()).rejects.toThrow("401");
    expect(doRefresh).toHaveBeenCalledTimes(1);
  });
});

describe("browserLocks", () => {
  it("adapta navigator.locks en modo exclusivo", async () => {
    const request = vi.fn(async (_name: string, _opts: unknown, cb: () => Promise<unknown>) => cb());
    vi.stubGlobal("navigator", { locks: { request } });
    const locks = browserLocks();
    expect(await locks?.request("x", async () => 7)).toBe(7);
    expect(request).toHaveBeenCalledWith("x", { mode: "exclusive" }, expect.any(Function));
    vi.unstubAllGlobals();
  });

  it("devuelve null si el navegador no tiene locks (limitación documentada)", () => {
    vi.stubGlobal("navigator", {});
    expect(browserLocks()).toBeNull();
    vi.unstubAllGlobals();
  });
});
