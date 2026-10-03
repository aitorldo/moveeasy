import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/errors";
import { createSessionManager, type ChannelLike } from "./session";
import type { RefreshResult } from "./refresher";

const OK: RefreshResult = { accessToken: "tok-1", expiresIn: 900 };

class FakeChannel implements ChannelLike {
  static all: FakeChannel[] = [];
  onmessage: ((event: { data: unknown }) => void) | null = null;
  sent: unknown[] = [];
  closed = false;
  constructor() {
    FakeChannel.all.push(this);
  }
  postMessage(message: unknown) {
    this.sent.push(message);
    for (const other of FakeChannel.all) {
      if (other !== this) other.onmessage?.({ data: message });
    }
  }
  close() {
    this.closed = true;
  }
}

function make(overrides: Partial<Parameters<typeof createSessionManager>[0]> = {}) {
  FakeChannel.all = [];
  const refresh = vi.fn(async () => OK);
  const login = vi.fn(async () => OK);
  const logout = vi.fn(async () => undefined);
  const manager = createSessionManager({
    refresher: { refresh },
    login,
    logout,
    channel: new FakeChannel(),
    now: () => 1_000_000,
    ...overrides,
  });
  return { manager, refresh, login, logout };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("restore (arranque de sesión)", () => {
  it("empieza en `loading` y, si el refresh va bien, queda autenticada", async () => {
    const { manager } = make();
    expect(manager.getState().status).toBe("loading");
    await manager.restore();
    expect(manager.getState().status).toBe("authenticated");
    expect(manager.getAccessToken()).toBe("tok-1");
    expect(manager.getState().expiresAt).toBe(1_000_000 + 900_000);
  });

  it("test_bootstrap_issues_one_refresh: llamadas repetidas comparten un único refresh (StrictMode)", async () => {
    const { manager, refresh } = make();
    await Promise.all([manager.restore(), manager.restore()]); // los dos efectos de StrictMode
    await manager.restore(); // y un tercero más tarde
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("refresh caducado o revocado (401): queda anónima, sin bucles", async () => {
    const refresh = vi.fn(async () => {
      throw new ApiError(401, "INVALID_REFRESH_TOKEN");
    });
    const { manager } = make({ refresher: { refresh } });
    await manager.restore();
    await manager.restore();
    expect(manager.getState().status).toBe("anonymous");
    expect(manager.getAccessToken()).toBeNull();
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("API caída en el arranque: anónima (no se queda cargando)", async () => {
    const refresh = vi.fn(async () => {
      throw new ApiError(0, "NETWORK_ERROR");
    });
    const { manager } = make({ refresher: { refresh } });
    await manager.restore();
    expect(manager.getState().status).toBe("anonymous");
  });
});

describe("login / logout", () => {
  it("login correcto deja la sesión autenticada con el token en memoria", async () => {
    const { manager, login } = make();
    await manager.login("a@example.com", "una-contraseña-larga");
    expect(login).toHaveBeenCalledWith("a@example.com", "una-contraseña-larga");
    expect(manager.getState().status).toBe("authenticated");
    expect(manager.getAccessToken()).toBe("tok-1");
  });

  it("login fallido propaga el error y no cambia el estado", async () => {
    const login = vi.fn(async () => {
      throw new ApiError(401, "INVALID_CREDENTIALS");
    });
    const { manager } = make({ login });
    await manager.restore();
    await expect(manager.login("a@example.com", "x")).rejects.toMatchObject({ code: "INVALID_CREDENTIALS" });
    expect(manager.getState().status).toBe("authenticated"); // el de antes (restore)
  });

  it("logout llama al servidor, limpia el token y avisa a las demás pestañas", async () => {
    const { manager, logout } = make();
    await manager.login("a@example.com", "x");
    await manager.logout();
    expect(logout).toHaveBeenCalledTimes(1);
    expect(manager.getAccessToken()).toBeNull();
    expect(manager.getState().status).toBe("anonymous");
    expect(FakeChannel.all[0]?.sent).toEqual([{ type: "logout" }]);
  });

  it("logout limpia la sesión local aunque el servidor no responda", async () => {
    const logout = vi.fn(async () => {
      throw new ApiError(0, "NETWORK_ERROR");
    });
    const { manager } = make({ logout });
    await manager.login("a@example.com", "x");
    await manager.logout();
    expect(manager.getState().status).toBe("anonymous");
  });

  it("endSession (p. ej. cuenta borrada) limpia y avisa sin llamar a logout", async () => {
    const { manager, logout } = make();
    await manager.login("a@example.com", "x");
    manager.endSession();
    expect(logout).not.toHaveBeenCalled();
    expect(manager.getState().status).toBe("anonymous");
    expect(FakeChannel.all[0]?.sent).toEqual([{ type: "logout" }]);
  });
});

describe("propagación entre pestañas", () => {
  it("el logout de otra pestaña deja esta anónima, sin llamar al servidor", async () => {
    const a = make();
    const bChannel = new FakeChannel();
    const b = createSessionManager({
      refresher: { refresh: vi.fn(async () => OK) },
      login: vi.fn(async () => OK),
      logout: vi.fn(async () => undefined),
      channel: bChannel,
    });
    await b.login("a@example.com", "x");
    await a.manager.login("a@example.com", "x");
    await a.manager.logout();
    expect(b.getState().status).toBe("anonymous");
    expect(b.getAccessToken()).toBeNull();
  });

  it("solo hace caso a mensajes con la forma esperada", async () => {
    const { manager } = make();
    await manager.login("a@example.com", "x");
    const channel = FakeChannel.all[0]!;
    for (const data of [null, "logout", { type: "otra" }, { type: 5 }, 42]) {
      channel.onmessage?.({ data });
    }
    expect(manager.getState().status).toBe("authenticated");
  });
});

describe("expire y refresh reactivo", () => {
  it("expire limpia el token y deja anónima (sin avisar: cada pestaña lo descubre en su 401)", async () => {
    const { manager } = make();
    await manager.login("a@example.com", "x");
    manager.expire();
    expect(manager.getState().status).toBe("anonymous");
    expect(FakeChannel.all[0]?.sent).toEqual([]);
  });

  it("refresh guarda el nuevo token y mantiene la sesión", async () => {
    const refresh = vi.fn(async () => ({ accessToken: "tok-2", expiresIn: 900 }));
    const { manager } = make({ refresher: { refresh } });
    await manager.login("a@example.com", "x");
    await manager.refresh();
    expect(manager.getAccessToken()).toBe("tok-2");
  });

  it("refresh fallido propaga el error", async () => {
    const refresh = vi.fn(async () => {
      throw new ApiError(401, "INVALID_REFRESH_TOKEN");
    });
    const { manager } = make({ refresher: { refresh } });
    await expect(manager.refresh()).rejects.toMatchObject({ status: 401 });
  });
});

describe("suscripciones", () => {
  it("notifica los cambios de estado y permite darse de baja", async () => {
    const { manager } = make();
    const listener = vi.fn();
    const off = manager.subscribe(listener);
    await manager.login("a@example.com", "x");
    expect(listener).toHaveBeenCalled();
    const calls = listener.mock.calls.length;
    off();
    manager.expire();
    expect(listener.mock.calls.length).toBe(calls);
  });

  it("el estado es inmutable entre cambios (compatible con useSyncExternalStore)", async () => {
    const { manager } = make();
    const before = manager.getState();
    expect(manager.getState()).toBe(before);
    await manager.login("a@example.com", "x");
    expect(manager.getState()).not.toBe(before);
  });
});

describe("RN-1: el token solo vive en memoria", () => {
  it("test_token_is_never_written_to_browser_storage", async () => {
    const set = vi.spyOn(Storage.prototype, "setItem");
    const cookie = vi.spyOn(document, "cookie", "set");
    const { manager } = make();
    await manager.login("a@example.com", "x");
    await manager.restore();
    await manager.refresh();
    await manager.logout();
    expect(set).not.toHaveBeenCalled();
    expect(cookie).not.toHaveBeenCalled();
    expect(JSON.stringify(localStorage) + JSON.stringify(sessionStorage) + document.cookie).not.toContain("tok-");
    expect(window.location.href).not.toContain("tok-");
  });

  it("el estado público no contiene el token", async () => {
    const { manager } = make();
    await manager.login("a@example.com", "x");
    expect(JSON.stringify(manager.getState())).not.toContain("tok-1");
  });

  it("el mensaje al resto de pestañas no lleva el token", async () => {
    const { manager } = make();
    await manager.login("a@example.com", "x");
    await manager.logout();
    expect(JSON.stringify(FakeChannel.all[0]?.sent)).not.toContain("tok-");
  });
});
