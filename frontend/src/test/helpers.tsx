import { render } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactElement } from "react";

import { createApp, type App } from "@/lib/app";
import { AppProvider } from "@/features/auth/session-context";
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
