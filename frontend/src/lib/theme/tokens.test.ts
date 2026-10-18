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
    ["blue-900", "brand-soft"], // 14b-bis: enlaces y pastillas sobre el fondo suave
    ["ink-muted", "brand-soft"],
    ["blue-300", "blue-950"], // 14b-bis: azul claro de marca sobre navy
    ["blue-100", "blue-950"], // subtítulo del login sobre el navy del scrim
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

  it("paleta de marca (14b-bis): valores de la hoja de marca y #6174BB fuera de los tokens de texto", () => {
    expect(resolve("blue-800")).toBe("#2863eb");
    expect(resolve("blue-900")).toBe("#1d4ed8");
    expect(resolve("blue-950")).toBe("#0f2d5b");
    expect(resolve("blue-300")).toBe("#89cbfd");
    expect(resolve("brand-soft")).toBe("#eef4ff");
    expect(resolve("ink-muted")).toBe("#475673"); // el texto secundario NO es #6174BB (4,4:1)
    expect(css.toLowerCase()).not.toContain("#6174bb");
    for (const old of ["#1d5fd6", "#1648a8", "#0f2554", "#e1ecff"]) expect(css.toLowerCase()).not.toContain(old);
  });

  it("texto del login sobre el scrim ≥ 0,75 incluso con la peor foto posible (blanco puro debajo)", () => {
    const mix = (alpha: number) => {
      const navy = resolve("blue-950");
      const channel = (i: number) => Math.round(parseInt(navy.slice(i, i + 2), 16) * alpha + 255 * (1 - alpha));
      return `#${[1, 3, 5].map((i) => channel(i).toString(16).padStart(2, "0")).join("")}`;
    };
    const worst = mix(0.75);
    tokens.set("scrim-worst", worst);
    expect(contrast("surface", "scrim-worst")).toBeGreaterThanOrEqual(4.5); // titular y marca en blanco
    expect(contrast("blue-100", "scrim-worst")).toBeGreaterThanOrEqual(4.5); // subtítulo
    expect(contrast("blue-200", "scrim-worst")).toBeGreaterThanOrEqual(3); // línea 2 del titular (texto grande)
    tokens.delete("scrim-worst");
  });

  it("el foco global usa blue-900 y blanco sobre superficies oscuras, nunca naranja", () => {
    expect(css).toMatch(/:focus-visible\s*{[^}]*outline:\s*3px solid var\(--color-blue-900\)/);
    // 14m: el blanco del foco sobre superficies oscuras sale del token --color-surface (antes un hex literal), que sigue siendo #ffffff
    expect(css).toMatch(/\[data-surface="dark"\][^{]*{[^}]*outline-color:\s*var\(--color-surface\)/);
    expect(css).toMatch(/--color-surface:\s*#ffffff;/);
    expect(css.toLowerCase()).not.toContain("#f5a524");
  });
});
