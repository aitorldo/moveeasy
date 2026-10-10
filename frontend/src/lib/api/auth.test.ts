import { describe, expect, it, vi } from "vitest";

import { fetchPublicConfig, rawLogin, rawLogout, rawRefresh, rawRegister } from "./auth";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

describe("llamadas de autenticación (sin Bearer, con la cookie de refresh)", () => {
  it("rawRefresh: POST /api/v1/auth/refresh con credenciales del mismo origen y sin Authorization", async () => {
    const fetchFn = vi.fn(async () => json(200, { access_token: "t", token_type: "bearer", expires_in: 900 }));
    const result = await rawRefresh(fetchFn as unknown as typeof fetch);
    expect(result).toEqual({ accessToken: "t", expiresIn: 900 });
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/refresh");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("same-origin");
    expect(new Headers(init.headers).has("authorization")).toBe(false);
  });

  it("rawRefresh: un 401 lanza ApiError con el código", async () => {
    const fetchFn = async () => json(401, { error: { code: "INVALID_REFRESH_TOKEN", message: "x" } });
    await expect(rawRefresh(fetchFn as unknown as typeof fetch)).rejects.toMatchObject({
      status: 401,
      code: "INVALID_REFRESH_TOKEN",
    });
  });

  it("rawRefresh: un fallo de red es NETWORK_ERROR", async () => {
    const fetchFn = async () => {
      throw new TypeError("Failed to fetch");
    };
    await expect(rawRefresh(fetchFn as unknown as typeof fetch)).rejects.toMatchObject({ code: "NETWORK_ERROR" });
  });

  it("rawRefresh: una respuesta 200 sin forma de token es un error", async () => {
    const fetchFn = async () => json(200, { hola: 1 });
    await expect(rawRefresh(fetchFn as unknown as typeof fetch)).rejects.toMatchObject({ code: "HTTP_ERROR" });
  });

  it("rawLogin envía email y contraseña y devuelve el token", async () => {
    const fetchFn = vi.fn(async () => json(200, { access_token: "t", token_type: "bearer", expires_in: 900 }));
    const result = await rawLogin("a@example.com", "una-contraseña-larga", fetchFn as unknown as typeof fetch);
    expect(result.accessToken).toBe("t");
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/login");
    expect(JSON.parse(init.body as string)).toEqual({ email: "a@example.com", password: "una-contraseña-larga" });
  });

  it("rawRegister: 201 devuelve el usuario; 409 lanza EMAIL_ALREADY_REGISTERED", async () => {
    const created = async () => json(201, { id: "1", email: "a@example.com" });
    await expect(rawRegister("a@example.com", "x", created as unknown as typeof fetch)).resolves.toEqual({
      id: "1",
      email: "a@example.com",
    });
    const dup = async () => json(409, { error: { code: "EMAIL_ALREADY_REGISTERED", message: "x" } });
    await expect(rawRegister("a@example.com", "x", dup as unknown as typeof fetch)).rejects.toMatchObject({
      code: "EMAIL_ALREADY_REGISTERED",
    });
  });

  it("rawLogout: POST y 204", async () => {
    const fetchFn = vi.fn(async () => new Response(null, { status: 204 }));
    await expect(rawLogout(fetchFn as unknown as typeof fetch)).resolves.toBeUndefined();
    expect((fetchFn.mock.calls[0] as unknown as [string, RequestInit])[0]).toBe("/api/v1/auth/logout");
  });
});

describe("registro con captcha y configuración pública (spec 03c)", () => {
  const ok = (body: unknown) => vi.fn(async () => new Response(JSON.stringify(body), { status: 200 }));

  it("rawRegister envía captcha_token solo cuando hay token", async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ id: "1", email: "a@example.com" }), { status: 201 }));
    await rawRegister("a@example.com", "x", f as unknown as typeof fetch);
    await rawRegister("a@example.com", "x", f as unknown as typeof fetch, "tok");
    const bodies = f.mock.calls.map((c) => JSON.parse((c as unknown as [string, RequestInit])[1].body as string));
    expect(bodies[0]).toEqual({ email: "a@example.com", password: "x" });
    expect(bodies[1]).toEqual({ email: "a@example.com", password: "x", captcha_token: "tok" });
  });

  it("fetchPublicConfig: cerrado, abierto con captcha y abierto sin captcha", async () => {
    await expect(fetchPublicConfig(ok({ registration: { open: false, captcha: null } }) as unknown as typeof fetch)).resolves.toEqual({
      registration: { open: false, captcha: null },
    });
    const open = { registration: { open: true, captcha: { provider: "turnstile", site_key: "pk" } } };
    await expect(fetchPublicConfig(ok(open) as unknown as typeof fetch)).resolves.toEqual({
      registration: { open: true, captcha: { provider: "turnstile", siteKey: "pk" } },
    });
    await expect(fetchPublicConfig(ok({ registration: { open: true, captcha: null } }) as unknown as typeof fetch)).resolves.toEqual({
      registration: { open: true, captcha: null },
    });
  });

  it("pide la configuración sin caché, sin credenciales de más y a la ruta /api/v1/config/public", async () => {
    const f = ok({ registration: { open: false, captcha: null } });
    await fetchPublicConfig(f as unknown as typeof fetch);
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/config/public");
    expect(init.cache).toBe("no-store");
  });

  it.each([
    ["sin registration", {}],
    ["open no booleano", { registration: { open: "true", captcha: null } }],
    ["proveedor desconocido", { registration: { open: true, captcha: { provider: "otro", site_key: "pk" } } }],
    ["site_key vacía", { registration: { open: true, captcha: { provider: "turnstile", site_key: "" } } }],
  ])("respuesta no reconocida (%s) es un error: nunca se asume abierto", async (_n, body) => {
    await expect(fetchPublicConfig(ok(body) as unknown as typeof fetch)).rejects.toMatchObject({ code: "HTTP_ERROR" });
  });

  it("error HTTP y error de red lanzan ApiError", async () => {
    const down = vi.fn(async () => new Response("{}", { status: 503 }));
    await expect(fetchPublicConfig(down as unknown as typeof fetch)).rejects.toMatchObject({ status: 503 });
    const offline = vi.fn(async () => {
      throw new TypeError("net");
    });
    await expect(fetchPublicConfig(offline as unknown as typeof fetch)).rejects.toMatchObject({ code: "NETWORK_ERROR" });
  });
});
