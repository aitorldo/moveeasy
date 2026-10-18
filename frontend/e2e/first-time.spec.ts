import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { newUserLoggedIn } from "./helpers";

// Spec 14n §7: recorrido de usuario nuevo por los 11 estados «primera vez», con axe, sin scroll horizontal y sin
// saltos de maquetación (CLS). Con SHOTS_DIR=<ruta> guarda las capturas de cada estado.

async function serious(page: Page) {
  await expect(page).toHaveTitle(/\S/);
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}
const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

/**
 * Las ilustraciones son decorativas y de tamaño fijo (spec 14n §3): si los renders no cargan, la pantalla mide lo mismo
 * (sin saltos al cargarlos) y sigue mostrando el título, el texto y la acción. Se recarga con los .webp bloqueados.
 */
async function sameWithoutImages(page: Page, url: string, visible: () => Promise<void>) {
  await page.waitForLoadState("networkidle");
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.route("**/*.webp", (route) => route.abort());
  await page.goto(url);
  await visible();
  await page.waitForLoadState("networkidle");
  expect(await page.evaluate(() => document.documentElement.scrollHeight), `alto de ${url} sin imágenes`).toBe(height);
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  await page.unroute("**/*.webp");
}

async function check(page: Page, name: string) {
  await page.waitForLoadState("networkidle");
  await expect(page.locator("h1").first()).toBeVisible();
  expect(await overflow(page), `scroll horizontal en ${name}`).toBeLessThanOrEqual(0);
  expect(await serious(page), `axe en ${name}`).toEqual([]);
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/14n-${name}-${page.viewportSize()?.width}.png`, fullPage: true });
}

for (const width of [360, 768, 1280]) {
  test(`recorrido de usuario nuevo a ${width} px: los 11 estados de primera vez`, async ({ page }) => {
    test.setTimeout(240_000);
    await page.setViewportSize({ width, height: width === 360 ? 740 : 900 });
    await newUserLoggedIn(page, `primera${width}`);

    // 01 Inicio sin mudanzas: hero con el tutorial y el CTA de siempre + 5 pasos con render, sin enlaces
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 2, name: "Empieza tu mudanza" })).toBeVisible();
    const steps = page.getByRole("list", { name: "Tu mudanza en 5 pasos" }).getByRole("listitem");
    await expect(steps).toHaveCount(5);
    await expect(steps.first()).toContainText("1. Datos de la mudanza");
    expect(await page.getByRole("list", { name: "Tu mudanza en 5 pasos" }).getByRole("link").count()).toBe(0);
    await expect(page.getByRole("link", { name: "Nueva mudanza" })).toBeVisible();
    await check(page, "01-inicio-sin-mudanzas");
    await sameWithoutImages(page, "/", () => expect(page.getByRole("heading", { level: 2, name: "Empieza tu mudanza" })).toBeVisible());

    // 03 Mis mudanzas vacío (el formulario de creación sigue ahí)
    await page.goto("/moves");
    await expect(page.getByText("Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.")).toBeVisible();
    await check(page, "03-mis-mudanzas-vacio");
    await sameWithoutImages(page, "/moves", () => expect(page.getByText("Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.")).toBeVisible());

    // 04 Datos de la mudanza (mudanza recién creada)
    await page.getByLabel("Nombre", { exact: true }).fill("Piso nuevo en Valencia");
    await page.getByRole("button", { name: "Crear mudanza" }).click();
    await page.waitForURL(/\/moves\/[^/]+\/details$/);
    const moveId = /\/moves\/([^/]+)/.exec(new URL(page.url()).pathname)?.[1] ?? "";
    await expect(page.getByRole("heading", { level: 1, name: "Datos de la mudanza" })).toBeVisible();
    await check(page, "04-datos-primera-vez");

    // 02 Inicio con mudanza nueva
    await page.goto("/");
    await expect(page.getByRole("link", { name: /^Continuar: Datos de la mudanza/ })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "Empieza tu mudanza" })).toHaveCount(0);
    await check(page, "02-inicio-mudanza-nueva");

    // 05 Habitaciones vacío: un único CTA «Añadir habitación»
    await page.goto(`/moves/${moveId}/rooms`);
    await expect(page.getByText("Esta mudanza aún no tiene habitaciones. Añade la primera.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Añadir habitación" })).toHaveCount(1);
    await check(page, "05-habitaciones-vacio");
    await page.getByRole("button", { name: "Añadir habitación" }).click();
    const dialog = page.getByRole("dialog", { name: "Añadir habitación" });
    await dialog.getByLabel("Nombre de la habitación").fill("Cocina");
    await dialog.getByRole("button", { name: "Añadir", exact: true }).click();
    await page.getByRole("link", { name: "Cocina", exact: true }).click();

    // 06 Habitación sin objetos y 07 Analizar sin foto
    await expect(page.getByRole("heading", { level: 1, name: "Cocina" })).toBeVisible();
    await expect(page.getByText("Esta habitación aún no tiene objetos. Añade el primero.")).toBeVisible();
    await check(page, "06-habitacion-sin-objetos");
    await page.getByRole("tab", { name: "Analizar con IA" }).click();
    await expect(page.getByRole("heading", { level: 2, name: "Analizar fotos" })).toBeVisible();
    await check(page, "07-habitacion-analizar-sin-foto");

    // 08 Cajas sin objetos, 09 Presupuesto sin datos y 10 Planificador de primera vez
    await page.goto(`/moves/${moveId}/packing`);
    await expect(page.getByText("Aún no hay objetos para encajar.")).toBeVisible();
    await check(page, "08-cajas-sin-objetos");
    await page.goto(`/moves/${moveId}/budget`);
    await expect(page.getByRole("heading", { name: "Faltan datos para calcular" })).toBeVisible();
    await check(page, "09-presupuesto-sin-datos");
    await page.goto(`/moves/${moveId}/planner`);
    await expect(page.getByRole("heading", { level: 1, name: "Planificador" })).toBeVisible();
    await check(page, "10-planificador-primera-vez");

    // 11 Asistente con la conversación vacía
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    const panel = page.getByRole("dialog", { name: "Asistente de MoveEasy" });
    await expect(panel).toBeVisible();
    expect(await serious(page), "axe en 11-asistente-primera-vez").toEqual([]);
    const dir = process.env.SHOTS_DIR;
    if (dir) await page.screenshot({ path: `${dir}/14n-11-asistente-primera-vez-${width}.png` });
  });
}
