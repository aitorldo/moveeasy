import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 14e: composición de Inicio y de «Mis mudanzas» (la cobertura de axe, peticiones y 429 del shell está en shell-navigation).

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

for (const width of [360, 768, 1280]) {
  test.describe(`Inicio y Mis mudanzas a ${width} px (spec 14e)`, () => {
    test.use({ viewport: { width, height: 900 } });

    test("hero, pasos, resumen y columna derecha; ilustraciones de 'self'; sin scroll horizontal ni violaciones axe", async ({ page }) => {
      await newUserLoggedIn(page, `inicio${width}`);
      const { moveId } = await createMoveAndRoom(page, "Piso composición", "Salón");
      const heroArt = page.waitForResponse((r) => r.url().endsWith("/images/brand/hero-move.webp"));
      await page.goto("/");
      const card = page.getByRole("region", { name: "Piso composición" });
      await expect(card).toBeVisible();
      expect((await heroArt).status()).toBe(200);
      await expect(card.getByText("Mudanza activa")).toBeVisible();
      await expect(card.getByRole("link", { name: /^Continuar:/ })).toBeVisible();
      const steps = card.getByRole("region", { name: "Tu mudanza en 5 pasos" });
      await expect(steps.getByRole("link")).toHaveCount(5);
      await expect(steps.getByRole("link").first()).toHaveAttribute("href", `/moves/${moveId}/details`);
      await expect(card.getByRole("region", { name: "Resumen de la mudanza" })).toBeVisible();
      await expect(card.getByRole("region", { name: "Análisis de fotos de hoy" })).toBeVisible();
      // sin ningún <img> decorativo y con el contenido sin tapar por la navegación inferior ni el lanzador
      await expect(page.locator("main img")).toHaveCount(0);
      await page.waitForLoadState("networkidle");
      await noHorizontalScroll(page, "/");
      expect(await seriousViolations(page), "/").toEqual([]);
      if (width < 1024) {
        const nav = await page.getByRole("navigation", { name: "Secciones" }).boundingBox();
        await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
        const last = await page.locator("main > div").last().boundingBox();
        expect(last!.y + last!.height).toBeLessThanOrEqual(nav!.y + 1);
      }

      await page.goto("/moves");
      await expect(page.getByRole("heading", { level: 1, name: "Mis mudanzas" })).toBeVisible();
      await expect(page.getByRole("link", { name: "Piso composición", exact: true })).toBeVisible();
      await expect(page.getByRole("main").getByText("Mudanza activa")).toBeVisible();
      await noHorizontalScroll(page, "/moves");
      expect(await seriousViolations(page), "/moves").toEqual([]);
    });
  });
}

test.describe("Inicio sin mudanzas y estado vacío de la lista (spec 14e)", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("tutorial en Inicio y estado vacío con ilustración en /moves", async ({ page }) => {
    await newUserLoggedIn(page, "vacio");
    await expect(page.getByRole("region", { name: "Empieza tu mudanza" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Nueva mudanza" }).first()).toBeVisible();
    expect(await seriousViolations(page), "tutorial").toEqual([]);
    await page.goto("/moves");
    await expect(page.getByText("Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.")).toBeVisible();
    await expect(page.locator(".empty-art")).toBeVisible();
    expect(await seriousViolations(page), "estado vacío").toEqual([]);
  });
});

// Ajuste web: contenedor fluido; 5 pasos y 4 tarjetas de resumen siempre en una sola fila y sin scroll horizontal
for (const width of [1024, 1280, 1440, 1920, 2560]) {
  test.describe(`Inicio a ${width} px: ancho fluido y filas únicas`, () => {
    test.use({ viewport: { width, height: 1000 } });

    test("5 pasos y 4 tarjetas en una fila, columna derecha según el ancho y sin scroll horizontal", async ({ page }) => {
      await newUserLoggedIn(page, `fluido${width}`);
      await createMoveAndRoom(page, "Piso fluido", "Salón");
      await page.goto("/");
      const card = page.getByRole("region", { name: "Piso fluido" });
      await expect(card.getByRole("region", { name: "Resumen de la mudanza" })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await noHorizontalScroll(page, `Inicio a ${width}`);
      const rows = (sel: string) => page.locator(sel).evaluateAll((els) => new Set(els.map((e) => Math.round(e.getBoundingClientRect().top))).size);
      expect(await rows('section[aria-labelledby="pasos-titulo"] ol > li')).toBe(1);
      expect(await rows('section[aria-labelledby="resumen-titulo"] ul > li')).toBe(1);
      expect(await page.locator('section[aria-labelledby="resumen-titulo"] ul > li').count()).toBe(4);
      // el contenedor ocupa todo el ancho a la derecha de la barra lateral (menos el margen)
      const main = await page.locator("main").boundingBox();
      expect(main!.width).toBeGreaterThanOrEqual(width - 248 - 2);
      // ≥ 1280 px la cuota va al lado, alineada con «Tu mudanza en 5 pasos»; por debajo, apilada bajo la principal
      const quota = await card.getByRole("region", { name: "Análisis de fotos de hoy" }).boundingBox();
      const steps = await card.getByRole("region", { name: "Tu mudanza en 5 pasos" }).boundingBox();
      if (width >= 1280) {
        expect(Math.abs(quota!.y - steps!.y)).toBeLessThanOrEqual(24);
        expect(quota!.x).toBeGreaterThan(steps!.x + steps!.width - 1);
      } else {
        expect(quota!.y).toBeGreaterThan(steps!.y + steps!.height - 1);
      }
      expect(await seriousViolations(page), `Inicio a ${width}`).toEqual([]);
    });
  });
}
