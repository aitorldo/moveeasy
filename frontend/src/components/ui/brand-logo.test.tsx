/** Spec 14b-bis §3, §5: BrandLogo. */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { BrandLogo, BrandMark } from "./brand-logo";

describe("BrandLogo (spec 14b-bis)", () => {
  it("full: nombre accesible «MoveEasy», SVG del mismo origen y proporción 592:189", () => {
    render(<BrandLogo />);
    const img = screen.getByRole("img", { name: "MoveEasy" });
    expect(img).toHaveAttribute("src", "/images/brand/moveeasy-logo.svg");
    expect(img).toHaveAttribute("width", "592");
    expect(img).toHaveAttribute("height", "189");
    expect(img).not.toHaveAttribute("style");
  });

  it("onDark usa la versión para fondos oscuros", () => {
    render(<BrandLogo onDark width={200} />);
    const img = screen.getByRole("img", { name: "MoveEasy" });
    expect(img).toHaveAttribute("src", "/images/brand/moveeasy-logo-on-dark.svg");
    expect(img).toHaveAttribute("width", "200");
    expect(img).toHaveAttribute("height", "64");
  });

  it("full no baja de 140 px de ancho (el eslogan dejaría de leerse)", () => {
    render(<BrandLogo width={80} />);
    expect(screen.getByRole("img")).toHaveAttribute("width", "140");
  });

  it("mark: proporción 172:152, mínimo 24 px y mismo fichero sobre claro y oscuro", () => {
    const { container, rerender } = render(<BrandLogo variant="mark" width={86} />);
    const img = container.querySelector("img");
    expect(img).toHaveAttribute("src", "/images/brand/moveeasy-mark.svg");
    expect(img).toHaveAttribute("width", "86");
    expect(img).toHaveAttribute("height", "76");
    rerender(<BrandLogo variant="mark" width={10} onDark />);
    expect(container.querySelector("img")).toHaveAttribute("width", "24");
    expect(container.querySelector("img")).toHaveAttribute("src", "/images/brand/moveeasy-mark.svg");
  });

  it("decorative: alt vacío y aria-hidden, sin nombre accesible", () => {
    const { container } = render(<BrandLogo variant="mark" decorative className="h-6" />);
    const img = container.querySelector("img");
    expect(img).toHaveAttribute("alt", "");
    expect(img).toHaveAttribute("aria-hidden", "true");
    expect(img).toHaveClass("h-6");
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("BrandMark: símbolo decorativo sin <img> ni style, con el tamaño de className", () => {
    const { container } = render(<BrandMark className="h-8 w-9" />);
    const mark = container.firstElementChild;
    expect(mark).toHaveAttribute("aria-hidden", "true");
    expect(mark).toHaveClass("brand-mark", "h-8", "w-9");
    expect(mark).not.toHaveAttribute("style");
    expect(container.querySelector("img")).toBeNull();
  });
});
