import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProfileProvider } from "@/features/account/profile-context";
import { RequireAuth } from "@/features/auth/require-auth";
import { AppProvider } from "@/features/auth/session-context";
import { createApp } from "@/lib/app";
import { seriousViolations } from "@/test/axe";
import { apps, errorBody, resetNav, router } from "@/test/helpers";
import { ORIGIN, server } from "@/test/server";
import { DiagnosticsPage } from "./diagnostics-page";

const b64 = (o: unknown) => btoa(JSON.stringify(o)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const FUTURE = Math.floor(Date.now() / 1000) + 600;
const ACCESS = `${b64({ alg: "HS256" })}.${b64({ sub: "user-123", exp: FUTURE, iss: "moveeasy", aud: "api", type: "access" })}.firma-secreta-larga`;
const TOKEN = { access_token: ACCESS, token_type: "bearer", expires_in: 900 };
const ME = `${ORIGIN}/api/v1/users/me`;
const REFRESH = `${ORIGIN}/api/v1/auth/refresh`;

const profile = (used = 3) => ({
  id: "u1",
  email: "ana@example.com",
  created_at: "2026-10-01T10:00:00Z",
  analysis_quota: { limit: 20, used, resets_at: "2026-10-04T00:00:00Z" },
});

beforeEach(() => {
  resetNav();
  server.use(http.post(REFRESH, () => HttpResponse.json(TOKEN)), http.get(ME, () => HttpResponse.json(profile())));
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

function renderPage() {
  const app = createApp();
  apps.push(app);
  render(
    <AppProvider app={app}>
      <RequireAuth>
        <ProfileProvider>
          <DiagnosticsPage />
        </ProfileProvider>
      </RequireAuth>
    </AppProvider>,
  );
  return app;
}

describe("estado de salud", () => {
  it("muestra la respuesta de /health/live y /health/ready", async () => {
    server.use(
      http.get(`${ORIGIN}/health/live`, () => HttpResponse.json({ status: "ok", version: "0.1.0", environment: "dev" })),
      http.get(`${ORIGIN}/health/ready`, () => HttpResponse.json({ status: "ready" })),
    );
    const u = userEvent.setup();
    renderPage();
    await u.click(await screen.findByRole("button", { name: /consultar salud/i }));
    expect(await screen.findByText(/"environment": "dev"/)).toBeInTheDocument();
    expect(screen.getByText(/"status": "ready"/)).toBeInTheDocument();
  });

  it("con la BD parada /health/ready da 503 y se muestra", async () => {
    server.use(
      http.get(`${ORIGIN}/health/live`, () => HttpResponse.json({ status: "ok", version: "0.1.0", environment: "dev" })),
      http.get(`${ORIGIN}/health/ready`, () => HttpResponse.json(errorBody("NOT_READY"), { status: 503 })),
    );
    const u = userEvent.setup();
    renderPage();
    await u.click(await screen.findByRole("button", { name: /consultar salud/i }));
    const region = await screen.findByRole("region", { name: /estado de salud/i });
    expect(await within(region).findByText(/503/)).toBeInTheDocument();
    expect(within(region).getByText(/NOT_READY/)).toBeInTheDocument();
  });
});

describe("sesión", () => {
  it("muestra sub y exp, la cuenta atrás y NUNCA el token completo", async () => {
    renderPage();
    const region = await screen.findByRole("region", { name: /sesión/i });
    expect(await within(region).findByText(/user-123/)).toBeInTheDocument();
    expect(within(region).getByText(new Date(FUTURE * 1000).toISOString())).toBeInTheDocument();
    expect(within(region).getByText(/caduca en \d+ s/i)).toBeInTheDocument();
    // test: el token completo (ni la firma) aparece en ninguna parte del DOM
    expect(document.body.textContent).not.toContain(ACCESS);
    expect(document.body.textContent).not.toContain("firma-secreta-larga");
    expect(document.body.innerHTML).not.toContain("firma-secreta-larga");
    expect(within(region).getByText(/…/)).toBeInTheDocument(); // token enmascarado
  });

  it("no muestra otros claims (iss, aud, type)", async () => {
    renderPage();
    const region = await screen.findByRole("region", { name: /sesión/i });
    await within(region).findByText(/user-123/);
    expect(region.textContent).not.toMatch(/moveeasy|"aud"|type/);
  });
});

describe("forzar refresh", () => {
  it("hace un refresh normal y muestra el resultado", async () => {
    let calls = 0;
    server.use(http.post(REFRESH, () => (calls++, HttpResponse.json(TOKEN))));
    const u = userEvent.setup();
    renderPage();
    await screen.findByText(/user-123/);
    const before = calls;
    await u.click(screen.getByRole("button", { name: /forzar refresh/i }));
    expect(await screen.findByText(/refresh correcto/i)).toBeInTheDocument();
    expect(calls).toBe(before + 1);
  });

  it("si el refresh falla (401) la sesión se cierra y vuelve a /login", async () => {
    const u = userEvent.setup();
    renderPage();
    await screen.findByText(/user-123/);
    server.use(http.post(REFRESH, () => HttpResponse.json(errorBody("INVALID_REFRESH_TOKEN"), { status: 401 })));
    await u.click(screen.getByRole("button", { name: /forzar refresh/i }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2F"));
  });
});

describe("refresh doble concurrente (spec 03, RN-5/RN-18)", () => {
  it("lanza dos refresh simultáneos con el mismo cookie y muestra un 200 y un 401", async () => {
    const calls: number[] = [];
    const u = userEvent.setup();
    renderPage();
    await screen.findByText(/user-123/);
    let seen = 0;
    server.use(
      http.post(REFRESH, async () => {
        const n = ++seen;
        calls.push(n);
        // backend estricto: el segundo con la misma cookie es una reutilización
        return n === 1 ? HttpResponse.json(TOKEN) : HttpResponse.json(errorBody("INVALID_REFRESH_TOKEN"), { status: 401 });
      }),
    );
    await u.click(screen.getByRole("button", { name: /refresh doble concurrente/i }));
    const region = await screen.findByRole("region", { name: /refresh doble concurrente/i });
    await within(region).findByText(/HTTP 200/);
    expect(within(region).getByText(/HTTP 401/)).toBeInTheDocument();
    expect(calls).toHaveLength(2); // saltándose el single-flight: dos peticiones reales
    expect(within(region).getByText(/familia revocada/i)).toBeInTheDocument();
  });
});

describe("llamada protegida sin token", () => {
  it("pide /api/v1/users/me SIN Authorization y muestra el 401", async () => {
    let auth: string | null = "no-llamado";
    server.use(
      http.get(ME, ({ request }) => {
        auth = request.headers.get("authorization");
        return auth ? HttpResponse.json(profile()) : HttpResponse.json(errorBody("UNAUTHORIZED"), { status: 401 });
      }),
    );
    const u = userEvent.setup();
    renderPage();
    await screen.findByText(/user-123/);
    auth = "no-llamado";
    await u.click(screen.getByRole("button", { name: /llamada sin token/i }));
    expect(await screen.findByText(/HTTP 401/)).toBeInTheDocument();
    expect(auth).toBeNull();
  });
});

describe("cuota", () => {
  it("muestra la cuota y permite refrescarla", async () => {
    let used = 3;
    server.use(http.get(ME, () => HttpResponse.json(profile(used))));
    const u = userEvent.setup();
    renderPage();
    const region = await screen.findByRole("region", { name: /cuota/i });
    expect(await within(region).findByText(/3 de 20/)).toBeInTheDocument();
    used = 7;
    await u.click(within(region).getByRole("button", { name: /refrescar/i }));
    expect(await within(region).findByText(/7 de 20/)).toBeInTheDocument();
  });
});

describe("página", () => {
  it("test_diagnostics_page_is_404_when_disabled: sin la variable de build la ruta no existe", async () => {
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "");
    const { default: Page } = await import("@/app/(private)/diagnostics/page");
    expect(() => Page()).toThrow(/NEXT_HTTP_ERROR_FALLBACK;404|NEXT_NOT_FOUND/);
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "true");
    expect(() => Page()).not.toThrow();
    vi.unstubAllEnvs();
  });

  it("no tiene violaciones axe serious/critical", async () => {
    renderPage();
    await screen.findByText(/user-123/);
    expect(await seriousViolations(document.body)).toEqual([]);
  });
});
