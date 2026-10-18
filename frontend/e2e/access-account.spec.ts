import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { newUserLoggedIn, PASSWORD } from "./helpers";

// Spec 14c: Registro (layout inmersivo) y Cuenta (cuadrícula por container query).
// Con SHOTS_DIR definido guarda las capturas de 360 y 768 px.

const SHOTS = process.env.SHOTS_DIR;
const WIDTHS = [360, 768, 1280];
const TURNSTILE_TEST_KEY = "1x00000000000000000000AA"; // clave de pruebas de Cloudflare (siempre supera)

async function serious(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

const noHScroll = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test.describe("/register (14c)", () => {
  for (const width of WIDTHS) {
    test(`abierto con Turnstile a ${width} px: axe, sin scroll horizontal y el widget cabe`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.route("**/api/v1/config/public", (r) =>
        r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ registration: { open: true, captcha: { provider: "turnstile", site_key: TURNSTILE_TEST_KEY } } }) }),
      );
      await page.goto("/register");
      await expect(page.getByRole("heading", { level: 1, name: "Crear cuenta" })).toBeVisible();
      await expect(page.getByText("Verificación completada.")).toBeVisible({ timeout: 15_000 });
      expect(await noHScroll(page)).toBeLessThanOrEqual(0);
      const group = await page.getByRole("group", { name: "Verificación anti-robots" }).boundingBox();
      const card = await page.getByRole("heading", { level: 1, name: "Crear cuenta" }).evaluate((h) => h.parentElement!.getBoundingClientRect().toJSON());
      expect(group!.x).toBeGreaterThanOrEqual(card.x);
      expect(group!.x + group!.width).toBeLessThanOrEqual(card.x + card.width);
      expect(group!.width).toBeGreaterThanOrEqual(300); // el widget normal mide 300 px
      expect(await serious(page)).toEqual([]);
      if (SHOTS && width !== 1280) await page.screenshot({ path: `${SHOTS}/14c-registro-${width}.png`, fullPage: true });
    });
  }

  test("modo cerrado: aviso informativo con enlace a Iniciar sesión (≥ 44 px) y axe limpio a 360 px", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    await page.route("**/api/v1/config/public", (r) =>
      r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ registration: { open: false, captcha: null } }) }),
    );
    await page.goto("/register");
    await expect(page.getByText("El registro está cerrado por ahora.")).toBeVisible();
    const link = page.getByRole("main").getByRole("link", { name: "Iniciar sesión" });
    expect((await link.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    expect(await noHScroll(page)).toBeLessThanOrEqual(0);
    expect(await serious(page)).toEqual([]);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/14c-registro-cerrado-360.png`, fullPage: true });
  });
});

test.describe("/account (14c)", () => {
  for (const width of WIDTHS) {
    test(`a ${width} px: axe, sin scroll horizontal y ${width >= 768 ? "2 columnas" : "1 columna"}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await newUserLoggedIn(page, "cuenta14c");
      await page.goto("/account");
      await expect(page.getByRole("heading", { level: 1, name: "Cuenta" })).toBeVisible();
      await expect(page.getByRole("heading", { level: 2, name: "Perfil" })).toBeVisible();
      await expect(page.getByRole("progressbar", { name: "Análisis usados hoy" })).toBeVisible();
      expect(await noHScroll(page)).toBeLessThanOrEqual(0);
      const perfil = await page.getByRole("heading", { level: 2, name: "Perfil" }).evaluate((h) => h.closest("section")!.getBoundingClientRect().toJSON());
      const cuota = await page.getByRole("heading", { level: 2, name: "Análisis de fotos de hoy" }).evaluate((h) => h.closest("section")!.getBoundingClientRect().toJSON());
      if (width >= 768) expect(Math.abs(perfil.y - cuota.y)).toBeLessThan(2);
      else expect(cuota.y).toBeGreaterThan(perfil.y);
      for (const name of ["Cerrar sesión", "Borrar mi cuenta"]) {
        expect((await page.locator("#contenido").getByRole("button", { name, exact: true }).boundingBox())!.height).toBeGreaterThanOrEqual(44);
      }
      expect(await serious(page)).toEqual([]);
      if (SHOTS && width !== 1280) await page.screenshot({ path: `${SHOTS}/14c-cuenta-${width}.png`, fullPage: true });
    });
  }

  test("borrar la cuenta: contraseña errónea no borra nada y la correcta cierra la sesión", async ({ page }) => {
    await newUserLoggedIn(page, "borrar14c");
    await page.goto("/account");
    await page.getByRole("button", { name: "Borrar mi cuenta", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Borrar la cuenta" });
    await dialog.getByLabel("Contraseña").fill("incorrecta-123456");
    await dialog.getByRole("button", { name: "Borrar cuenta", exact: true }).click();
    await expect(dialog.getByRole("alert")).toContainText("La contraseña no es correcta. No se ha borrado nada.");
    await dialog.getByLabel("Contraseña").fill(PASSWORD);
    await dialog.getByRole("button", { name: "Borrar cuenta", exact: true }).click();
    await expect(page).toHaveURL(/\/login/);
  });
});
