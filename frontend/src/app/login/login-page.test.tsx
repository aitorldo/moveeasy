/** Spec 14a §5 y §6: el login conserva roles y textos; la bienvenida es texto HTML real fuera de la imagen. */
import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { seriousViolations } from "@/test/axe";
import { anonymous, apps, renderWithApp, resetNav } from "@/test/helpers";
import LoginPage from "./page";

beforeEach(() => {
  resetNav();
  anonymous();
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

async function renderLogin() {
  const ui = await LoginPage({ searchParams: Promise.resolve({}) });
  return renderWithApp(ui);
}

describe("pantalla de login (spec 14a)", () => {
  it("un único h1, el formulario y el enlace de registro conservan roles y textos", async () => {
    await renderLogin();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1, name: "Iniciar sesión" })).toBeInTheDocument();
    expect(screen.queryAllByRole("heading", { level: 2 })).toHaveLength(0);
    expect(screen.getByRole("form", { name: "Iniciar sesión" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Contraseña")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Entrar" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Crear cuenta" })).toHaveAttribute("href", "/register");
    expect(screen.queryAllByRole("main")).toHaveLength(0); // el <main> único lo pone AppShell
  });

  it("la bienvenida es texto real en <p>, no es un encabezado y no va en una imagen", async () => {
    const { container } = await renderLogin();
    const title = screen.getByText("Tu mudanza,");
    expect(title.closest("p")).not.toBeNull();
    expect(screen.getByText("más fácil que nunca").closest("p")).toHaveClass("font-extrabold");
    expect(screen.getByText("más fácil que nunca")).toHaveClass("text-blue-200");
    expect(screen.getByText(/Con la ayuda de la IA, planifica, organiza y controla cada paso de tu mudanza\./).tagName).toBe("P");
    expect(container.querySelector("img")).toBeNull(); // la imagen vive en el fondo de AppShell
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
  });

  it("no hay violaciones axe serious/critical", async () => {
    const { container } = await renderLogin();
    expect(await seriousViolations(container)).toEqual([]);
  });
});
