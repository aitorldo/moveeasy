import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 14m: diálogos con la plantilla común, estados globales y QA final del rediseño (matriz de pantallas × anchos).
// Con SHOTS_DIR=<ruta> guarda capturas de cada pantalla (recortadas a los primeros 2600 px).

const iso = (days: number) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
async function seriousViolations(page: Page) {
  await expect(page).toHaveTitle(/\S/);
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}
const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
async function shot(page: Page, name: string) {
  const dir = process.env.SHOTS_DIR;
  const width = page.viewportSize()?.width ?? 1280;
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, fullPage: true, clip: { x: 0, y: 0, width, height: 2600 } }).catch(() => page.screenshot({ path: `${dir}/${name}.png` }));
}
async function pick(page: Page, label: RegExp, typed: string, option: RegExp) {
  await page.getByRole("combobox", { name: label }).fill(typed);
  await page.getByRole("option", { name: option }).click();
}

/** Mudanza con «Salón» y una silla, datos de la mudanza y planificador creado: todas las pantallas tienen contenido. */
async function fullMove(page: Page, tag: string) {
  await newUserLoggedIn(page, tag);
  const { moveId, roomId } = await createMoveAndRoom(page, "Piso QA", "Salón");
  await page.getByRole("button", { name: "Añadir objeto" }).click();
  const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
  await dialog.getByLabel("Buscar en el catálogo").fill("silla");
  await dialog.getByRole("radio", { name: /Silla/ }).first().check();
  await dialog.getByRole("button", { name: "Añadir objeto" }).click();
  await expect(page.getByRole("row", { name: /Silla/ })).toBeVisible();
  await page.goto(`/moves/${moveId}/details`);
  await page.getByLabel("Fecha de la mudanza").fill(iso(30));
  await pick(page, /Municipio de origen/, "madrid", /Madrid/);
  await pick(page, /Municipio de destino/, "barcelona", /Barcelona/);
  await page.getByRole("button", { name: "Guardar" }).click();
  await expect(page.getByText("Datos de la mudanza guardados.")).toBeVisible();
  await page.goto(`/moves/${moveId}/planner`);
  await page.getByRole("button", { name: "Crear mi planificador" }).click();
  await expect(page.getByRole("progressbar", { name: "Progreso del planificador" })).toBeVisible();
  return { moveId, roomId };
}

for (const width of [360, 768, 1280, 1920]) {
  test.describe(`QA final: matriz de pantallas a ${width} px (spec 14m §7)`, () => {
    test.use({ viewport: { width, height: width === 360 ? 740 : 900 } });

    test("pantallas privadas: sin scroll horizontal y axe limpio", async ({ page }) => {
      test.setTimeout(240_000);
      const { moveId, roomId } = await fullMove(page, `qa${width}`);
      const routes: [string, string][] = [
        ["inicio", "/"],
        ["mis-mudanzas", "/moves"],
        ["datos", `/moves/${moveId}/details`],
        ["habitaciones", `/moves/${moveId}/rooms`],
        ["habitacion-objetos", `/moves/${moveId}/rooms/${roomId}`],
        ["habitacion-analizar", `/moves/${moveId}/rooms/${roomId}?tab=analyze`],
        ["cajas", `/moves/${moveId}/packing`],
        ["presupuesto", `/moves/${moveId}/budget`],
        ["planificador", `/moves/${moveId}/planner`],
        ["cuenta", "/account"],
        ["404", "/ruta-que-no-existe"],
        ["mudanza-no-encontrada", "/moves/00000000-0000-4000-8000-000000000001/rooms"],
      ];
      for (const [name, url] of routes) {
        await page.goto(url);
        await page.waitForLoadState("networkidle");
        await expect(page.locator("h1").first()).toBeVisible();
        expect(await overflow(page), `scroll horizontal en ${name}`).toBeLessThanOrEqual(0);
        if (width < 1920) expect(await seriousViolations(page), `axe en ${name}`).toEqual([]);
        await shot(page, `qa-${name}-${width}`);
      }
    });

    test("login y registro (sin sesión): sin scroll horizontal y axe limpio", async ({ page }) => {
      for (const [name, url] of [["login", "/login"], ["registro", "/register"]] as const) {
        await page.goto(url);
        await page.waitForLoadState("networkidle");
        await expect(page.locator("h1").first()).toBeVisible();
        expect(await overflow(page), `scroll horizontal en ${name}`).toBeLessThanOrEqual(0);
        if (width < 1920) expect(await seriousViolations(page), `axe en ${name}`).toEqual([]);
        await shot(page, `qa-${name}-${width}`);
      }
    });
  });
}

for (const width of [360, 768, 1280]) {
  test.describe(`Diálogos con la plantilla común a ${width} px (spec 14m §3)`, () => {
    test.use({ viewport: { width, height: width === 360 ? 740 : 900 } });

    test("renombrar y borrar mudanza, y borrar cuenta con contraseña incorrecta: axe, Escape, foco de vuelta y 403 dentro del diálogo", async ({ page }) => {
      await newUserLoggedIn(page, `dlg${width}`);
      await createMoveAndRoom(page, "Piso QA", "Salón");
      await page.goto("/moves");
      await expect(page.getByRole("link", { name: "Piso QA", exact: true }).first()).toBeVisible();

      // renombrar (formulario)
      const rename = page.getByRole("button", { name: "Renombrar la mudanza Piso QA" });
      await rename.click();
      const dialog = page.getByRole("dialog", { name: /Renombrar/ });
      await expect(dialog).toBeVisible();
      await expect(dialog.getByRole("button", { name: "Cerrar", exact: true })).toBeVisible();
      expect(await overflow(page), "diálogo renombrar").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "diálogo renombrar").toEqual([]);
      await shot(page, `dialog-renombrar-${width}`);
      await page.keyboard.press("Escape");
      await expect(dialog).toHaveCount(0);
      await expect(rename).toBeFocused();

      // borrar (confirmación destructiva): foco en «Cancelar»; el × cierra
      await page.getByRole("button", { name: "Borrar la mudanza Piso QA" }).click();
      const confirm = page.getByRole("dialog", { name: /Borrar/ });
      await expect(confirm.getByRole("button", { name: "Cancelar" })).toBeFocused();
      expect(await seriousViolations(page), "diálogo borrar").toEqual([]);
      await shot(page, `dialog-borrar-${width}`);
      if (width === 360) {
        const buttons = await confirm.getByRole("button", { name: /^(Cancelar|Borrar)/ }).evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
        expect(buttons[1]!, "móvil: la acción principal va arriba").toBeLessThan(buttons[0]!);
      }
      await confirm.getByRole("button", { name: "Cerrar", exact: true }).click();
      await expect(confirm).toHaveCount(0);

      // borrar cuenta con contraseña incorrecta (403 dentro del diálogo, sin cerrarlo)
      await page.goto("/account");
      const open = page.getByRole("button", { name: "Borrar mi cuenta" });
      await open.click();
      const account = page.getByRole("dialog", { name: "Borrar la cuenta" });
      await account.getByLabel("Contraseña").fill("incorrecta-12345");
      await account.getByRole("button", { name: "Borrar cuenta" }).click();
      await expect(account.getByRole("alert")).toContainText("La contraseña no es correcta");
      await expect(account).toBeVisible();
      expect(await seriousViolations(page), "diálogo borrar cuenta con error").toEqual([]);
      await shot(page, `dialog-cuenta-error-${width}`);
      await page.keyboard.press("Escape");
      await expect(account).toHaveCount(0);
      await expect(open).toBeFocused();
    });

    test("estados: error de red con Reintentar, mudanza no encontrada y 404", async ({ page }) => {
      const { moveId, roomId } = await fullMove(page, `est${width}`);
      let fail = true;
      await page.route(`**/api/v1/rooms/${roomId}`, (route) => (fail ? route.abort() : route.continue()));
      await page.goto(`/moves/${moveId}/rooms/${roomId}`);
      const retry = page.getByRole("button", { name: "Reintentar" });
      await expect(retry).toBeVisible();
      expect(await overflow(page), "error de red").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "error de red").toEqual([]);
      await shot(page, `estado-error-${width}`);
      fail = false;
      await retry.click();
      await expect(page.getByRole("heading", { level: 1, name: "Salón" })).toBeVisible();

      await page.goto("/moves/00000000-0000-4000-8000-000000000001/rooms");
      await expect(page.getByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeVisible();
      await expect(page.getByRole("link", { name: "Ver mis mudanzas" })).toHaveAttribute("href", "/moves");
      await page.goto("/ruta-que-no-existe");
      await expect(page.getByRole("heading", { level: 1, name: "Página no encontrada" })).toBeVisible();
      await expect(page.getByRole("link", { name: "Volver al inicio" })).toBeVisible();
    });
  });
}
