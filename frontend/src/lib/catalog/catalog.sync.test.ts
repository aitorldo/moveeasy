/**
 * El catálogo del frontend (generado) debe coincidir con data/volume_catalog.json. Corre también
 * en el job `web` del CI (el checkout incluye data/). Si falta el fichero fuente en CI, FALLA.
 */
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { CATALOG, CATALOG_VERSION } from "./catalog.generated";

const source = resolve(dirname(fileURLToPath(import.meta.url)), "../../../../data/volume_catalog.json");

describe("catálogo generado", () => {
  it("test_generated_catalog_matches_backend_data", () => {
    if (!existsSync(source)) {
      if (process.env.CI) throw new Error(`En CI debe existir ${source}`);
      return; // fuera del repo completo (p. ej. el contexto de Docker) no hay nada que comparar
    }
    const backend = JSON.parse(readFileSync(source, "utf8")) as {
      version: string;
      items: { key: string; name: string; category: string; fragile: boolean; volume_m3: number }[];
    };
    expect(CATALOG_VERSION).toBe(backend.version);
    expect(CATALOG.map((i) => i.key)).toEqual(backend.items.map((i) => i.key));
    expect(CATALOG.map((i) => i.name)).toEqual(backend.items.map((i) => i.name));
    expect(CATALOG.map((i) => i.volume_m3)).toEqual(backend.items.map((i) => i.volume_m3.toFixed(2)));
    expect(CATALOG.map((i) => i.fragile)).toEqual(backend.items.map((i) => Boolean(i.fragile)));
  });

  it("tiene la clave `otro` y claves únicas", () => {
    expect(CATALOG.some((i) => i.key === "otro")).toBe(true);
    expect(new Set(CATALOG.map((i) => i.key)).size).toBe(CATALOG.length);
  });
});
