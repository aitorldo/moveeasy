import { render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { describe, expect, it } from "vitest";

import { AppProvider } from "@/features/auth/session-context";
import { createApp } from "@/lib/app";
import { anonymous, nav } from "@/test/helpers";
import { http, HttpResponse } from "msw";
import { server, ORIGIN } from "@/test/server";
import { AppShell } from "./app-shell";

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
});
