import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn, VALID_IMAGE } from "./helpers";

// Spec 14i: Cajas y materiales (/moves/[id]/packing), presentación. El cálculo y el PDF son los de la spec 06 (inventory.spec.ts).
// Con SHOTS_DIR=<ruta> guarda capturas de cada vista.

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
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, fullPage: true });
}

/** Mudanza con «Salón» y la propuesta del proveedor fake guardada (con «sin catalogar»: provisionales y avisos). */
async function moveWithPlan(page: Page, tag: string) {
  await newUserLoggedIn(page, tag);
  const { moveId } = await createMoveAndRoom(page, "Piso plan", "Salón");
  await page.getByRole("tab", { name: /Analizar con IA/ }).click();
  await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
  await page.getByRole("button", { name: "Analizar foto", exact: true }).click();
  await expect(page.getByRole("region", { name: /Propuesta del análisis/ })).toBeVisible();
  await page.getByRole("button", { name: "Guardar en la habitación" }).click();
  await expect(page.getByRole("heading", { name: "Resultado del guardado" })).toBeVisible();
  await page.goto(`/moves/${moveId}/packing`);
  await expect(page.getByRole("heading", { level: 1, name: "Plan de cajas" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Resumen" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  return { moveId };
}

for (const width of [360, 768, 1280]) {
  test.describe(`Cajas y materiales a ${width} px (spec 14i)`, () => {
    test.use({ viewport: { width, height: 900 } });

    test("plan completo con aviso de provisionales: axe y sin scroll horizontal", async ({ page }) => {
      await moveWithPlan(page, `h14i${width}`);
      await expect(page.getByRole("note").filter({ hasText: /pendientes? de revisión/ })).toBeVisible();
      expect(await overflow(page), "plan completo").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "plan completo").toEqual([]);
      await shot(page, `packing-${width}`);
      // «Resumen» (solo las tarjetas) también sin scroll ni violaciones
      await page.getByRole("radio", { name: "Resumen", exact: true }).check();
      expect(await overflow(page), "resumen").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "resumen").toEqual([]);
    });

    test("sin objetos y con error del plan: axe y sin scroll horizontal", async ({ page }) => {
      await newUserLoggedIn(page, `h14ivacio${width}`);
      const { moveId } = await createMoveAndRoom(page, "Piso vacío", "Salón");
      await page.goto(`/moves/${moveId}/packing`);
      await expect(page.getByText(/Aún no hay objetos para encajar/)).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await overflow(page), "vacío").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "vacío").toEqual([]);
      await shot(page, `packing-empty-${width}`);

      await page.route("**/packing-plan*", (route) => route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ error: { code: "INTERNAL_ERROR", message: "x" } }) }));
      await page.reload();
      await expect(page.getByRole("button", { name: "Reintentar" })).toBeVisible();
      expect(await overflow(page), "error").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "error").toEqual([]);
    });
  });
}

test.describe("Cajas y materiales: composición y comportamiento a 1920 px (spec 14i)", () => {
  test.use({ viewport: { width: 1920, height: 1000 } });

  test("ancho fluido, resumen en una fila, cajas en tarjetas y materiales con ilustración", async ({ page }) => {
    await moveWithPlan(page, "h14icompo");
    const main = await page.locator("main").boundingBox();
    expect(main!.width).toBeGreaterThanOrEqual(1920 - 248 - 2); // sin max-width de 896 px
    const ys = await page.getByRole("region", { name: "Resumen" }).getByRole("listitem").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
    expect(ys.length).toBeGreaterThanOrEqual(3);
    expect(new Set(ys).size, "las tarjetas del resumen van en una fila").toBe(1);
    const cards = page.getByRole("list", { name: /^Cajas de / }).getByRole("listitem");
    expect(await cards.count()).toBeGreaterThan(0);
    const materials = page.getByRole("region", { name: "Materiales de embalaje" });
    await expect(materials.locator("img")).not.toHaveCount(0);
    for (const src of await materials.locator("img").evaluateAll((els) => els.map((e) => e.getAttribute("src")))) expect(src).toMatch(/^\/images\/renders\/.+\.webp$/);
    await expect(page.locator("main img[src^='data:']")).toHaveCount(0);
    await shot(page, "packing-1920");
  });

  test("cambiar el nivel de contenido repite una sola petición; filtros combinados; detalle de caja", async ({ page }) => {
    await moveWithPlan(page, "h14iniveles");
    const plans: string[] = [];
    page.on("request", (r) => {
      if (r.method() === "GET" && r.url().includes("/packing-plan")) plans.push(new URL(r.url()).searchParams.get("content_level") ?? "");
    });
    await page.getByLabel("Nivel de contenido").selectOption("abundante");
    await expect(page.getByLabel("Nivel de contenido")).toHaveValue("abundante");
    await page.waitForLoadState("networkidle");
    expect(plans).toEqual(["abundante"]);

    await page.getByLabel("Tamaño").selectOption({ index: 1 });
    await page.getByLabel("Solo delicadas").check();
    await expect(page.getByLabel("Solo delicadas")).toBeChecked();
    await page.getByLabel("Solo delicadas").uncheck();
    await page.getByLabel("Tamaño").selectOption("all");
    expect(plans).toEqual(["abundante"]); // los filtros no piden nada

    await page.getByRole("button", { name: /Ver detalle de .* de Salón/ }).first().click();
    await expect(page.getByRole("dialog", { name: /Caja/ })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("descarga de etiquetas con su tarjeta de siempre", async ({ page }) => {
    await moveWithPlan(page, "h14ipdf");
    const section = page.getByRole("region", { name: "Etiquetas de las cajas" });
    await expect(section.getByLabel("Formato de las etiquetas")).toBeVisible();
    const download = page.waitForEvent("download");
    await section.getByRole("button", { name: "Descargar etiquetas (PDF)" }).click();
    expect((await download).suggestedFilename()).toMatch(/\.pdf$/);
    await expect(section.getByRole("status")).toContainText(/descargad|generad/i);
  });
});
