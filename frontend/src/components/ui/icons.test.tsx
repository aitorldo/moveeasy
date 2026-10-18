/** Spec 14b §5: `Icon` es SVG inline decorativo que hereda el color. */
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ICON_NAMES, Icon } from "./icons";

describe("Icon (spec 14b)", () => {
  it("renderiza un SVG decorativo: aria-hidden, focusable=false y currentColor", () => {
    const { container } = render(<Icon name="home" />);
    const svg = container.querySelector("svg");
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(svg).toHaveAttribute("focusable", "false");
    expect(svg).toHaveAttribute("stroke", "currentColor");
    expect(svg).toHaveAttribute("fill", "none");
    expect(svg).toHaveAttribute("viewBox", "0 0 24 24");
    expect(svg).toHaveClass("h-6", "w-6"); // 24 px por defecto
  });

  it("acepta className (sustituye al tamaño por defecto) y atributos del SVG", () => {
    const { container } = render(<Icon name="check" className="h-5 w-5 text-ok" data-testid="i" />);
    const svg = container.querySelector("svg");
    expect(svg).toHaveClass("h-5", "w-5", "text-ok");
    expect(svg).not.toHaveClass("h-6");
    expect(svg).toHaveAttribute("data-testid", "i");
  });

  it("incluye los 50 iconos y todos tienen contenido sin colores fijos ni estilos en línea", () => {
    expect(ICON_NAMES).toHaveLength(50);
    expect(new Set(ICON_NAMES).size).toBe(50);
    for (const name of ICON_NAMES) {
      const { container, unmount } = render(<Icon name={name} />);
      const svg = container.querySelector("svg");
      expect(svg?.children.length, name).toBeGreaterThan(0);
      expect(svg?.innerHTML, name).not.toMatch(/fill="#|stroke="#|style=/);
      expect(svg?.hasAttribute("style"), name).toBe(false);
      unmount();
    }
  });

  it("incluye los iconos que usa el mapa de la spec §3", () => {
    for (const name of ["home", "door", "box", "euro", "checklist", "pin", "house-pin", "user", "chevron-down", "chat", "bot", "sparkles", "camera", "image", "upload", "plus", "x", "check", "pencil", "trash", "download", "file", "qr", "fragile", "cube", "tag", "elevator", "users", "calendar", "eye", "eye-off", "alert", "info", "help", "menu", "lightbulb", "thumb-up", "thumb-down"] as const) {
      expect(ICON_NAMES).toContain(name);
    }
  });
});
