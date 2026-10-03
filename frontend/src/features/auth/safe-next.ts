const MAX_LENGTH = 2000;
const AUTH_PAGES = /^\/(login|register)(?:[/?#]|$)/;

/**
 * Destino tras el login (spec 04, CA-12): solo rutas relativas internas. Cualquier otra cosa
 * (URL absoluta, `//host`, barras invertidas, esquemas `javascript:`/`data:`, caracteres de
 * control) cae en `/`: evita el *open redirect* (A01).
 */
export function safeNext(raw: unknown): string {
  if (typeof raw !== "string") return "/";
  if (raw.length === 0 || raw.length > MAX_LENGTH) return "/";
  if (!raw.startsWith("/") || raw.startsWith("//")) return "/";
  if (/[\\\u0000-\u001f\u007f]/.test(raw)) return "/";
  let decoded = raw;
  try {
    decoded = decodeURIComponent(raw);
  } catch {
    return "/";
  }
  if (decoded.startsWith("//") || /[\\\u0000-\u001f\u007f]/.test(decoded)) return "/";
  // Debe seguir siendo del mismo origen al resolverla
  try {
    const url = new URL(raw, "http://internal.invalid");
    if (url.origin !== "http://internal.invalid") return "/";
  } catch {
    return "/";
  }
  if (AUTH_PAGES.test(raw)) return "/";
  return raw;
}
