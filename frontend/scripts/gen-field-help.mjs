// Genera src/lib/assistant/field-help.generated.ts desde data/field_help.json (`make catalog-types`).
// Mismo motivo que gen-catalog.mjs (spec 04 §15.1): la imagen web no puede leer ../data, así que el
// fichero generado se versiona. El servidor valida igualmente cada `field_id` (422 si no existe).
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const source = resolve(here, "../../data/field_help.json");
const target = resolve(here, "../src/lib/assistant/field-help.generated.ts");

const help = JSON.parse(readFileSync(source, "utf8"));
const ids = Object.fromEntries(
  Object.entries(help.routes).map(([route, body]) => [route, body.fields.map((f) => f.field_id)]),
);

const body = `// GENERADO por scripts/gen-field-help.mjs desde data/field_help.json. No editar a mano:
// ejecuta \`make catalog-types\`.

export const FIELD_HELP_VERSION = ${JSON.stringify(help.version)};

/** Plantilla de ruta -> identificadores de campo con ayuda (contenido en el servidor). */
export const FIELD_HELP_IDS: Readonly<Record<string, readonly string[]>> = ${JSON.stringify(ids, null, 2)};
`;
writeFileSync(target, body);
const total = Object.values(ids).flat().length;
console.log(`field-help.generated.ts: ${Object.keys(ids).length} rutas, ${total} campos (versión ${help.version})`);
