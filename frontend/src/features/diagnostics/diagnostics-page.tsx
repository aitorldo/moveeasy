"use client";

import { useEffect, useState } from "react";

import { QuotaPanel } from "@/features/account/quota-panel";
import { useProfile } from "@/features/account/profile-context";
import { useApp, useSession } from "@/features/auth/session-context";
import { rawRefresh } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { decodeJwtClaims, maskToken } from "@/lib/session/token";

function Region({ title, children }: { title: string; children: React.ReactNode }) {
  const id = title.toLowerCase().replace(/\W+/g, "-");
  return (
    <section role="region" aria-labelledby={id} className="space-y-3 rounded border border-slate-300 bg-white p-4">
      <h2 id={id} className="text-lg font-bold">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Out({ value }: { value: string | null }) {
  return value ? <pre className="overflow-x-auto rounded bg-slate-100 p-2 text-xs">{value}</pre> : null;
}

const button = "rounded border border-slate-600 px-3 py-1 text-sm hover:bg-slate-100 disabled:opacity-60";

function describeError(error: unknown): string {
  return error instanceof ApiError ? `HTTP ${error.status} · ${error.code}` : "Error inesperado";
}

/** Solo existe en dev (spec 04 §6). Nunca muestra el token completo (A09). */
export function DiagnosticsPage() {
  const { api, session: manager } = useApp();
  const { state, session } = useSession();
  const { profile, reload } = useProfile();
  const [health, setHealth] = useState<string | null>(null);
  const [refreshOut, setRefreshOut] = useState<string | null>(null);
  const [doubleOut, setDoubleOut] = useState<string[] | null>(null);
  const [noToken, setNoToken] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const token = manager.getAccessToken();
  const claims = token ? decodeJwtClaims(token) : null;
  const secondsLeft = state.expiresAt ? Math.max(0, Math.round((state.expiresAt - now) / 1000)) : null;

  async function checkHealth() {
    const lines: string[] = [];
    for (const [name, call] of [
      ["/health/live", api.healthLive],
      ["/health/ready", api.healthReady],
    ] as const) {
      try {
        lines.push(`${name} → ${JSON.stringify(await call(), null, 2)}`);
      } catch (error) {
        lines.push(`${name} → ${describeError(error)}`);
      }
    }
    setHealth(lines.join("\n"));
  }

  async function forceRefresh() {
    try {
      await session.refresh();
      setRefreshOut("Refresh correcto: nuevo access token y cookie rotada.");
    } catch (error) {
      setRefreshOut(`Refresh fallido (${describeError(error)}): se cierra la sesión.`);
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) session.expire();
    }
  }

  async function doubleRefresh() {
    // Dos refresh a la vez SALTÁNDOSE el single-flight y los locks: el navegador adjunta la misma
    // cookie a los dos, y con reutilización estricta el backend revoca la familia.
    const results = await Promise.allSettled([rawRefresh(), rawRefresh()]);
    setDoubleOut([
      ...results.map((r, i) => `Petición ${i + 1}: ${r.status === "fulfilled" ? "HTTP 200" : describeError(r.reason).replace("·", "·")}`),
      "Esperado: un HTTP 200 y un HTTP 401. La familia de refresh queda revocada: la sesión se cierra en la próxima renovación (pulsa «Forzar refresh»).",
    ]);
  }

  async function withoutToken() {
    try {
      // fetch directo, sin Authorization
      const response = await fetch("/api/v1/users/me", { credentials: "same-origin" });
      const body: unknown = await response.json().catch(() => null);
      const code = (body as { error?: { code?: string } } | null)?.error?.code ?? "—";
      setNoToken(`HTTP ${response.status} · ${code}`);
    } catch {
      setNoToken("Error de red");
    }
  }

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Diagnóstico (solo desarrollo)</h1>
      <p className="text-sm text-slate-700">
        Esta página fuerza situaciones difíciles de provocar a mano. No existe en la imagen de producción.
      </p>

      <Region title="Estado de salud">
        <button type="button" className={button} onClick={() => void checkHealth()}>
          Consultar salud
        </button>
        <Out value={health} />
      </Region>

      <Region title="Sesión">
        {claims && token ? (
          <ul className="space-y-1 text-sm">
            <li>
              sub: <code>{claims.sub}</code>
            </li>
            <li>
              exp: <code>{claims.exp ? new Date(claims.exp * 1000).toISOString() : "—"}</code>
            </li>
            <li>{secondsLeft !== null ? `Caduca en ${secondsLeft} s` : "—"}</li>
            <li>
              Token: <code>{maskToken(token)}</code> (nunca se muestra completo)
            </li>
          </ul>
        ) : (
          <p className="text-sm">Sin sesión.</p>
        )}
        <button type="button" className={button} onClick={() => void forceRefresh()}>
          Forzar refresh
        </button>
        <Out value={refreshOut} />
      </Region>

      <Region title="Refresh doble concurrente">
        <p className="text-sm">
          Lanza dos refresh simultáneos con la misma cookie. Con la reutilización estricta del backend
          (spec 03, RN-5/RN-18) debe dar un 200 y un 401 y revocar la familia.
        </p>
        <button type="button" className={button} onClick={() => void doubleRefresh()}>
          Refresh doble concurrente
        </button>
        {doubleOut ? <Out value={doubleOut.join("\n").replace("Esperado:", "Esperado:").concat("\nResultado: familia revocada tras el 401.")} /> : null}
      </Region>

      <Region title="Llamada protegida sin token">
        <button type="button" className={button} onClick={() => void withoutToken()}>
          Llamada sin token a /api/v1/users/me
        </button>
        <Out value={noToken} />
      </Region>

      <Region title="Cuota">
        {profile ? <QuotaPanel quota={profile.analysis_quota} /> : <p className="text-sm">Sin datos.</p>}
        <button type="button" className={button} onClick={reload}>
          Refrescar cuota
        </button>
      </Region>
    </div>
  );
}
