import { describe, expect, it } from "vitest";

import {
  ApiError,
  DEFAULT_RETRY_AFTER_SECONDS,
  GENERIC_MESSAGE,
  messageFor,
  networkError,
  parseRetryAfter,
  toApiError,
} from "./errors";

const KNOWN_CODES = [
  "UNAUTHORIZED",
  "FORBIDDEN",
  "NOT_FOUND",
  "METHOD_NOT_ALLOWED",
  "VALIDATION_ERROR",
  "INVALID_CREDENTIALS",
  "INVALID_REFRESH_TOKEN",
  "EMAIL_ALREADY_REGISTERED",
  "RATE_LIMITED",
  "QUOTA_EXCEEDED",
  "ANALYSIS_NOT_ENABLED",
  "ANALYSIS_CAPACITY_REACHED",
  "INVALID_IMAGE",
  "IMAGE_TOO_LARGE",
  "PAYLOAD_TOO_LARGE",
  "UNSUPPORTED_MEDIA_TYPE",
  "VISION_UNAVAILABLE",
  "VISION_TIMEOUT",
  "VISION_BAD_RESPONSE",
  "UNKNOWN_CATALOG_KEY",
  "DUPLICATE_ROOM_LABEL",
  "SERVICE_UNAVAILABLE",
  "GATEWAY_TIMEOUT",
  "NOT_READY",
  "INTERNAL_ERROR",
  "NETWORK_ERROR",
];

function json(status: number, body: unknown, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", ...headers },
  });
}

describe("messageFor", () => {
  it("test_error_codes_map_to_spanish_messages", () => {
    for (const code of KNOWN_CODES) {
      const message = messageFor(code);
      expect(message, code).not.toBe(GENERIC_MESSAGE);
      expect(message.length).toBeGreaterThan(10);
      expect(message).toMatch(/[a-záéíóúñ]/i);
    }
  });

  it("test_frontend_maps_new_error_codes: textos de la spec 03b (RN-13)", () => {
    expect(messageFor("ANALYSIS_NOT_ENABLED")).toBe("El análisis no está habilitado para tu cuenta");
    expect(messageFor("ANALYSIS_CAPACITY_REACHED")).toBe(
      "El servicio de análisis está al máximo por hoy, vuelve mañana",
    );
  });

  it("spec 13: escenario no válido y fecha no válida tienen mensaje en español", () => {
    expect(messageFor("INVALID_SCENARIO")).toMatch(/escenario/);
    expect(messageFor("INVALID_MOVE_DATE")).toMatch(/fecha/);
    expect(messageFor("INVALID_SCENARIO")).not.toBe(GENERIC_MESSAGE);
  });

  it("test_unknown_error_code_shows_generic_message", () => {
    expect(messageFor("ALGO_NUEVO")).toBe(GENERIC_MESSAGE);
    expect(messageFor("")).toBe(GENERIC_MESSAGE);
  });
});

describe("toApiError", () => {
  it("lee el sobre común {error:{code,message}}", async () => {
    const err = await toApiError(json(409, { error: { code: "EMAIL_ALREADY_REGISTERED", message: "x" } }));
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(409);
    expect(err.code).toBe("EMAIL_ALREADY_REGISTERED");
    expect(err.userMessage).toBe(messageFor("EMAIL_ALREADY_REGISTERED"));
  });

  it("nunca muestra el texto crudo del servidor", async () => {
    const err = await toApiError(
      json(500, { error: { code: "INTERNAL_ERROR", message: "Traceback: secreto /srv/app.py" } }),
    );
    expect(err.userMessage).not.toContain("Traceback");
    expect(err.userMessage).not.toContain("secreto");
  });

  it("un cuerpo que no es JSON (p. ej. HTML de un proxy) da un código genérico", async () => {
    const err = await toApiError(new Response("<html>Bad gateway</html>", { status: 502 }));
    expect(err.status).toBe(502);
    expect(err.code).toBe("HTTP_ERROR");
    expect(err.userMessage).toBe(GENERIC_MESSAGE);
  });

  it("un JSON con otra forma (p. ej. el 422 por defecto de FastAPI) no rompe", async () => {
    const err = await toApiError(json(422, { detail: [{ msg: "x" }] }));
    expect(err.code).toBe("HTTP_ERROR");
  });

  it("solo QUOTA_EXCEEDED conserva `details` (limit, used, resets_at)", async () => {
    const details = { limit: 20, used: 20, resets_at: "2026-10-04T00:00:00Z", secret: "x" };
    const quota = await toApiError(json(429, { error: { code: "QUOTA_EXCEEDED", message: "m", details } }));
    expect(quota.details).toEqual({ limit: 20, used: 20, resets_at: "2026-10-04T00:00:00Z" });
    const other = await toApiError(json(422, { error: { code: "VALIDATION_ERROR", message: "m", details } }));
    expect(other.details).toBeUndefined();
  });

  it("ANALYSIS_CAPACITY_REACHED (429) y ANALYSIS_NOT_ENABLED (403) no llevan `details`", async () => {
    const details = { limit: 4321, used: 4321, resets_at: "2026-10-04T00:00:00Z" };
    const capacity = await toApiError(
      json(429, { error: { code: "ANALYSIS_CAPACITY_REACHED", message: "m", details } }, { "retry-after": "900" }),
    );
    expect(capacity.status).toBe(429);
    expect(capacity.details).toBeUndefined(); // nunca se muestra el tope
    expect(capacity.retryAfterSeconds).toBe(900);
    const disabled = await toApiError(json(403, { error: { code: "ANALYSIS_NOT_ENABLED", message: "m" } }));
    expect(disabled.details).toBeUndefined();
    expect(disabled.userMessage).toBe(messageFor("ANALYSIS_NOT_ENABLED"));
  });

  it("ignora un `details` de cuota mal formado", async () => {
    const err = await toApiError(
      json(429, { error: { code: "QUOTA_EXCEEDED", message: "m", details: { limit: "x" } } }),
    );
    expect(err.details).toBeUndefined();
  });

  it("test_429_uses_retry_after: lee Retry-After en segundos", async () => {
    const err = await toApiError(json(429, { error: { code: "RATE_LIMITED", message: "m" } }, { "retry-after": "42" }));
    expect(err.retryAfterSeconds).toBe(42);
  });

  it("429 sin Retry-After usa la espera por defecto", async () => {
    const err = await toApiError(json(429, { error: { code: "RATE_LIMITED", message: "m" } }));
    expect(err.retryAfterSeconds).toBe(DEFAULT_RETRY_AFTER_SECONDS);
  });

  it("solo los 429 llevan espera", async () => {
    const err = await toApiError(json(503, { error: { code: "SERVICE_UNAVAILABLE", message: "m" } }, { "retry-after": "9" }));
    expect(err.retryAfterSeconds).toBeUndefined();
  });
});

describe("parseRetryAfter", () => {
  const now = new Date("2026-10-03T10:00:00Z");
  it.each([
    ["30", 30],
    ["0", 1],
    [" 5 ", 5],
    ["Sat, 03 Oct 2026 10:01:00 GMT", 60],
    ["Sat, 03 Oct 2026 09:00:00 GMT", 1],
  ])("%j -> %j s", (value, expected) => {
    expect(parseRetryAfter(value, now)).toBe(expected);
  });
  it.each([null, "", "abc", "-5", "1e3", "99999999999"])("%j -> espera por defecto", (value) => {
    expect(parseRetryAfter(value, now)).toBe(DEFAULT_RETRY_AFTER_SECONDS);
  });
});

describe("networkError", () => {
  it("es un ApiError de estado 0 con mensaje de servicio no disponible", () => {
    const err = networkError();
    expect(err.status).toBe(0);
    expect(err.code).toBe("NETWORK_ERROR");
    expect(err.userMessage).toBe(messageFor("NETWORK_ERROR"));
  });
});

describe("mensajes por código (spec 00 §6, 03b y 06)", () => {
  // Todos los códigos que el backend puede devolver (spec 00 §6 v1.4) y los del proxy
  const BACKEND_CODES = [
    "UNAUTHORIZED", "FORBIDDEN", "NOT_FOUND", "METHOD_NOT_ALLOWED", "VALIDATION_ERROR",
    "INVALID_CREDENTIALS", "INVALID_REFRESH_TOKEN", "EMAIL_ALREADY_REGISTERED", "RATE_LIMITED",
    "QUOTA_EXCEEDED", "ANALYSIS_NOT_ENABLED", "ANALYSIS_CAPACITY_REACHED", "SERVICE_UNAVAILABLE",
    "INVALID_IMAGE", "IMAGE_TOO_LARGE", "PAYLOAD_TOO_LARGE", "UNSUPPORTED_MEDIA_TYPE",
    "VISION_UNAVAILABLE", "VISION_TIMEOUT", "VISION_BAD_RESPONSE", "UNKNOWN_CATALOG_KEY",
    "DUPLICATE_ROOM_LABEL", "INTERNAL_ERROR", "RESOURCE_LIMIT_REACHED", "CATALOG_KEY_UNKNOWN",
    "ITEM_NOT_RESOLVABLE", "GATEWAY_TIMEOUT", "NOT_READY", "NETWORK_ERROR",
  ];

  it("test_all_known_error_codes_have_a_message", () => {
    for (const code of BACKEND_CODES) {
      expect(messageFor(code), code).not.toBe(GENERIC_MESSAGE);
      expect(messageFor(code).length, code).toBeGreaterThan(10);
    }
  });
  it("un código desconocido muestra el mensaje genérico", () => {
    expect(messageFor("CODIGO_NUEVO_DEL_FUTURO")).toBe(GENERIC_MESSAGE);
    expect(messageFor("")).toBe(GENERIC_MESSAGE);
  });
  it("CATALOG_KEY_UNKNOWN y UNKNOWN_CATALOG_KEY muestran el mismo mensaje (spec 00 v1.4)", () => {
    expect(messageFor("CATALOG_KEY_UNKNOWN")).toBe(messageFor("UNKNOWN_CATALOG_KEY"));
  });
});
