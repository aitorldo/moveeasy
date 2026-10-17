import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { newUserLoggedIn } from "./helpers";

// Spec 14f: Mis mudanzas (/moves). Crear, renombrar, borrar, abrir, axe, ancho fluido y peticiones.

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}
async function noHorizontalScroll(page: Page, where: string) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow, `scroll horizontal en ${where}`).toBeLessThanOrEqual(0);
}
async function create(page: Page, name: string) {
  await page.goto("/moves");
  await page.getByLabel("Nombre", { exact: true }).fill(name);
  await page.getByRole("button", { name: "Crear mudanza" }).click();
  await page.waitForURL(/\/moves\/[^/]+\/details$/); // spec 13: crear aterriza en el primer paso
}

for (const width of [360, 768, 1280]) {
  test.describe(`Mis mudanzas a ${width} px (spec 14f)`, () => {
    test.use({ viewport: { width, height: 900 } });

    test("axe con 0, 1 y 5 mudanzas, sin scroll horizontal y con el formulario siempre visible", async ({ page }) => {
      await newUserLoggedIn(page, `lista${width}`);
      await page.goto("/moves");
      await expect(page.getByRole("heading", { level: 1, name: "Mis mudanzas" })).toBeVisible();
      await expect(page.getByText("Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.")).toBeVisible();
      await expect(page.getByRole("form", { name: "Crear una mudanza" })).toBeVisible();
      await noHorizontalScroll(page, "0 mudanzas");
      expect(await seriousViolations(page), "0 mudanzas").toEqual([]);

      await create(page, "Primera");
      await page.goto("/moves");
      await expect(page.getByRole("link", { name: "Primera", exact: true })).toBeVisible();
      await noHorizontalScroll(page, "1 mudanza");
      expect(await seriousViolations(page), "1 mudanza").toEqual([]);

      for (const name of ["Segunda", "Tercera", "Cuarta", "Quinta"]) await create(page, name);
      await page.goto("/moves");
      await expect(page.getByRole("list").filter({ has: page.getByRole("link", { name: "Quinta", exact: true }) }).getByRole("listitem")).toHaveCount(5);
      await noHorizontalScroll(page, "5 mudanzas");
      expect(await seriousViolations(page), "5 mudanzas").toEqual([]);

      // el límite de 5: el aviso actual por código, sin perder la lista ni el formulario
      await page.getByLabel("Nombre", { exact: true }).fill("Sexta");
      await page.getByRole("button", { name: "Crear mudanza" }).click();
      await expect(page.getByRole("alert").filter({ hasText: /límite/i })).toBeVisible();
      await expect(page.getByRole("link", { name: "Sexta", exact: true })).toHaveCount(0);
    });
  });
}

test.describe("acciones de Mis mudanzas (spec 14f)", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test("renombrar, abrir y borrar con confirmación; mismas peticiones que antes", async ({ page }) => {
    await newUserLoggedIn(page, "acciones");
    await create(page, "Piso para acciones");
    const done: string[] = [];
    page.on("requestfinished", (r) => {
      const url = new URL(r.url());
      if (url.pathname.startsWith("/api/v1/")) done.push(`${r.method()} ${url.pathname.replace(/[0-9a-f-]{36}/g, ":id")}`);
    });
    await page.goto("/moves");
    await expect(page.getByRole("link", { name: "Piso para acciones", exact: true })).toBeVisible();
    await page.waitForLoadState("networkidle");
    // solo las lecturas de siempre: la renovación de sesión al recargar, la lista (cabecera y página), el perfil de la cuenta y el estado de la mudanza activa
    const known = new Set(["POST /api/v1/auth/refresh", "GET /api/v1/moves", "GET /api/v1/users/me", "GET /api/v1/moves/:id", "GET /api/v1/moves/:id/profile", "GET /api/v1/moves/:id/budget/inputs", "GET /api/v1/moves/:id/planner"]);
    expect(done.filter((d) => !known.has(d)), done.join("\n")).toEqual([]);

    // renombrar
    await page.getByRole("button", { name: "Renombrar la mudanza Piso para acciones" }).click();
    const dialog = page.getByRole("dialog", { name: "Renombrar mudanza" });
    await dialog.getByLabel("Nombre").fill("Piso renombrado");
    await dialog.getByRole("button", { name: "Guardar" }).click();
    await expect(page.getByRole("link", { name: "Piso renombrado", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Renombrar la mudanza Piso renombrado" })).toBeFocused();

    // abrir
    await page.getByRole("link", { name: "Abrir Piso renombrado" }).click();
    await expect(page).toHaveURL(/\/moves\/[^/]+\/(details|rooms|packing|budget|planner)/);
    await page.goto("/moves");

    // borrar: cancelar y confirmar
    await page.getByRole("button", { name: "Borrar la mudanza Piso renombrado" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Cancelar" }).click();
    await expect(page.getByRole("link", { name: "Piso renombrado", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Borrar la mudanza Piso renombrado" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Borrar mudanza" }).click();
    await expect(page.getByRole("link", { name: "Piso renombrado", exact: true })).toHaveCount(0);
    await expect(page.getByText("Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.")).toBeVisible();
  });

  test("el contenedor es fluido: la tarjeta «Nueva mudanza» y la lista ocupan todo el ancho", async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 900 });
    await newUserLoggedIn(page, "fluida");
    await create(page, "Piso fluido");
    await page.goto("/moves");
    await expect(page.getByRole("link", { name: "Piso fluido", exact: true })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Pasos en la barra lateral" })).toBeVisible(); // el shell ya es el autenticado
    const main = await page.locator("main").boundingBox();
    const form = await page.getByRole("form", { name: "Crear una mudanza" }).boundingBox();
    expect(main!.width).toBeGreaterThanOrEqual(1920 - 248 - 2);
    expect(form!.width).toBeGreaterThan(1200); // sin max-width de 896 px
  });
});
