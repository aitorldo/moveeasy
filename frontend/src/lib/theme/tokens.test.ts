/** Spec 14a §2: contraste WCAG de los tokens de `globals.css` (un cambio que rompa AA falla en CI). */
import { readFileSync } from "node:fs";
import { resolve as resolvePath } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(resolvePath(process.cwd(), "src/app/globals.css"), "utf8");
const theme = /@theme\s*{([\s\S]*?)\n}/.exec(css)?.[1] ?? "";

const tokens = new Map<string, string>();
for (const match of theme.matchAll(/--color-([a-z0-9-]+):\s*([^;]+);/g)) tokens.set(match[1]!, match[2]!.trim());

/** Resuelve `#rrggbb` o `var(--color-x)` (los semánticos apuntan a la escala). */
function resolve(name: string): string {
  const value = tokens.get(name);
  if (!value) throw new Error(`Falta el token --color-${name}`);
  const ref = /^var\(--color-([a-z0-9-]+)\)$/.exec(value);
  return ref ? resolve(ref[1]!) : value;
}

function luminance(hex: string): number {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [la, lb] = [luminance(resolve(a)), luminance(resolve(b))];
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

const SCALE = ["50", "100", "200", "300", "400", "500", "600", "700", "800", "900", "950"];

describe("tokens de color (spec 14a)", () => {
  it("define la escala completa blue y slate con hex válidos", () => {
    for (const family of ["blue", "slate"]) {
      for (const step of SCALE) expect(resolve(`${family}-${step}`), `${family}-${step}`).toMatch(/^#[0-9a-f]{6}$/i);
    }
  });

  it("define los estados y los semánticos", () => {
    for (const name of ["ok", "ok-soft", "warn", "warn-soft", "danger", "danger-soft", "control-border", "brand", "brand-strong", "navy", "brand-soft", "canvas", "surface", "line", "ink", "ink-muted"]) {
      expect(tokens.has(name), name).toBe(true);
    }
    expect(resolve("brand")).toBe(resolve("blue-800"));
    expect(resolve("navy")).toBe(resolve("blue-950"));
  });

  const text: [string, string][] = [
    ["ink", "canvas"],
    ["ink", "surface"],
    ["ink-muted", "surface"],
    ["ink-muted", "canvas"],
    ["surface", "blue-800"], // botón primario
    ["surface", "blue-900"], // hover
    ["blue-900", "blue-100"],
    ["ok", "ok-soft"],
    ["warn", "warn-soft"],
    ["danger", "danger-soft"],
  ];
  it.each(text)("texto %s sobre %s ≥ 4.5:1", (fg, bg) => {
    expect(contrast(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });

  const ui: [string, string][] = [
    ["control-border", "surface"],
    ["blue-900", "surface"], // foco
    ["blue-900", "canvas"],
  ];
  it.each(ui)("componente %s sobre %s ≥ 3:1", (fg, bg) => {
    expect(contrast(fg, bg)).toBeGreaterThanOrEqual(3);
  });

  it("el foco global usa blue-900 y blanco sobre superficies oscuras, nunca naranja", () => {
    expect(css).toMatch(/:focus-visible\s*{[^}]*outline:\s*3px solid var\(--color-blue-900\)/);
    expect(css).toMatch(/\[data-surface="dark"\][^{]*{[^}]*outline-color:\s*#ffffff/);
    expect(css.toLowerCase()).not.toContain("#f5a524");
  });
});
