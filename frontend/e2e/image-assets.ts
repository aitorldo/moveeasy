import { readdirSync } from "node:fs";
import { relative, resolve } from "node:path";

/** Todos los ficheros de `public/images/**` como rutas URL (`/images/renders/robot.webp`). */
export function publicImageUrls(): string[] {
  const root = resolve(process.cwd(), "public");
  const walk = (dir: string): string[] =>
    readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(resolve(dir, e.name)) : [resolve(dir, e.name)]));
  return walk(resolve(root, "images")).map((f) => `/${relative(root, f).split("\\").join("/")}`);
}
