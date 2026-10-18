/** Spec 14c §3: Cuenta como cuadrícula de tarjetas por container query, con los textos y flujos de siempre. */
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { AppProvider } from "@/features/auth/session-context";
import { RequireAuth } from "@/features/auth/require-auth";
import { createApp } from "@/lib/app";
import { seriousViolations } from "@/test/axe";
import { ORIGIN, server } from "@/test/server";
import { apps, loggedIn, resetNav } from "@/test/helpers";
import { AccountPage } from "./account-page";
import { ProfileProvider } from "./profile-context";

beforeEach(() => {
  resetNav();
  loggedIn();
  server.use(
    http.get(`${ORIGIN}/api/v1/users/me`, () =>
      HttpResponse.json({ id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } }),
    ),
  );
});
afterEach(() => apps.splice(0).forEach((a) => a.session.dispose()));

function renderPage() {
  const app = createApp();
  apps.push(app);
  return render(
    <AppProvider app={app}>
      <RequireAuth>
        <ProfileProvider>
          <AccountPage />
        </ProfileProvider>
      </RequireAuth>
    </AppProvider>,
  );
}

describe("AccountPage: tarjetas (spec 14c)", () => {
  it("14c AC: la cuadrícula es un container query (1 columna por defecto, 2 desde ≈ 640 px de contenedor)", async () => {
    const { container } = renderPage();
    await screen.findByText("ana@example.com");
    const grid = container.querySelector(".\\@container > .grid");
    expect(grid).not.toBeNull();
    expect(grid!.className).toContain("@min-[640px]:grid-cols-2");
    expect(grid!.querySelectorAll(":scope > *")).toHaveLength(4); // Perfil, cuota, sesión, zona de peligro
  });

  it("14c AC: los dos botones son objetivos de ≥ 44 px (min-h-11) con icono decorativo y el mismo nombre accesible", async () => {
    renderPage();
    for (const name of ["Cerrar sesión", "Borrar mi cuenta"]) {
      const button = await screen.findByRole("button", { name });
      expect(button).toHaveClass("min-h-11");
      expect(button.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    }
  });

  it("14c AC: la barra de cuota sigue siendo semántica y la página no tiene violaciones axe graves", async () => {
    const { container } = renderPage();
    expect(await screen.findByRole("progressbar", { name: "Análisis usados hoy" })).toHaveAttribute("value", "3");
    expect(await seriousViolations(container)).toEqual([]);
  });
});
