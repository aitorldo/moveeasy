import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { alertOf, newUserLoggedIn } from "./helpers";

// Spec 14a §6: login rediseñado en las tres anchuras (axe con contraste real sobre tarjeta y controles)
for (const width of [360, 768, 1280, 1920]) {
  test.describe(`login rediseñado a ${width} px (spec 14a)`, () => {
    test.use({ viewport: { width, height: 800 } });

    test("axe sin violaciones serious/critical, sin scroll horizontal y con la foto del mismo origen", async ({ page, baseURL }) => {
      const hero = page.waitForResponse((r) => r.url().endsWith("/images/login-hero-full.webp"));
      await page.goto("/login");
      const response = await hero;
      expect(response.status()).toBe(200);
      expect(new URL(response.url()).origin).toBe(new URL(baseURL ?? "http://localhost:3000").origin);
      await expect(page.getByRole("heading", { level: 1, name: "Iniciar sesión" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();

      expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
      expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id)).toEqual([]);

      // la foto es decorativa y los campos/botón miden ≥ 48 px
      expect(await page.locator("img[alt='']").count()).toBeGreaterThan(0);
      for (const box of [await page.getByLabel("Email").boundingBox(), await page.getByRole("button", { name: "Entrar" }).boundingBox()]) {
        expect(box?.height ?? 0).toBeGreaterThanOrEqual(48);
      }
    });

    test("alturas de ventana baja y alta: el formulario sigue visible y sin scroll horizontal", async ({ page }) => {
      for (const height of [600, 1400]) {
        await page.setViewportSize({ width, height });
        await page.goto("/login");
        await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
        expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
      }
    });

    test("login incorrecto muestra el error (axe con error) y el correcto entra", async ({ page }) => {
      await page.goto("/login");
      await page.getByRole("button", { name: "Entrar" }).click();
      await expect(alertOf(page)).toBeVisible();
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
      expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id)).toEqual([]);
      await newUserLoggedIn(page, `vis${width}`);
    });
  });
}
