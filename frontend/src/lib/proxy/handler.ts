import { proxyRequest } from "./proxy";

/** Configuración de servidor (nunca `NEXT_PUBLIC_*`): se lee en cada petición, no en el build. */
export function proxyConfig() {
  return {
    baseUrl: process.env.API_INTERNAL_URL ?? "http://localhost:8000",
    // Mayor que el timeout del proveedor de visión (30 s): el usuario ve el VISION_TIMEOUT de la
    // API y no un corte del proxy
    timeoutMs: Number(process.env.PROXY_TIMEOUT_MS ?? "120000"),
    trustedHops: Number(process.env.WEB_TRUSTED_PROXY_HOPS ?? "0"),
  };
}

export function handle(request: Request): Promise<Response> {
  return proxyRequest(request, {
    ...proxyConfig(),
    socketIp: request.headers.get("x-real-client-ip"),
  });
}
