/**
 * Los ids de ayuda del frontend (generados) deben coincidir con data/field_help.json y con los
 * `data-help-id` / `helpId` del código. Corre también en el job `web` del CI (el checkout incluye
 * data/). Si falta el fichero fuente en CI, FALLA.
 */
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { FIELD_HELP_IDS, FIELD_HELP_VERSION } from "./field-help.generated";

const here = dirname(fileURLToPath(import.meta.url));
const source = resolve(here, "../../../../data/field_help.json");
const srcDir = resolve(here, "../..");

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return name === "assistant" ? [] : sourceFiles(path);
    return /\.tsx$/.test(name) && !name.includes(".test.") ? [path] : [];
  });
}

describe("ids de ayuda generados", () => {
  it("test_generated_field_help_matches_backend_data", () => {
    if (!existsSync(source)) {
      if (process.env.CI) throw new Error(`En CI debe existir ${source}`);
      return;
    }
    const backend = JSON.parse(readFileSync(source, "utf8")) as {
      version: string;
      routes: Record<string, { fields: { field_id: string }[] }>;
    };
    expect(FIELD_HELP_VERSION).toBe(backend.version);
    const expected = Object.fromEntries(
      Object.entries(backend.routes).map(([route, body]) => [route, body.fields.map((f) => f.field_id)]),
    );
    expect(FIELD_HELP_IDS).toEqual(expected);
  });

  it("todo data-help-id / helpId del código existe en el catálogo y viceversa", () => {
    const used = new Set<string>();
    for (const file of sourceFiles(srcDir)) {
      for (const match of readFileSync(file, "utf8").matchAll(/(?:data-help-id|helpId)="([a-z][a-z0-9_]*)"/g)) {
        used.add(match[1] as string);
      }
    }
    const catalog = new Set(Object.values(FIELD_HELP_IDS).flat());
    expect([...used].filter((id) => !catalog.has(id))).toEqual([]);
    expect([...catalog].filter((id) => !used.has(id))).toEqual([]);
  });
});
