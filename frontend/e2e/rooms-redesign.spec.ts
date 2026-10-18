import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn, VALID_IMAGE } from "./helpers";

// Spec 14h: Habitaciones y Habitación (pestañas Objetos y Analizar con IA), presentación. La funcionalidad es la de la
// spec 12 (room-screen.spec.ts, inventory.spec.ts). Con SHOTS_DIR=<ruta> guarda capturas de cada vista.

async function seriousViolations(page: Page) {
  await expect(page).toHaveTitle(/\S/); // el título se actualiza tras la navegación cliente; axe lo exige
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}
const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
async function shot(page: Page, name: string) {
  const dir = process.env.SHOTS_DIR;
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, fullPage: true });
}

/** Mudanza con «Salón» (una silla), «Cocina», «Despacho» y «Terraza» (tipo sin ilustración propia → respaldo). */
async function fourRooms(page: Page, tag: string) {
  await newUserLoggedIn(page, tag);
  const { moveId, roomId } = await createMoveAndRoom(page, "Piso", "Salón");
  await page.getByRole("button", { name: "Añadir objeto" }).click();
  const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
  await dialog.getByLabel("Buscar en el catálogo").fill("silla");
  await dialog.getByRole("radio", { name: /Silla/ }).first().check();
  await dialog.getByRole("button", { name: "Añadir objeto" }).click();
  await expect(page.getByRole("row", { name: /Silla/ })).toBeVisible();
  await page.goto(`/moves/${moveId}/rooms`);
  for (const [name, type] of [["Cocina", "Cocina"], ["Despacho", "Despacho"], ["Terraza", "Terraza"]] as const) {
    await page.getByRole("button", { name: "Añadir habitación" }).click();
    const add = page.getByRole("dialog", { name: "Añadir habitación" });
    await add.getByLabel("Nombre de la habitación").fill(name);
    await add.getByLabel("Tipo de habitación").selectOption({ label: type });
    await add.getByRole("button", { name: "Añadir", exact: true }).click();
    await expect(page.getByRole("link", { name, exact: true })).toBeVisible();
  }
  await page.waitForLoadState("networkidle");
  return { moveId, roomId };
}

async function analyze(page: Page) {
  await page.getByRole("tab", { name: /Analizar con IA/ }).click();
  await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
  await page.getByRole("button", { name: "Analizar foto", exact: true }).click();
  await expect(page.getByRole("region", { name: /Propuesta del análisis/ })).toBeVisible();
  await page.waitForLoadState("networkidle");
}

for (const width of [360, 768, 1280]) {
  test.describe(`Habitaciones y Habitación a ${width} px (spec 14h)`, () => {
    test.use({ viewport: { width, height: 900 } });

    test("1 habitación y sin objetos: axe y sin scroll horizontal", async ({ page }) => {
      await newUserLoggedIn(page, `h14vacio${width}`);
      const empty = await createMoveAndRoom(page, "Vacía", "Única");
      await page.goto(`/moves/${empty.moveId}/rooms`);
      await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await overflow(page), "1 habitación").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "1 habitación").toEqual([]);
      await page.getByRole("link", { name: "Única", exact: true }).click();
      await expect(page.getByRole("heading", { level: 1, name: "Única" })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await overflow(page), "sin objetos").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "sin objetos").toEqual([]);
    });

    test("N habitaciones: rejilla, Objetos y Analizar (sin y con propuesta)", async ({ page }) => {
      const { moveId, roomId } = await fourRooms(page, `h14n${width}`);
      await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
      expect(await overflow(page), "rejilla").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "rejilla").toEqual([]);
      await shot(page, `rooms-${width}`);

      await page.goto(`/moves/${moveId}/rooms/${roomId}`);
      await expect(page.getByRole("heading", { level: 1, name: "Salón" })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await overflow(page), "Objetos").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "Objetos").toEqual([]);
      await shot(page, `room-objects-${width}`);

      await page.getByRole("tab", { name: /Analizar con IA/ }).click();
      expect(await overflow(page), "Analizar sin propuesta").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "Analizar sin propuesta").toEqual([]);
      await analyze(page);
      expect(await overflow(page), "Analizar con propuesta").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "Analizar con propuesta").toEqual([]);
      await shot(page, `room-analyze-${width}`);
    });
  });
}

test.describe("Habitaciones: composición a 1920 px (spec 14h)", () => {
  test.use({ viewport: { width: 1920, height: 1000 } });

  test("ancho fluido, ilustración por tipo con respaldo, cuatro tarjetas en fila y botones de cabecera", async ({ page }) => {
    await fourRooms(page, "h14compo");
    const main = await page.locator("main").boundingBox();
    expect(main!.width).toBeGreaterThanOrEqual(1920 - 248 - 2); // sin max-width de 896 px
    // una sola fila para las cuatro tarjetas + la de añadir
    const cards = page.getByRole("heading", { level: 3 });
    const ys = await cards.evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
    expect(new Set(ys).size).toBe(1);
    // ilustraciones: salón, cocina, despacho y terraza (respaldo)
    const arts = await page.locator("[class*='room-art-']").evaluateAll((els) => els.map((e) => /room-art-\w+/.exec(e.className)?.[0]));
    expect(arts).toEqual(["room-art-living", "room-art-kitchen", "room-art-office", "room-art-boxes"]);
    for (const el of await page.locator("[class*='room-art-']").all()) {
      expect(await el.evaluate((e) => getComputedStyle(e).backgroundImage)).toContain("/images/renders/");
    }
    // cabecera: «Añadir habitación» (outline) y «Continuar en…» (primario) y la tarjeta discontinua con su nombre propio
    await expect(page.getByRole("button", { name: "Añadir habitación", exact: true })).toHaveCount(1);
    await expect(page.getByRole("button", { name: "Añadir otra habitación" })).toBeVisible();
    await expect(page.getByRole("list", { name: "Resumen de la mudanza" }).getByRole("listitem")).toHaveCount(3);
    await expect(page.getByText("Objetos en total")).toBeVisible();
    await shot(page, "rooms-1920");
  });

  test("la tarjeta discontinua abre el mismo diálogo y la nueva habitación aparece con su ilustración", async ({ page }) => {
    await fourRooms(page, "h14tarjeta");
    await page.getByRole("button", { name: "Añadir otra habitación" }).click();
    const add = page.getByRole("dialog", { name: "Añadir habitación" });
    await add.getByLabel("Nombre de la habitación").fill("Comedor");
    await add.getByLabel("Tipo de habitación").selectOption({ label: "Comedor" });
    await add.getByRole("button", { name: "Añadir", exact: true }).click();
    const card = page.getByRole("heading", { level: 3, name: "Comedor" }).locator("xpath=ancestor::li[1]");
    await expect(card.locator("[class*='room-art-dining']")).toHaveCount(1);
  });

  test("Habitación: conmutador en píldoras, acciones, pestañas y tablas alineadas", async ({ page }) => {
    const { moveId, roomId } = await fourRooms(page, "h14room");
    await page.goto(`/moves/${moveId}/rooms/${roomId}`);
    await expect(page.getByRole("heading", { level: 1, name: "Salón" })).toBeVisible();
    const current = page.getByRole("navigation", { name: "Habitaciones de la mudanza" }).getByRole("link", { name: "Salón" });
    await expect(current).toHaveAttribute("aria-current", "page");
    const radius = await current.evaluate((e) => getComputedStyle(e).borderTopLeftRadius);
    expect(parseFloat(radius)).toBeGreaterThan(20);
    for (const name of ["Añadir objeto", "Renombrar habitación", "Borrar habitación"]) {
      const box = await page.getByRole("button", { name, exact: true }).boundingBox();
      expect(box!.height).toBeGreaterThanOrEqual(44);
    }
    const tab = await page.getByRole("tab", { name: "Objetos" }).boundingBox();
    expect(tab!.height).toBeGreaterThanOrEqual(44);
    const main = await page.locator("main").boundingBox();
    const list = await page.getByRole("table").first().boundingBox();
    expect(list!.width).toBeGreaterThan(main!.width - 160); // tarjeta a todo el ancho del contenedor fluido
    await shot(page, "room-objects-1920");
  });

  test("Analizar: columna derecha de 320 px con la cuota y la propuesta en la principal", async ({ page }) => {
    const { moveId, roomId } = await fourRooms(page, "h14analizar");
    await page.goto(`/moves/${moveId}/rooms/${roomId}?tab=analyze`);
    await analyze(page);
    const quota = await page.getByRole("heading", { level: 2, name: "Análisis de fotos de hoy" }).locator("xpath=ancestor::section[1]").boundingBox();
    const proposal = await page.getByRole("region", { name: /Propuesta del análisis/ }).boundingBox();
    const photo = await page.getByRole("heading", { level: 2, name: "Analizar fotos" }).locator("xpath=ancestor::section[1]").boundingBox();
    expect(Math.round(quota!.width)).toBe(320);
    expect(quota!.x).toBeGreaterThan(proposal!.x + proposal!.width);
    expect(Math.abs(photo!.width - proposal!.width)).toBeLessThanOrEqual(1);
    expect(photo!.y + photo!.height).toBeLessThanOrEqual(proposal!.y + 1); // la propuesta va bajo la foto
    // la vista previa es la única <img> de la página y viene de blob:
    const srcs = await page.locator("main img").evaluateAll((els) => els.map((e) => e.getAttribute("src")));
    expect(srcs).toHaveLength(1);
    expect(srcs[0]).toMatch(/^blob:/);
    await shot(page, "room-analyze-1920");
  });
});
