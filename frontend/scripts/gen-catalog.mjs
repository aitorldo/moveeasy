// Genera src/lib/catalog/catalog.generated.ts desde data/volume_catalog.json (`make catalog-types`).
// SOLUCIÓN TEMPORAL (spec 04 §15.1): la imagen web se construye con el contexto frontend/ y no
// puede leer ../data, así que el fichero generado se versiona. La entrada manual de catalog_key es
// una ayuda de validación: el servidor sigue siendo la autoridad.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const source = resolve(here, "../../data/volume_catalog.json");
const target = resolve(here, "../src/lib/catalog/catalog.generated.ts");

const catalog = JSON.parse(readFileSync(source, "utf8"));
const items = catalog.items.map((i) => ({
  key: i.key,
  name: i.name,
  category: i.category,
  fragile: Boolean(i.fragile),
  volume_m3: Number(i.volume_m3).toFixed(2),
}));

const body = `// GENERADO por scripts/gen-catalog.mjs desde data/volume_catalog.json. No editar a mano:
// ejecuta \`make catalog-types\`.

export interface CatalogItem {
  key: string;
  name: string;
  category: string;
  fragile: boolean;
  volume_m3: string;
}

export const CATALOG_VERSION = ${JSON.stringify(catalog.version)};

export const CATALOG: readonly CatalogItem[] = ${JSON.stringify(items, null, 2)};
`;
writeFileSync(target, body);
console.log(`catalog.generated.ts: ${items.length} objetos (versión ${catalog.version})`);
