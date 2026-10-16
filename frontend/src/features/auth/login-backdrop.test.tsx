/** Spec 14a §5.2–5.3: fondo decorativo y scrim con opacidad mínima (axe no mide texto sobre imagen). */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LoginBackdrop } from "./login-backdrop";

/** Opacidades (en %) de una utilidad `<prefijo>-blue-950/NN` presente en las clases. */
function opacity(classes: string, utility: string): number {
  const match = new RegExp(`(?:^|\\s)${utility}-blue-950/(\\d+)(?:\\s|$)`).exec(classes);
  if (!match) throw new Error(`Falta ${utility}-blue-950/NN en: ${classes}`);
  return Number(match[1]);
}

describe("LoginBackdrop (spec 14a)", () => {
  it("la imagen es decorativa, del mismo origen y sin style ni data:", () => {
    const { container } = render(<LoginBackdrop />);
    const img = container.querySelector("img");
    expect(img).toHaveAttribute("alt", "");
    expect(img).toHaveAttribute("src", "/images/login-hero-full.webp");
    expect(img).toHaveAttribute("width", "1376");
    expect(img).toHaveAttribute("height", "768");
    expect(img).toHaveAttribute("fetchpriority", "high");
    expect(img?.closest("[aria-hidden='true']")).not.toBeNull();
    expect(container.firstElementChild).toHaveClass("bg-blue-950"); // fallback si la foto no carga
    expect(container.firstElementChild).toHaveAttribute("data-surface", "dark");
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
    expect(container.innerHTML).not.toContain("data:");
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("no contiene texto: la marca y la bienvenida no van en el fondo", () => {
    const { container } = render(<LoginBackdrop />);
    expect(container.textContent).toBe("");
  });

  it("scrim ≥ 0.70 en la zona con texto (≥ 0.75 bajo el subtítulo) y ≈ 0.25–0.35 a la derecha", () => {
    render(<LoginBackdrop />);
    const classes = screen.getByTestId("login-scrim").className;
    expect(opacity(classes, "bg")).toBeGreaterThanOrEqual(72); // móvil: uniforme
    expect(opacity(classes, "lg:from")).toBeGreaterThanOrEqual(75);
    expect(opacity(classes, "lg:via")).toBeGreaterThanOrEqual(75);
    expect(classes).toContain("lg:via-55%"); // el 75 % cubre toda la zona de texto (≤ 55 % del ancho)
    expect(opacity(classes, "lg:to")).toBeGreaterThanOrEqual(25);
    expect(opacity(classes, "lg:to")).toBeLessThanOrEqual(35);
  });
});
