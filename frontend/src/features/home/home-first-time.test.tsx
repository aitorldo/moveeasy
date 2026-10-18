/** Spec 14n §4 (fila 01), §6, §7: Inicio sin mudanzas con hero y «Tu mudanza en 5 pasos» ilustrado, sin interacciones nuevas. */
import { render, screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { AppShell } from "@/components/app-shell";
import { ProfileProvider } from "@/features/account/profile-context";
import { AppProvider } from "@/features/auth/session-context";
import { NavigationGuardProvider } from "@/features/navigation/navigation-guard";
import { createApp } from "@/lib/app";
import { seriousViolations } from "@/test/axe";
import { API, apps, loggedIn, PROFILE, resetNav } from "@/test/helpers";
import { server } from "@/test/server";
import { HomePage } from "./home-page";

beforeEach(() => {
  resetNav();
  localStorage.clear();
  loggedIn();
  server.use(http.get(`${API}/users/me`, () => HttpResponse.json(PROFILE)), http.get(`${API}/moves`, () => HttpResponse.json([])));
});
afterEach(() => apps.splice(0).forEach((a) => a.session.dispose()));

function mount() {
  const app = createApp();
  apps.push(app);
  return render(
    <AppProvider app={app}>
      <NavigationGuardProvider>
        <ProfileProvider>
          <AppShell>
            <HomePage />
          </AppShell>
        </ProfileProvider>
      </NavigationGuardProvider>
    </AppProvider>,
  );
}

describe("Inicio sin mudanzas: primera vez (spec 14n)", () => {
  it("14n AC: «Tu mudanza en 5 pasos» lista los 5 pasos con su render decorativo, sin enlaces ni estado nuevo", async () => {
    const { container } = mount();
    const list = await screen.findByRole("list", { name: "Tu mudanza en 5 pasos" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(5);
    expect(items[0]).toHaveTextContent("1. Datos de la mudanza");
    expect(items[4]).toHaveTextContent("5. Planificador");
    expect(within(list).queryAllByRole("link")).toHaveLength(0);
    expect(list).not.toHaveTextContent(/se activa/i);
    const art = list.querySelectorAll(".step-art");
    expect(art).toHaveLength(5);
    art.forEach((el) => expect(el).toHaveAttribute("aria-hidden", "true"));
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
  });

  it("14n AC: el hero conserva el título, el tutorial de 3 pasos y el único CTA primario", async () => {
    mount();
    expect(await screen.findByRole("heading", { level: 2, name: "Empieza tu mudanza" })).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Cómo funciona" })).getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByRole("main").querySelectorAll("[data-primary]")).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1, name: "Inicio" })).toBeInTheDocument();
  });

  it("14n §6: mientras carga la lista no se muestra el vacío ni las ilustraciones", () => {
    server.use(http.get(`${API}/moves`, () => new Promise(() => {})));
    const { container } = mount();
    expect(screen.queryByRole("heading", { name: "Empieza tu mudanza" })).toBeNull();
    expect(screen.queryByRole("list", { name: "Tu mudanza en 5 pasos" })).toBeNull();
    expect(container.querySelector(".step-art")).toBeNull();
  });

  it("14n §6: sin violaciones axe graves", async () => {
    const { container } = mount();
    await screen.findByRole("list", { name: "Tu mudanza en 5 pasos" });
    expect(await seriousViolations(container)).toEqual([]);
  });
});
