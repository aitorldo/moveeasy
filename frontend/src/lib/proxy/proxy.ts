/**
 * Proxy `/api/*` -> API (spec 04, RN-8). Lógica pura (sin React) para poder testearla.
 *
 * Seguridad (A10, proxy abierto): la URL base es FIJA (`API_INTERNAL_URL`, solo servidor) y del
 * cliente solo se toma la ruta, validada contra una lista de prefijos. Nunca un host.
 */

import { isIP } from "node:net";

const ALLOWED_PREFIXES = ["/api/", "/health"] as const;
// Segmentos de ruta "normales": sin saltos, barras invertidas ni `..` (ni codificados)
const SAFE_PATH = /^\/[A-Za-z0-9._~!$&'()*+,;=:@%/-]*$/;

/** Mismo tope que el backend para el análisis (MAX_BODY_BYTES: 10 MB de imagen + multipart). */
export const MAX_BODY_BYTES = 11 * 1024 * 1024;

const HOP_BY_HOP = [
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "proxy-connection",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
];

export class ProxyError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
  ) {
    super(message);
  }
}

function hasDotSegments(path: string): boolean {
  let decoded = path;
  for (let i = 0; i < 3; i++) {
    try {
      decoded = decodeURIComponent(decoded);
    } catch {
      return true; // codificación inválida: no se arriesga
    }
  }
  return decoded.split("/").some((s) => s === "..") || decoded.includes("\\") || /[\r\n\0]/.test(decoded);
}

export function buildUpstreamUrl(baseUrl: string, pathname: string, search: string): string {
  const allowed = ALLOWED_PREFIXES.some((p) => pathname === p.replace(/\/$/, "") || pathname.startsWith(p));
  if (
    !allowed ||
    pathname.startsWith("//") ||
    !SAFE_PATH.test(pathname) ||
    hasDotSegments(pathname) ||
    (search !== "" && (!search.startsWith("?") || /[\r\n]/.test(search)))
  ) {
    throw new ProxyError("Ruta no permitida", 404, "NOT_FOUND");
  }
  return `${baseUrl.replace(/\/+$/, "")}${pathname}${search}`;
}

function dropHopByHop(headers: Headers): Headers {
  const out = new Headers(headers);
  // Las cabeceras listadas en `Connection` también son salto a salto
  for (const token of (headers.get("connection") ?? "").split(",")) {
    const name = token.trim().toLowerCase();
    if (name) out.delete(name);
  }
  for (const name of HOP_BY_HOP) out.delete(name);
  return out;
}

export function filterRequestHeaders(headers: Headers): Headers {
  const out = dropHopByHop(headers);
  out.delete("host");
  out.delete("expect"); // `100-continue` lo atiende este servidor; undici no lo admite hacia la API
  out.delete("x-real-client-ip"); // lo pone el servidor desde el socket; nunca el cliente
  out.delete("x-forwarded-for"); // se reconstruye en `buildForwardedFor`
  out.set("accept-encoding", "identity"); // el cuerpo de la respuesta se reenvía sin tocar
  return out;
}

/**
 * `X-Forwarded-For` que se envía a la API (RN-9). Next NO añade la IP del cliente y reenvía tal
 * cual lo que mande el navegador (spoofable), así que se reconstruye aquí: solo se conservan las
 * `trustedHops` últimas entradas (las que añadieron proxies nuestros delante de Next) y se añade
 * la IP del socket que ve este servidor. Lo que haya a la izquierda lo escribió el cliente.
 */
export function buildForwardedFor(
  incoming: string | null,
  socketIp: string | null,
  trustedHops: number,
): string | undefined {
  if (!socketIp || isIP(socketIp) === 0) return undefined;
  const entries = (incoming ?? "").split(",").map((e) => e.trim());
  const trusted = trustedHops > 0 ? entries.slice(-trustedHops) : [];
  return [...trusted.filter((e) => isIP(e) !== 0), socketIp].join(", ");
}

export function filterResponseHeaders(headers: Headers): Headers {
  const out = new Headers();
  const cookies = headers.getSetCookie();
  const clean = dropHopByHop(headers);
  clean.delete("content-encoding");
  clean.delete("content-length");
  clean.delete("set-cookie");
  clean.forEach((value, name) => out.append(name, value));
  for (const cookie of cookies) out.append("set-cookie", cookie); // cada una por separado
  return out;
}

export function errorResponse(status: number, code: string, message: string): Response {
  return Response.json({ error: { code, message } }, { status });
}

function limitBody(
  body: ReadableStream<Uint8Array>,
  max: number,
  onExceeded: () => void,
): ReadableStream<Uint8Array> {
  let seen = 0;
  return body.pipeThrough(
    new TransformStream<Uint8Array, Uint8Array>({
      transform(chunk, controller) {
        seen += chunk.byteLength;
        if (seen > max) {
          onExceeded();
          controller.error(new ProxyError("Cuerpo demasiado grande", 413, "PAYLOAD_TOO_LARGE"));
        } else controller.enqueue(chunk);
      },
    }),
  );
}

export interface ProxyOptions {
  baseUrl: string;
  timeoutMs: number;
  maxBodyBytes?: number;
  /** IP del socket del cliente que ve este servidor (la pone `server-hooks/client-ip.cjs`). */
  socketIp?: string | null;
  /** Proxies de confianza DELANTE de Next (0 en local; 1 tras el balanceador de Cloud Run). */
  trustedHops?: number;
  fetchImpl?: typeof fetch;
}

export async function proxyRequest(request: Request, opts: ProxyOptions): Promise<Response> {
  const max = opts.maxBodyBytes ?? MAX_BODY_BYTES;
  const url = new URL(request.url);
  let exceeded = false; // cuerpo sin Content-Length (chunked) que supera el tope
  try {
    const target = buildUpstreamUrl(opts.baseUrl, url.pathname, url.search);
    const headers = filterRequestHeaders(request.headers);
    const declared = Number(request.headers.get("content-length") ?? "0");
    if (declared > max) throw new ProxyError("Cuerpo demasiado grande", 413, "PAYLOAD_TOO_LARGE");
    const forwarded = buildForwardedFor(
      request.headers.get("x-forwarded-for"),
      opts.socketIp ?? null,
      opts.trustedHops ?? 0,
    );
    if (forwarded) headers.set("x-forwarded-for", forwarded);
    const hasBody = request.body !== null && !["GET", "HEAD"].includes(request.method);
    const upstream = await (opts.fetchImpl ?? fetch)(target, {
      method: request.method,
      headers,
      body: hasBody
        ? limitBody(request.body as ReadableStream<Uint8Array>, max, () => (exceeded = true))
        : undefined,
      // @ts-expect-error `duplex` es necesario para enviar un stream como cuerpo (undici)
      duplex: "half",
      redirect: "manual",
      signal: AbortSignal.timeout(opts.timeoutMs),
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: filterResponseHeaders(upstream.headers),
    });
  } catch (error) {
    if (exceeded) return errorResponse(413, "PAYLOAD_TOO_LARGE", "El cuerpo supera el tamaño máximo.");
    return toErrorResponse(error);
  }
}

function toErrorResponse(error: unknown): Response {
  if (error instanceof ProxyError) {
    return errorResponse(error.status, error.code, error.message);
  }
  const cause = (error as { cause?: unknown })?.cause;
  if (cause instanceof ProxyError) return errorResponse(cause.status, cause.code, cause.message);
  const name = (error as { name?: string })?.name;
  if (name === "TimeoutError" || name === "AbortError") {
    return errorResponse(504, "GATEWAY_TIMEOUT", "La API tardó demasiado en responder.");
  }
  // Al log solo el tipo del fallo (nunca host, puerto ni mensaje); al cliente, el aviso genérico
  console.error("proxy_error", (error as Error)?.name, (cause as { code?: string })?.code);
  return errorResponse(503, "SERVICE_UNAVAILABLE", "La API no está disponible.");
}
