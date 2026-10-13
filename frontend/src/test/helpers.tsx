import { render } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactElement } from "react";

import { createApp, type App } from "@/lib/app";
import { AppProvider } from "@/features/auth/session-context";
import { ProfileProvider } from "@/features/account/profile-context";
import { RequireAuth } from "@/features/auth/require-auth";
import { MoveFlowProvider } from "@/features/navigation/move-flow-provider";
import { NavigationGuardProvider } from "@/features/navigation/navigation-guard";
import { ProposalProvider } from "@/features/proposals/proposal-context";
import { ORIGIN, server } from "./server";

import { nav, router } from "./nav-mock";

export { nav, router };

export const TOKEN = { access_token: "tok-1", token_type: "bearer", expires_in: 900 };
export const errorBody = (code: string) => ({ error: { code, message: "texto crudo del servidor" } });

export function resetNav() {
  router.push.mockClear();
  router.replace.mockClear();
  nav.pathname = "/";
  nav.search = "";
}

/** Sesión anónima: el refresh del arranque da 401. */
export function anonymous() {
  server.use(
    http.post(`${ORIGIN}/api/v1/auth/refresh`, () =>
      HttpResponse.json(errorBody("INVALID_REFRESH_TOKEN"), { status: 401 }),
    ),
  );
}

/** Sesión viva: el refresh del arranque da un token. */
export function loggedIn() {
  server.use(http.post(`${ORIGIN}/api/v1/auth/refresh`, () => HttpResponse.json(TOKEN)));
}

export const apps: App[] = [];
export function renderWithApp(ui: ReactElement, app: App = createApp()) {
  apps.push(app);
  return { app, ...render(<AppProvider app={app}>{ui}</AppProvider>) };
}

export const PROFILE = {
  id: "u1",
  email: "ana@example.com",
  created_at: "2026-10-01T10:00:00Z",
  analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" },
};

/**
 * Pantalla privada con la guardia de rutas real, sesión viva (el refresh del arranque da token) y
 * los proveedores de la app (aviso al salir y propuestas en memoria). `profile` añade el perfil y
 * la cuota (GET /users/me) para las pantallas que analizan fotos.
 */
export function renderPrivate(ui: ReactElement, options: { app?: App; profile?: boolean } = {}) {
  const app = options.app ?? createApp();
  loggedIn();
  if (options.profile) server.use(http.get(`${ORIGIN}/api/v1/users/me`, () => HttpResponse.json(PROFILE)));
  apps.push(app);
  const body = options.profile ? <ProfileProvider>{ui}</ProfileProvider> : ui;
  return {
    app,
    ...render(
      <AppProvider app={app}>
        <NavigationGuardProvider>
          <ProposalProvider>
            <RequireAuth>{body}</RequireAuth>
          </ProposalProvider>
        </NavigationGuardProvider>
      </AppProvider>,
    ),
  };
}

export const API = `${ORIGIN}/api/v1`;

/**
 * Pantalla de una mudanza con el `MoveFlowProvider` real (spec 13): el perfil se carga una vez ahí y
 * las pantallas lo leen. Igual que `renderPrivate`, con sesión viva y la guardia de cambios sin guardar.
 */
export function renderMovePage(ui: ReactElement, moveId: string, options: { app?: App } = {}) {
  const app = options.app ?? createApp();
  loggedIn();
  apps.push(app);
  return {
    app,
    ...render(
      <AppProvider app={app}>
        <NavigationGuardProvider>
          <ProposalProvider>
            <RequireAuth>
              <MoveFlowProvider moveId={moveId}>{ui}</MoveFlowProvider>
            </RequireAuth>
          </ProposalProvider>
        </NavigationGuardProvider>
      </AppProvider>,
    ),
  };
}
