/** Utilidades de token SIN verificación de firma: solo para mostrar (diagnóstico). */

export interface TokenClaims {
  sub?: string;
  exp?: number;
}

export function decodeJwtClaims(token: string): TokenClaims | null {
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  try {
    const padded = (parts[1] ?? "").replace(/-/g, "+").replace(/_/g, "/");
    const json = new TextDecoder().decode(
      Uint8Array.from(atob(padded), (c) => c.charCodeAt(0)),
    );
    const payload: unknown = JSON.parse(json);
    if (typeof payload !== "object" || payload === null || Array.isArray(payload)) return null;
    const { sub, exp } = payload as Record<string, unknown>;
    const claims: TokenClaims = {};
    if (typeof sub === "string") claims.sub = sub;
    if (typeof exp === "number") claims.exp = exp;
    return claims;
  } catch {
    return null;
  }
}

/** Para mostrar que hay token sin revelarlo: nunca el token completo (A09). */
export function maskToken(token: string): string {
  return token.length < 16 ? "…" : `${token.slice(0, 6)}…${token.slice(-4)}`;
}
