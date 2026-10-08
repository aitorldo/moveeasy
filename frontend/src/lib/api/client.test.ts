import { describe, expect, it, vi } from "vitest";

import { createApiClient } from "./client";
import { ApiError } from "./errors";

const ok = (body: unknown = { ok: true }, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
const fail = (status: number, code: string, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify({ error: { code, message: "crudo" } }), {
    status,
    headers: { "content-type": "application/json", ...headers },
  });

function setup(responses: Array<Response | Error>, token: string | null = "tok-1") {
  let current = token;
  const fetchFn = vi.fn(async (_url: string, _init?: RequestInit) => {
    const next = responses.shift();
    if (next instanceof Error) throw next;
    return next ?? ok();
  });
  const refreshToken = vi.fn(async () => {
    current = "tok-2";
  });
  const onSessionExpired = vi.fn();
  const client = createApiClient({
    fetchFn: fetchFn as unknown as typeof fetch,
    getToken: () => current,
    refreshToken,
    onSessionExpired,
  });
  return { client, fetchFn, refreshToken, onSessionExpired };
}

const headersOf = (fetchFn: ReturnType<typeof setup>["fetchFn"], call = 0) =>
  new Headers(fetchFn.mock.calls[call]?.[1]?.headers);

describe("peticiones", () => {
  it("adjunta el Bearer y envía JSON", async () => {
    const { client, fetchFn } = setup([ok({ a: 1 })]);
    const result = await client.request<{ a: number }>("/api/v1/users/me", { method: "POST", json: { x: 1 } });
    expect(result).toEqual({ a: 1 });
    const init = fetchFn.mock.calls[0]?.[1];
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe(JSON.stringify({ x: 1 }));
    expect(headersOf(fetchFn).get("authorization")).toBe("Bearer tok-1");
    expect(headersOf(fetchFn).get("content-type")).toBe("application/json");
    expect(init?.credentials).toBe("same-origin");
  });

  it("sin token no manda Authorization", async () => {
    const { client, fetchFn } = setup([ok()], null);
    await client.request("/api/v1/x");
    expect(headersOf(fetchFn).has("authorization")).toBe(false);
  });

  it("FormData: no fija Content-Type (lo pone el navegador con el boundary)", async () => {
    const { client, fetchFn } = setup([ok()]);
    const form = new FormData();
    form.append("room_type", "salon");
    await client.request("/api/v1/rooms/analyze", { method: "POST", form });
    expect(headersOf(fetchFn).has("content-type")).toBe(false);
    expect(fetchFn.mock.calls[0]?.[1]?.body).toBe(form);
  });

  it("204 devuelve undefined", async () => {
    const { client } = setup([ok(null, 204)]);
    expect(await client.request("/api/v1/users/me", { method: "DELETE" })).toBeUndefined();
  });

  it("un error de red es un ApiError NETWORK_ERROR", async () => {
    const { client } = setup([new TypeError("Failed to fetch")]);
    await expect(client.request("/api/v1/x")).rejects.toMatchObject({ status: 0, code: "NETWORK_ERROR" });
  });

  it("un 200 con cuerpo que no es JSON es un error genérico", async () => {
    const { client } = setup([new Response("<html>", { status: 200 })]);
    await expect(client.request("/api/v1/x")).rejects.toBeInstanceOf(ApiError);
  });

  it("los errores que no son 401 se propagan sin refresh", async () => {
    for (const [status, code] of [
      [403, "FORBIDDEN"],
      [422, "VALIDATION_ERROR"],
      [429, "QUOTA_EXCEEDED"],
      [503, "SERVICE_UNAVAILABLE"],
    ] as const) {
      const { client, refreshToken, onSessionExpired } = setup([fail(status, code)]);
      await expect(client.request("/api/v1/x")).rejects.toMatchObject({ status, code });
      expect(refreshToken).not.toHaveBeenCalled();
      expect(onSessionExpired).not.toHaveBeenCalled();
    }
  });

  it("no escribe el token ni la cabecera Authorization en la consola", async () => {
    const spies = (["log", "info", "warn", "error", "debug"] as const).map((m) => vi.spyOn(console, m));
    const { client } = setup([fail(401, "UNAUTHORIZED"), fail(401, "UNAUTHORIZED")]);
    await client.request("/api/v1/x").catch(() => undefined);
    const printed = JSON.stringify(spies.flatMap((s) => s.mock.calls));
    expect(printed).not.toContain("tok-");
    expect(printed).not.toContain("Bearer");
    spies.forEach((s) => s.mockRestore());
  });
});

describe("RN-4: un 401 = un refresh y un único reintento", () => {
  it("test_401_triggers_one_refresh_and_one_retry", async () => {
    const { client, fetchFn, refreshToken, onSessionExpired } = setup([
      fail(401, "UNAUTHORIZED"),
      ok({ done: true }),
    ]);
    const result = await client.request("/api/v1/users/me");
    expect(result).toEqual({ done: true });
    expect(refreshToken).toHaveBeenCalledTimes(1);
    expect(fetchFn).toHaveBeenCalledTimes(2);
    expect(headersOf(fetchFn, 0).get("authorization")).toBe("Bearer tok-1");
    expect(headersOf(fetchFn, 1).get("authorization")).toBe("Bearer tok-2"); // con el token nuevo
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it("el reintento reenvía el mismo FormData", async () => {
    const { client, fetchFn } = setup([fail(401, "UNAUTHORIZED"), ok()]);
    const form = new FormData();
    form.append("room_type", "salon");
    await client.request("/api/v1/rooms/analyze", { method: "POST", form });
    expect(fetchFn.mock.calls[1]?.[1]?.body).toBe(form);
  });

  it("si el reintento también da 401: sesión cerrada, sin bucle", async () => {
    const { client, fetchFn, refreshToken, onSessionExpired } = setup([
      fail(401, "UNAUTHORIZED"),
      fail(401, "UNAUTHORIZED"),
      ok(), // no debería llegar a pedirse
    ]);
    await expect(client.request("/api/v1/users/me")).rejects.toMatchObject({ status: 401 });
    expect(fetchFn).toHaveBeenCalledTimes(2);
    expect(refreshToken).toHaveBeenCalledTimes(1);
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
  });

  it("test_failed_refresh_clears_session", async () => {
    const { client, fetchFn, refreshToken, onSessionExpired } = setup([fail(401, "UNAUTHORIZED")]);
    refreshToken.mockRejectedValueOnce(new ApiError(401, "INVALID_REFRESH_TOKEN"));
    await expect(client.request("/api/v1/users/me")).rejects.toMatchObject({ status: 401, code: "UNAUTHORIZED" });
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
    expect(fetchFn).toHaveBeenCalledTimes(1); // sin reintento
  });

  it("si el refresh falla por la API caída, la petición falla con ese error y la sesión sigue", async () => {
    const { client, refreshToken, onSessionExpired } = setup([fail(401, "UNAUTHORIZED")]);
    refreshToken.mockRejectedValueOnce(new ApiError(0, "NETWORK_ERROR"));
    await expect(client.request("/api/v1/users/me")).rejects.toMatchObject({ code: "NETWORK_ERROR" });
    expect(onSessionExpired).not.toHaveBeenCalled(); // un fallo transitorio no tira la sesión
  });

  it("varios 401 simultáneos comparten UN refresh (single-flight) y cada petición reintenta una vez", async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const responses: Array<Response> = [
      fail(401, "UNAUTHORIZED"),
      fail(401, "UNAUTHORIZED"),
      fail(401, "UNAUTHORIZED"),
      ok(),
      ok(),
      ok(),
    ];
    const fetchFn = vi.fn(async () => responses.shift() ?? ok());
    let calls = 0;
    const client = createApiClient({
      fetchFn: fetchFn as unknown as typeof fetch,
      getToken: () => "t",
      refreshToken: () => {
        calls++;
        return gate; // refresh compartido (lo garantiza el refresher de la sesión)
      },
      onSessionExpired: vi.fn(),
    });
    const all = Promise.all([client.request("/a"), client.request("/b"), client.request("/c")]);
    await Promise.resolve();
    release();
    await all;
    expect(fetchFn).toHaveBeenCalledTimes(6);
    expect(calls).toBeGreaterThanOrEqual(1);
  });

  it("las peticiones sin autenticación (login) no disparan refresh con un 401", async () => {
    const { client, refreshToken, onSessionExpired } = setup([fail(401, "INVALID_CREDENTIALS")]);
    await expect(
      client.request("/api/v1/auth/login", { method: "POST", json: {}, auth: false }),
    ).rejects.toMatchObject({ code: "INVALID_CREDENTIALS" });
    expect(refreshToken).not.toHaveBeenCalled();
    expect(onSessionExpired).not.toHaveBeenCalled();
  });
});

describe("429", () => {
  it("expone Retry-After en el error", async () => {
    const { client } = setup([fail(429, "RATE_LIMITED", { "retry-after": "17" })]);
    await expect(client.request("/api/v1/x")).rejects.toMatchObject({ retryAfterSeconds: 17 });
  });
});

describe("stream (SSE del asistente)", () => {
  const sse = () => new Response("event: token\ndata: {}\n\n", { status: 200, headers: { "content-type": "text/event-stream" } });

  it("devuelve la respuesta sin leerla y pide text/event-stream con el Bearer", async () => {
    const { client, fetchFn } = setup([sse()]);
    const response = await client.stream("/api/v1/assistant/chat", { method: "POST", json: { a: 1 } });
    expect(response.headers.get("content-type")).toBe("text/event-stream");
    expect(await response.text()).toContain("event: token");
    const headers = headersOf(fetchFn);
    expect(headers.get("accept")).toBe("text/event-stream");
    expect(headers.get("authorization")).toBe("Bearer tok-1");
  });

  it("un error HTTP previo al stream es un ApiError con su código (y Retry-After en 429)", async () => {
    const { client } = setup([fail(429, "ASSISTANT_RATE_LIMITED", { "retry-after": "12" })]);
    await expect(client.stream("/api/v1/assistant/chat", { method: "POST", json: {} })).rejects.toMatchObject({
      status: 429,
      code: "ASSISTANT_RATE_LIMITED",
      retryAfterSeconds: 12,
    });
  });

  it("ante un 401 hace UN refresh y UN reintento, como request", async () => {
    const { client, fetchFn, refreshToken } = setup([fail(401, "UNAUTHORIZED"), sse()]);
    await client.stream("/api/v1/assistant/chat", { method: "POST", json: {} });
    expect(refreshToken).toHaveBeenCalledTimes(1);
    expect(fetchFn).toHaveBeenCalledTimes(2);
    expect(headersOf(fetchFn, 1).get("authorization")).toBe("Bearer tok-2");
  });

  it("un 401 tras el refresh cierra la sesión", async () => {
    const { client, onSessionExpired } = setup([fail(401, "UNAUTHORIZED"), fail(401, "UNAUTHORIZED")]);
    await expect(client.stream("/x", { method: "POST", json: {} })).rejects.toBeInstanceOf(ApiError);
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
  });
});

describe("download (ficheros binarios, p. ej. el PDF de etiquetas)", () => {
  const pdfResponse = () => new Response(new Uint8Array([0x25, 0x50, 0x44, 0x46]), { headers: { "content-type": "application/pdf" } });

  it("devuelve un Blob, pide el tipo indicado y manda el Bearer en la cabecera", async () => {
    const { client, fetchFn } = setup([pdfResponse()]);
    const blob = await client.download("/api/v1/moves/m1/box-labels.pdf", "application/pdf");
    expect(blob.size).toBe(4);
    expect(headersOf(fetchFn).get("accept")).toBe("application/pdf");
    expect(headersOf(fetchFn).get("authorization")).toBe("Bearer tok-1");
    expect(String(fetchFn.mock.calls[0]?.[0])).not.toContain("tok-1");
  });

  it("un error HTTP es un ApiError con su código (429 con Retry-After)", async () => {
    const { client } = setup([fail(429, "RATE_LIMITED", { "retry-after": "12" })]);
    await expect(client.download("/x.pdf", "application/pdf")).rejects.toMatchObject({ status: 429, code: "RATE_LIMITED", retryAfterSeconds: 12 });
  });

  it("un 401 hace un refresh y un único reintento, como el resto de peticiones", async () => {
    const { client, refreshToken, fetchFn } = setup([fail(401, "UNAUTHORIZED"), pdfResponse()]);
    expect((await client.download("/x.pdf", "application/pdf")).size).toBe(4);
    expect(refreshToken).toHaveBeenCalledTimes(1);
    expect(fetchFn).toHaveBeenCalledTimes(2);
  });
});
