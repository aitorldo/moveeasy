import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { beforeEach, describe, expect, it } from "vitest";

import { AppProvider } from "@/features/auth/session-context";
import { NavigationGuardProvider, useUnsavedGuard } from "@/features/navigation/navigation-guard";
import { createApp } from "@/lib/app";
import { anonymous, nav } from "@/test/helpers";
import { http, HttpResponse } from "msw";
import { server, ORIGIN } from "@/test/server";
import { AppShell } from "./app-shell";

// La cabecera lista las mudanzas del usuario autenticado: sin mudanzas en estas pruebas
beforeEach(() => {
  server.use(http.get(`${ORIGIN}/api/v1/moves`, () => HttpResponse.json([])));
});

describe("AppShell (RN-13)", () => {
  it("tiene un enlace para saltar al contenido y un <main> enfocable", async () => {
    anonymous();
    render(
      <AppProvider app={createApp()}>
        <AppShell>
          <p>hola</p>
        </AppShell>
      </AppProvider>,
    );
    const skip = await screen.findByRole("link", { name: /saltar al contenido/i });
    expect(skip).toHaveAttribute("href", "#contenido");
    expect(screen.getByRole("main")).toHaveAttribute("tabindex", "-1");
  });

  it("al cargar (incluso con StrictMode) el foco NO se mueve al contenido: la primera tecla Tab llega al skip link", async () => {
    anonymous();
    nav.pathname = "/login";
    render(
      <StrictMode>
        <AppProvider app={createApp()}>
          <AppShell>
            <p>hola</p>
          </AppShell>
        </AppProvider>
      </StrictMode>,
    );
    await screen.findByRole("link", { name: /saltar al contenido/i });
    expect(screen.getByRole("main")).not.toHaveFocus();
    expect(document.body).toHaveFocus();
  });

  it("al navegar a otra ruta el foco pasa al contenido", async () => {
    server.use(http.post(`${ORIGIN}/api/v1/auth/refresh`, () => HttpResponse.json({ access_token: "t", token_type: "bearer", expires_in: 900 })));
    nav.pathname = "/";
    const app = createApp();
    const { rerender } = render(
      <AppProvider app={app}>
        <AppShell>
          <p>hola</p>
        </AppShell>
      </AppProvider>,
    );
    await screen.findByRole("main");
    nav.pathname = "/account";
    rerender(
      <AppProvider app={app}>
        <AppShell>
          <p>hola</p>
        </AppShell>
      </AppProvider>,
    );
    expect(screen.getByRole("main")).toHaveFocus();
  });

  it("con cambios sin guardar, cerrar sesión y los enlaces del menú piden confirmación (spec 06 §9)", async () => {
    let logouts = 0;
    server.use(
      http.post(`${ORIGIN}/api/v1/auth/refresh`, () => HttpResponse.json({ access_token: "t", token_type: "bearer", expires_in: 900 })),
      http.post(`${ORIGIN}/api/v1/auth/logout`, () => {
        logouts++;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    function Dirty() {
      useUnsavedGuard(true);
      return <p>propuesta sin guardar</p>;
    }
    const app = createApp();
    render(
      <AppProvider app={app}>
        <NavigationGuardProvider>
          <AppShell>
            <Dirty />
          </AppShell>
        </NavigationGuardProvider>
      </AppProvider>,
    );
    const user = userEvent.setup();
    const logout = await screen.findByRole("button", { name: "Cerrar sesión" });
    await user.click(logout);
    const dialog = await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" });
    expect(logouts).toBe(0);
    await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(logouts).toBe(0);
    await user.click(screen.getByRole("button", { name: "Cerrar sesión" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Salir sin guardar" }));
    await waitFor(() => expect(logouts).toBe(1));
  });

  it("sin cambios, cerrar sesión no pregunta nada", async () => {
    let logouts = 0;
    server.use(
      http.post(`${ORIGIN}/api/v1/auth/refresh`, () => HttpResponse.json({ access_token: "t", token_type: "bearer", expires_in: 900 })),
      http.post(`${ORIGIN}/api/v1/auth/logout`, () => {
        logouts++;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    render(
      <AppProvider app={createApp()}>
        <NavigationGuardProvider>
          <AppShell>
            <p>hola</p>
          </AppShell>
        </NavigationGuardProvider>
      </AppProvider>,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Cerrar sesión" }));
    await waitFor(() => expect(logouts).toBe(1));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
