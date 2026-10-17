/** Spec 14a §5.1: variante inmersiva de AppShell solo en /login, con la misma estructura accesible. */
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { http, HttpResponse } from "msw";

import { AppProvider } from "@/features/auth/session-context";
import { createApp } from "@/lib/app";
import { anonymous, nav } from "@/test/helpers";
import { ORIGIN, server } from "@/test/server";
import { AppShell } from "./app-shell";

beforeEach(() => {
  server.use(http.get(`${ORIGIN}/api/v1/moves`, () => HttpResponse.json([])));
  anonymous();
});

function mount(pathname: string) {
  nav.pathname = pathname;
  return render(
    <AppProvider app={createApp()}>
      <AppShell>
        <p>hola</p>
      </AppShell>
    </AppProvider>,
  );
}

describe("AppShell inmersivo (/login)", () => {
  it("en /login añade el fondo, la cabecera oscura transparente y conserva skip link, banner, main y enlace", async () => {
    const { container } = mount("/login");
    expect(await screen.findByRole("link", { name: "Saltar al contenido" })).toHaveAttribute("href", "#contenido");
    const header = screen.getByRole("banner");
    expect(header).toHaveAttribute("data-surface", "dark");
    expect(header).toHaveClass("bg-transparent");
    expect(screen.getByRole("link", { name: "MoveEasy" })).toHaveAttribute("href", "/");
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getByRole("main")).toHaveAttribute("tabindex", "-1");
    expect(container.querySelector("img[src='/images/login-hero-full.webp']")).not.toBeNull();
    expect(container.querySelector(".isolate.min-h-dvh")).not.toBeNull();
  });

  it("fuera de /login no hay fondo ni variante oscura", async () => {
    const { container } = mount("/account");
    await screen.findByRole("link", { name: "Saltar al contenido" });
    expect(screen.getByRole("banner")).not.toHaveAttribute("data-surface");
    expect(container.querySelector("img[src='/images/login-hero-full.webp']")).toBeNull();
    expect(container.querySelector(".brand-mark")).not.toBeNull(); // el símbolo de la marca sí está en la cabecera
  });
});
