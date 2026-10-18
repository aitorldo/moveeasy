/** Spec 14b §4–5: imagen decorativa y presupuesto de peso del pack de renders. */
import { render, screen } from "@testing-library/react";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { DecorativeImage } from "./decorative-image";

describe("DecorativeImage (spec 14b)", () => {
  it("emite alt vacío, aria-hidden, width/height, lazy y decoding async; no se anuncia", () => {
    const { container } = render(<DecorativeImage name="boxes-pile" width={240} height={160} />);
    const img = container.querySelector("img");
    expect(img).toHaveAttribute("src", "/images/renders/boxes-pile.webp");
    expect(img).toHaveAttribute("alt", "");
    expect(img).toHaveAttribute("aria-hidden", "true");
    expect(img).toHaveAttribute("width", "240");
    expect(img).toHaveAttribute("height", "160");
    expect(img).toHaveAttribute("loading", "lazy");
    expect(img).toHaveAttribute("decoding", "async");
    expect(img).not.toHaveAttribute("style");
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("priority carga con eager", () => {
    const { container } = render(<DecorativeImage name="lamp" width={56} height={56} priority />);
    expect(container.querySelector("img")).toHaveAttribute("loading", "eager");
  });

  it("los renders se funden con mix-blend-multiply, salvo room-living (fondo propio)", () => {
    const { container, rerender } = render(<DecorativeImage name="lamp" width={100} height={100} className="h-20" />);
    expect(container.querySelector("img")).toHaveClass("mix-blend-multiply", "h-20");
    rerender(<DecorativeImage name="room-living" width={400} height={300} />);
    expect(container.querySelector("img")).not.toHaveClass("mix-blend-multiply");
  });

  it("una ilustración SVG (ruta con carpeta) se sirve de /images/ y no lleva multiply", () => {
    const { container } = render(<DecorativeImage name="illustrations/route.svg" width={200} height={120} />);
    const img = container.querySelector("img");
    expect(img).toHaveAttribute("src", "/images/illustrations/route.svg");
    expect(img).not.toHaveClass("mix-blend-multiply");
  });
});

describe("ilustraciones de marca (spec 14b-bis §4)", () => {
  it("hero-move, next-action y brand-illustration se sirven de public/images/brand, sin multiply ni style", () => {
    for (const file of ["hero-move.webp", "next-action.webp", "brand-illustration.webp"]) {
      const { container, unmount } = render(<DecorativeImage name={`brand/${file}`} width={100} height={40} />);
      const img = container.querySelector("img");
      expect(img).toHaveAttribute("src", `/images/brand/${file}`);
      expect(img).toHaveAttribute("alt", "");
      expect(img).toHaveAttribute("aria-hidden", "true");
      expect(img).not.toHaveClass("mix-blend-multiply"); // llevan fondo azul claro propio
      expect(img).not.toHaveAttribute("style");
      unmount();
    }
  });

  it("public/images/brand pesa ≤ 150 KB en total", () => {
    const dir = resolve(process.cwd(), "public/images/brand");
    const total = readdirSync(dir).reduce((sum, f) => sum + statSync(resolve(dir, f)).size, 0);
    expect(readdirSync(dir).length).toBe(8); // 3 SVG de logotipo, icono de 96 px, 3 ilustraciones y el icono del asistente
    expect(total).toBeLessThanOrEqual(150 * 1024);
  });
});

describe("icono del asistente (spec 14l §3)", () => {
  const svg = readFileSync(resolve(process.cwd(), "public/images/brand/assistant-icon.svg"), "utf8");

  it("es un SVG ligero, sin scripts, estilos ni manejadores, y sin imágenes externas ni data:", () => {
    expect(Buffer.byteLength(svg)).toBeLessThanOrEqual(2 * 1024);
    expect(svg).toMatch(/viewBox="0 0 96 96"/);
    expect(svg).not.toMatch(/<script|<style|\son\w+=|style=|href=|data:/i);
  });

  it("el render antiguo robot.webp ya no existe (sin huérfanos)", () => {
    expect(readdirSync(resolve(process.cwd(), "public/images/renders"))).not.toContain("robot.webp");
  });
});

describe("presupuesto de peso de las imágenes decorativas (spec 14b §4.1)", () => {
  const dir = resolve(process.cwd(), "public/images/renders");
  const files = readdirSync(dir);
  const size = (f: string) => statSync(resolve(dir, f)).size;

  it("solo hay renders WebP", () => {
    expect(files.length).toBeGreaterThan(0);
    for (const f of files) expect(f, f).toMatch(/\.webp$/);
  });

  it("el pack completo pesa ≤ 400 KB", () => {
    const total = files.reduce((sum, f) => sum + size(f), 0);
    expect(total).toBeLessThanOrEqual(400 * 1024);
  });

  it("ningún render pesa más de 150 KB (tope de imágenes decorativas por pantalla)", () => {
    for (const f of files) expect(size(f), f).toBeLessThanOrEqual(150 * 1024);
  });
});
