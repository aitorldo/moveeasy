/** Cabeceras de seguridad y CSP (spec 04, RN-10). Sin React. */

export const SECURITY_HEADERS = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "no-referrer" },
  // Anti-framing también para navegadores sin CSP `frame-ancestors`
  { key: "X-Frame-Options", value: "DENY" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
  },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
] as const;

/**
 * HSTS (spec 05b RN-14): solo en producción. En dev se sirve por http://localhost (o un túnel de
 * pruebas) y fijar HSTS ahí no aporta nada y puede dejar el navegador forzando https en ese host.
 */
export const HSTS_HEADER = {
  key: "Strict-Transport-Security",
  value: "max-age=31536000; includeSubDomains",
} as const;

export function securityHeaders(production: boolean) {
  return production ? [...SECURITY_HEADERS, HSTS_HEADER] : [...SECURITY_HEADERS];
}

export function generateNonce(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16)); // 128 bits
  return btoa(String.fromCharCode(...bytes));
}

export const TURNSTILE_ORIGIN = "https://challenges.cloudflare.com";
/** Mapa de empresas cercanas del presupuesto (spec 11b): solo se permite incrustar este origen. */
export const GOOGLE_MAPS_ORIGIN = "https://www.google.com";

/**
 * CSP estricta en pro: scripts propios con nonce (sin unsafe-inline ni unsafe-eval), conexiones
 * solo al mismo origen e imágenes propias o `blob:` (vista previa). En dev se relaja solo lo
 * que exige el servidor de desarrollo: `unsafe-eval` (React) y el websocket de recarga.
 */
export function buildCsp({
  nonce,
  dev,
  captcha = false,
  providersMap = false,
}: {
  nonce: string;
  dev: boolean;
  /** Solo la pantalla de registro (spec 03c): permite el widget de Cloudflare Turnstile. */
  captcha?: boolean;
  /** Solo la pantalla del presupuesto (spec 11b): permite el iframe de Google Maps Embed. */
  providersMap?: boolean;
}): string {
  const turnstile = captcha ? [TURNSTILE_ORIGIN] : [];
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": ["'self'", `'nonce-${nonce}'`, ...turnstile, ...(dev ? ["'unsafe-eval'"] : [])],
    "style-src": ["'self'"],
    "img-src": ["'self'", "blob:"],
    "font-src": ["'self'"],
    "connect-src": ["'self'", ...turnstile, ...(dev ? ["ws:", "wss:"] : [])],
    ...(captcha ? { "frame-src": [TURNSTILE_ORIGIN] } : {}),
    ...(providersMap ? { "frame-src": [GOOGLE_MAPS_ORIGIN] } : {}),
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
  };
  return Object.entries(directives)
    .map(([name, values]) => `${name} ${values.join(" ")}`)
    .join("; ");
}
