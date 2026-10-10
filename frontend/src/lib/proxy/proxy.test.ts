/** Proxy `/api/*` -> API (spec 04, RN-8). Funciones puras: sin React ni red. */
import { describe, expect, it } from "vitest";

import {
  buildForwardedFor,
  buildUpstreamUrl,
  filterRequestHeaders,
  filterResponseHeaders,
  MAX_BODY_BYTES,
  ProxyError,
  proxyRequest,
} from "./proxy";

const BASE = "http://api-dev:8000";

describe("buildUpstreamUrl", () => {
  it("concatena la ruta a la URL base fija, sin reescribirla", () => {
    expect(buildUpstreamUrl(BASE, "/api/v1/auth/login", "")).toBe(`${BASE}/api/v1/auth/login`);
    expect(buildUpstreamUrl(BASE, "/api/v1/users/me", "?a=1&b=2")).toBe(
      `${BASE}/api/v1/users/me?a=1&b=2`,
    );
  });

  it("tolera una barra final en la base", () => {
    expect(buildUpstreamUrl(`${BASE}/`, "/api/v1/x", "")).toBe(`${BASE}/api/v1/x`);
  });

  it.each([
    "//evil.example/api/v1/x", // URL relativa al esquema: cambiaría el host
    "/api/../../etc/passwd",
    "/api/%2e%2e/secret",
    "/api/v1/x\r\nHost: evil",
    "http://evil.example/api",
    "/api\\..\\x",
    "/otra/ruta",
  ])("rechaza %j (nunca un host o una ruta fuera de /api o /health que venga del cliente)", (path) => {
    expect(() => buildUpstreamUrl(BASE, path, "")).toThrow(ProxyError);
  });

  it("el host siempre es el de la base", () => {
    const url = new URL(buildUpstreamUrl(BASE, "/api/v1/auth/login", "?next=http://evil.example"));
    expect(url.host).toBe("api-dev:8000");
  });

  it("acepta /health en la lista de rutas permitidas", () => {
    expect(buildUpstreamUrl(BASE, "/health/ready", "")).toBe(`${BASE}/health/ready`);
  });
});

describe("filterRequestHeaders", () => {
  it("conserva Origin, Cookie, Authorization y Content-Type", () => {
    const out = filterRequestHeaders(
      new Headers({
        origin: "http://localhost:3000",
        cookie: "refresh_token=abc",
        authorization: "Bearer x",
        "content-type": "multipart/form-data; boundary=zz",
      }),
    );
    expect(out.get("origin")).toBe("http://localhost:3000");
    expect(out.get("cookie")).toBe("refresh_token=abc");
    expect(out.get("authorization")).toBe("Bearer x");
    expect(out.get("content-type")).toBe("multipart/form-data; boundary=zz");
  });

  it("quita las cabeceras hop-by-hop y host", () => {
    const out = filterRequestHeaders(
      new Headers({
        connection: "keep-alive, x-secret",
        "x-secret": "1",
        "keep-alive": "timeout=5",
        "proxy-authorization": "Basic zz",
        te: "trailers",
        trailer: "x",
        "transfer-encoding": "chunked",
        upgrade: "websocket",
        host: "localhost:3000",
      }),
    );
    for (const name of [
      "connection",
      "x-secret",
      "keep-alive",
      "proxy-authorization",
      "te",
      "trailer",
      "transfer-encoding",
      "upgrade",
      "host",
    ]) {
      expect(out.has(name)).toBe(false);
    }
  });

  it("pide el cuerpo sin comprimir para poder reenviarlo tal cual", () => {
    expect(filterRequestHeaders(new Headers({ "accept-encoding": "gzip" })).get("accept-encoding")).toBe(
      "identity",
    );
  });
});

describe("filterResponseHeaders", () => {
  it("preserva TODAS las cabeceras Set-Cookie", () => {
    const upstream = new Headers();
    upstream.append("set-cookie", "refresh_token=a; HttpOnly; Path=/api/v1/auth");
    upstream.append("set-cookie", "otra=b; Path=/");
    const out = filterResponseHeaders(upstream);
    expect(out.getSetCookie()).toEqual([
      "refresh_token=a; HttpOnly; Path=/api/v1/auth",
      "otra=b; Path=/",
    ]);
  });

  it("quita hop-by-hop y las de longitud/codificación (el cuerpo ya viene decodificado)", () => {
    const out = filterResponseHeaders(
      new Headers({
        connection: "close",
        "keep-alive": "x",
        "transfer-encoding": "chunked",
        "content-encoding": "gzip",
        "content-length": "12",
        "content-type": "application/json",
        "retry-after": "30",
        "cache-control": "no-store",
      }),
    );
    expect(out.has("connection")).toBe(false);
    expect(out.has("transfer-encoding")).toBe(false);
    expect(out.has("content-encoding")).toBe(false);
    expect(out.has("content-length")).toBe(false);
    expect(out.get("content-type")).toBe("application/json");
    expect(out.get("retry-after")).toBe("30");
    expect(out.get("cache-control")).toBe("no-store");
  });
});

describe("límite de tamaño", () => {
  it("coincide con el del backend para el cuerpo del análisis (MAX_BODY_BYTES, ~11 MB)", () => {
    expect(MAX_BODY_BYTES).toBe(11 * 1024 * 1024);
  });
});

describe("buildForwardedFor (RN-9): X-Forwarded-For en el que la API puede confiar", () => {
  it("sin proxies de confianza delante, descarta lo que mande el cliente y deja solo la IP del socket", () => {
    expect(buildForwardedFor("6.6.6.6, 7.7.7.7", "172.18.0.1", 0)).toBe("172.18.0.1");
    expect(buildForwardedFor(null, "172.18.0.1", 0)).toBe("172.18.0.1");
  });

  it("con N proxies de confianza conserva solo las N últimas entradas (las que añadieron ellos)", () => {
    expect(buildForwardedFor("6.6.6.6, 203.0.113.5", "10.0.0.2", 1)).toBe("203.0.113.5, 10.0.0.2");
    expect(buildForwardedFor("6.6.6.6, 203.0.113.5, 35.1.1.1", "10.0.0.2", 2)).toBe(
      "203.0.113.5, 35.1.1.1, 10.0.0.2",
    );
  });

  it("si hay menos entradas que proxies de confianza usa las que haya", () => {
    expect(buildForwardedFor("203.0.113.5", "10.0.0.2", 2)).toBe("203.0.113.5, 10.0.0.2");
    expect(buildForwardedFor(null, "10.0.0.2", 1)).toBe("10.0.0.2");
  });

  it("ignora valores que no son una IP (basura o inyección de cabeceras)", () => {
    expect(buildForwardedFor("x, <script>, 203.0.113.5", "10.0.0.2", 3)).toBe("203.0.113.5, 10.0.0.2");
  });

  it("sin IP de socket no inventa nada", () => {
    expect(buildForwardedFor("6.6.6.6", null, 0)).toBeUndefined();
  });
});

describe("cabeceras internas", () => {
  it("nunca reenvía x-real-client-ip ni el x-forwarded-for del cliente tal cual", () => {
    const out = filterRequestHeaders(
      new Headers({ "x-real-client-ip": "1.1.1.1", "x-forwarded-for": "6.6.6.6" }),
    );
    expect(out.has("x-real-client-ip")).toBe(false);
    expect(out.has("x-forwarded-for")).toBe(false); // lo reconstruye el proxy
  });
});

describe("proxyRequest", () => {
  const ok = (init?: ResponseInit, body: BodyInit | null = "{}") => async () => new Response(body, init);

  function call(
    request: Request,
    fetchImpl: typeof fetch,
    extra: Partial<Parameters<typeof proxyRequest>[1]> = {},
  ) {
    return proxyRequest(request, { baseUrl: BASE, timeoutMs: 1000, fetchImpl, ...extra });
  }

  it("deja pasar un SSE a medida que llega (sin esperar al final) y cancela el upstream al desconectarse", async () => {
    let upstreamCancelled = false;
    let push!: (text: string) => void;
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        push = (text) => controller.enqueue(new TextEncoder().encode(text));
      },
      cancel() {
        upstreamCancelled = true;
      },
    });
    const res = await call(
      new Request("http://localhost:3000/api/v1/assistant/chat", { method: "POST", body: "{}" }),
      (async () =>
        new Response(body, {
          headers: { "content-type": "text/event-stream", "cache-control": "no-store", "x-accel-buffering": "no" },
        })) as unknown as typeof fetch,
    );
    expect(res.headers.get("content-type")).toBe("text/event-stream");
    expect(res.headers.get("cache-control")).toBe("no-store");
    const reader = (res.body as ReadableStream<Uint8Array>).getReader();
    push("event: token\ndata: {}\n\n"); // el upstream sigue abierto: el primer evento ya llega
    expect(new TextDecoder().decode((await reader.read()).value)).toContain("event: token");
    await reader.cancel(); // el navegador se desconecta
    expect(upstreamCancelled).toBe(true);
  });

  it("reenvía método, ruta, Origin y Cookie, y devuelve estado y Set-Cookie múltiples", async () => {
    let seen: { url: string; init: RequestInit } | undefined;
    const upstream = new Headers({ "content-type": "application/json", "content-length": "2" });
    upstream.append("set-cookie", "refresh_token=a; HttpOnly; Path=/api/v1/auth");
    upstream.append("set-cookie", "x=y");
    const res = await call(
      new Request("http://localhost:3000/api/v1/auth/refresh", {
        method: "POST",
        headers: { origin: "http://localhost:3000", cookie: "refresh_token=old" },
      }),
      (async (url: string, init: RequestInit) => {
        seen = { url, init };
        return new Response("{}", { status: 200, headers: upstream });
      }) as unknown as typeof fetch,
    );
    expect(seen?.url).toBe(`${BASE}/api/v1/auth/refresh`);
    expect(seen?.init.method).toBe("POST");
    const sent = seen?.init.headers as Headers;
    expect(sent.get("origin")).toBe("http://localhost:3000");
    expect(sent.get("cookie")).toBe("refresh_token=old");
    expect(seen?.init.redirect).toBe("manual");
    expect(res.status).toBe(200);
    expect(res.headers.getSetCookie()).toHaveLength(2);
  });

  it("sustituye X-Forwarded-For por el construido con la IP del socket", async () => {
    let sent: Headers | undefined;
    await call(
      new Request("http://localhost:3000/api/v1/x", { headers: { "x-forwarded-for": "6.6.6.6" } }),
      (async (_: string, init: RequestInit) => {
        sent = init.headers as Headers;
        return new Response("{}");
      }) as unknown as typeof fetch,
      { socketIp: "172.18.0.1", trustedHops: 0 },
    );
    expect(sent?.get("x-forwarded-for")).toBe("172.18.0.1");
  });

  it("rechaza con 413 un Content-Length por encima del tope sin llamar a la API", async () => {
    let called = false;
    const res = await call(
      new Request("http://localhost:3000/api/v1/rooms/analyze", {
        method: "POST",
        headers: { "content-length": String(MAX_BODY_BYTES + 1) },
        body: "x",
      }),
      (async () => {
        called = true;
        return new Response();
      }) as unknown as typeof fetch,
    );
    expect(res.status).toBe(413);
    expect((await res.json()).error.code).toBe("PAYLOAD_TOO_LARGE");
    expect(called).toBe(false);
  });

  it("corta con 413 un cuerpo sin Content-Length que supera el tope", async () => {
    const res = await call(
      new Request("http://localhost:3000/api/v1/rooms/analyze", {
        method: "POST",
        body: new Uint8Array(2048),
      }),
      (async (_: string, init: RequestInit) => {
        const reader = (init.body as ReadableStream<Uint8Array>).getReader();
        await reader.read(); // el cuerpo supera el máximo de 1 KB -> el stream falla
        await reader.read();
        return new Response();
      }) as unknown as typeof fetch,
      { maxBodyBytes: 1024 },
    );
    expect(res.status).toBe(413);
  });

  it("una foto del tamaño máximo que acepta el servidor (10 MiB) atraviesa el reenvío completa (CA-17)", async () => {
    const MAX_PHOTO = 10 * 1024 * 1024; // 10 MiB: el máximo del servidor para una foto (spec 01)
    // multipart construido a mano (en jsdom el FormData de Node no serializa el `File` del entorno)
    const boundary = "xBOUNDARYx";
    const encoder = new TextEncoder();
    const head = encoder.encode(
      `--${boundary}\r\nContent-Disposition: form-data; name="room_type"\r\n\r\nsalon\r\n` +
        `--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="foto.jpg"\r\nContent-Type: image/jpeg\r\n\r\n`,
    );
    const tail = encoder.encode(`\r\n--${boundary}--\r\n`);
    const body = new Uint8Array(head.length + MAX_PHOTO + tail.length);
    body.set(head, 0);
    body.set(tail, head.length + MAX_PHOTO);
    let received = 0;
    const res = await call(
      new Request("http://localhost:3000/api/v1/rooms/analyze", {
        method: "POST",
        headers: { "content-type": `multipart/form-data; boundary=${boundary}` },
        body,
      }),
      (async (_: string, init: RequestInit) => {
        const reader = (init.body as ReadableStream<Uint8Array>).getReader();
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          received += value.byteLength;
        }
        return new Response("{}", { status: 200 });
      }) as unknown as typeof fetch,
    );
    expect(res.status).toBe(200);
    expect(received).toBeGreaterThan(MAX_PHOTO); // el multipart añade cabeceras...
    expect(received).toBeLessThan(MAX_BODY_BYTES); // ...y aun así cabe en el tope del reenvío (11 MiB)
    expect(MAX_BODY_BYTES - received).toBeGreaterThan(512 * 1024); // con holgura para el multipart
  });

  it("devuelve 404 genérico para una ruta no permitida", async () => {
    const res = await call(new Request("http://localhost:3000/otra"), ok() as unknown as typeof fetch);
    expect(res.status).toBe(404);
  });

  it("504 GATEWAY_TIMEOUT si la API no responde a tiempo", async () => {
    const slow = ((_: string, init: RequestInit) =>
      new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => reject(init.signal?.reason));
      })) as unknown as typeof fetch;
    const res = await call(new Request("http://localhost:3000/api/v1/x"), slow, { timeoutMs: 20 });
    expect(res.status).toBe(504);
    expect((await res.json()).error.code).toBe("GATEWAY_TIMEOUT");
  });

  it("503 SERVICE_UNAVAILABLE sin detalles internos si la API no está", async () => {
    const down = (async () => {
      throw new TypeError("fetch failed: connect ECONNREFUSED 10.1.2.3:8000", {
        cause: { code: "ECONNREFUSED" },
      });
    }) as unknown as typeof fetch;
    const res = await call(new Request("http://localhost:3000/api/v1/x"), down);
    expect(res.status).toBe(503);
    const text = await res.text();
    expect(text).toContain("SERVICE_UNAVAILABLE");
    expect(text).not.toMatch(/10\.1\.2\.3|ECONNREFUSED|8000/);
  });

  it("no envía cuerpo en GET/HEAD", async () => {
    let init: RequestInit | undefined;
    await call(new Request("http://localhost:3000/api/v1/x"), (async (_: string, i: RequestInit) => {
      init = i;
      return new Response("{}");
    }) as unknown as typeof fetch);
    expect(init?.body).toBeUndefined();
  });
});
