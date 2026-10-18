/**
 * Guardia de la paleta (spec 14m §6): ninguna clase de paleta cruda (amber/green/red y otras familias de Tailwind) ni hex literal fuera de
 * los tokens de `globals.css`. Los colores salen de los tokens (`danger`, `ok`, `warn`, `blue-*` de marca, `slate-*`, `line`, `canvas`…).
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { describe, expect, it } from "vitest";

const SRC = resolve(process.cwd(), "src");
const SKIP_DIR = new Set(["generated"]);

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return SKIP_DIR.has(name) ? [] : sources(path);
    return /\.(tsx?|css)$/.test(name) && !/\.test\.tsx?$/.test(name) && !/\.generated\./.test(name) ? [path] : [];
  });
}

const FILES = sources(SRC);
const rel = (p: string) => relative(SRC, p).split("\\").join("/");

// Familias de la paleta de Tailwind que NO son tokens del proyecto (slate y blue están redefinidas como escala de marca)
const RAW_FAMILIES = "amber|green|red|yellow|emerald|rose|orange|lime|teal|cyan|sky|indigo|violet|purple|fuchsia|pink|gray|zinc|neutral|stone";
const RAW_CLASS = new RegExp(
  `(?:^|[^\\w-])(?:[\\w:-]*:)?(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|accent|decoration|placeholder|shadow|caret)-(?:${RAW_FAMILIES})-\\d{2,3}\\b`,
);
const HEX = /#[0-9a-fA-F]{3,8}\b/;

/** Únicas excepciones con hex: la definición de los tokens y el lienzo (canvas) que aplana imágenes con transparencia sobre blanco. */
function hexAllowed(path: string, line: string): boolean {
  if (rel(path) === "app/globals.css") return /^\s*--color-[\w-]+:\s*#[0-9a-fA-F]{3,8};/.test(line);
  if (rel(path) === "lib/photo/browser.ts") return /fillStyle\s*=\s*"#ffffff"/.test(line); // API de canvas: no admite tokens CSS
  return false;
}

describe("guardia de la paleta (spec 14m §6)", () => {
  it("hay ficheros que revisar", () => {
    expect(FILES.length).toBeGreaterThan(100);
  });

  it("0 clases de paleta cruda (amber/green/red…) fuera de los tokens", () => {
    const found = FILES.flatMap((file) =>
      readFileSync(file, "utf8")
        .split("\n")
        .flatMap((line, i) => (RAW_CLASS.test(line) ? [`${rel(file)}:${i + 1}: ${line.trim().slice(0, 100)}`] : [])),
    );
    expect(found).toEqual([]);
  });

  it("0 hex literales fuera de la definición de tokens (y del canvas de la foto)", () => {
    const found = FILES.flatMap((file) =>
      readFileSync(file, "utf8")
        .split("\n")
        .flatMap((line, i) => (HEX.test(line) && !hexAllowed(file, line) ? [`${rel(file)}:${i + 1}: ${line.trim().slice(0, 100)}`] : [])),
    );
    expect(found).toEqual([]);
  });

  it("ningún componente usa style=… (la CSP no lo admite)", () => {
    const found = FILES.filter((f) => f.endsWith(".tsx")).flatMap((file) =>
      readFileSync(file, "utf8")
        .split("\n")
        .flatMap((line, i) => (!/^\s*(\*|\/\/|\/\*)/.test(line) && /\sstyle=\{|\sstyle="/.test(line) ? [`${rel(file)}:${i + 1}`] : [])),
    );
    expect(found).toEqual([]);
  });

  it("ningún glifo Unicode decorativo (●, ○, ✔, ⚠, 👍, 👎, ⏰, 🗓…) en los componentes: van iconos SVG o puntos CSS", () => {
    const GLYPHS = /[●○✔✓⚠⏰🗓👍👎★☆]/u;
    const found = FILES.filter((f) => f.endsWith(".tsx") || f.endsWith(".ts")).flatMap((file) =>
      readFileSync(file, "utf8")
        .split("\n")
        .flatMap((line, i) => (!/^\s*(\*|\/\/|\/\*)/.test(line) && GLYPHS.test(line) ? [`${rel(file)}:${i + 1}: ${line.trim().slice(0, 100)}`] : [])),
    );
    expect(found).toEqual([]);
  });

  it("el detector funciona: reconoce una clase cruda y un hex", () => {
    expect(RAW_CLASS.test('className="text-red-800 font-bold"')).toBe(true);
    expect(RAW_CLASS.test('className="hover:bg-amber-50"')).toBe(true);
    expect(RAW_CLASS.test('className="text-danger bg-warn-soft border-line"')).toBe(false);
    expect(HEX.test("color: #a8281f;")).toBe(true);
  });
});
