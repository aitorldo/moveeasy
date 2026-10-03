import { describe, expect, it, vi } from "vitest";

import { rawLogin, rawLogout, rawRefresh, rawRegister } from "./auth";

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
