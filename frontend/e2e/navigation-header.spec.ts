import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 12, fase C: cabecera con mudanza activa y migas (R5.x, R9.2, R10.4; AC-06, AC-18, AC-24, AC-26).

const VIEWPORTS = [
  { name: "móvil 360", width: 360, height: 740, mobile: true },
  { name: "escritorio 1280", width: 1280, height: 800, mobile: false },
] as const;

async function noHorizontalScroll(page: Page, where: string) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow, `scroll horizontal en ${where}`).toBeLessThanOrEqual(0);
}

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

for (const vp of VIEWPORTS) {
  test.describe(`cabecera y migas a ${vp.name}`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height } });

    test("selector con la mudanza activa, migas, sin scroll horizontal y sin violaciones axe", async ({ page }) => {
      await newUserLoggedIn(page, "cabecera");
      // CL10: 80 caracteres (máximo del servidor) y sin espacios, el peor caso para el layout
      const long = "Mudanza-con-un-nombre-larguisimo-sin-espacios-".repeat(2).slice(0, 80);
      const { moveId, roomId } = await createMoveAndRoom(page, long, "Salón");

      for (const path of [`/moves/${moveId}/rooms`, `/moves/${moveId}/budget`, `/moves/${moveId}/rooms/${roomId}`, "/account", "/"]) {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        // R5.3 / R5.4: dentro de la mudanza la de la URL; fuera, la última abierta
        const selector = page.getByRole("button", { name: /^Mudanza activa:/ });
        await expect(selector, path).toBeVisible();
        await expect(selector).toHaveAttribute("title", long); // CL10: nombre completo en el tooltip
        await expect(page.getByRole("link", { name: "MoveEasy" })).toBeVisible();
        await noHorizontalScroll(page, path);

        const crumbs = page.getByRole("navigation", { name: "Migas de pan" });
        if (path.startsWith("/moves/")) {
          await expect(crumbs).toBeVisible();
          if (vp.mobile) {
            // R5.6: solo el nivel superior
            await expect(crumbs.getByRole("link")).toHaveCount(1);
            await expect(crumbs.getByRole("link", { name: /^Volver a / })).toBeVisible();
          } else {
            await expect(crumbs.getByRole("listitem").last()).toHaveAttribute("aria-current", "page");
            await expect(crumbs.getByRole("link", { name: "Mudanzas" })).toBeVisible();
          }
        } else {
          await expect(crumbs).toHaveCount(0);
        }
        await page.waitForLoadState("networkidle");
        expect(await seriousViolations(page), path).toEqual([]);
      }
    });

    test("Cuenta y Cerrar sesión: menú colapsado en móvil, barra completa en escritorio", async ({ page }) => {
      await newUserLoggedIn(page, "menu");
      const logout = page.getByRole("button", { name: "Cerrar sesión" });
      if (vp.mobile) {
        await expect(logout).toBeHidden();
        const menu = page.getByRole("button", { name: "Menú" });
        await expect(menu).toHaveAttribute("aria-expanded", "false");
        const box = await menu.boundingBox();
        expect(box!.width).toBeGreaterThanOrEqual(44);
        expect(box!.height).toBeGreaterThanOrEqual(44);
        await menu.click();
        await expect(logout).toBeVisible();
        await page.keyboard.press("Escape");
        await expect(logout).toBeHidden();
        await expect(menu).toBeFocused();
      } else {
        await expect(page.getByRole("button", { name: "Menú" })).toBeHidden();
        await expect(logout).toBeVisible();
        await expect(page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: "Cuenta" })).toBeVisible();
      }
    });
  });
}

test.describe("teclado y selector (AC-24, R5.8)", () => {
  test("se abre con Enter, se recorre con Tab, Escape devuelve el foco y se navega a otra mudanza", async ({ page }) => {
    await newUserLoggedIn(page, "teclado");
    const first = await createMoveAndRoom(page, "Primera", "Salón");
    await createMoveAndRoom(page, "Segunda", "Cocina");

    await page.goto(`/moves/${first.moveId}/rooms`);
    const selector = page.getByRole("button", { name: "Mudanza activa: Primera" });
    await selector.focus();
    await expect(selector).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(selector).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("Tab");
    await expect(page.getByRole("list", { name: "Pasos de la mudanza activa" }).getByRole("link").first()).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(selector).toBeFocused();
    await expect(selector).toHaveAttribute("aria-expanded", "false");

    await page.keyboard.press("Enter");
    await page.getByRole("list", { name: "Otras mudanzas" }).getByRole("link", { name: /Segunda/ }).click();
    // /moves/{id} redirige al paso recomendado (spec 12, AC-04)
    await expect(page).toHaveURL(/\/moves\/[^/]+\/rooms$/);
    await expect(page.getByRole("button", { name: "Mudanza activa: Segunda" })).toBeVisible();
  });

  test("R5.2: sin mudanzas el selector es «Crear mi primera mudanza»", async ({ page }) => {
    await newUserLoggedIn(page, "vacia");
    await expect(page.getByRole("link", { name: "Crear mi primera mudanza" })).toHaveAttribute("href", "/moves");
  });

  test("AC-05 / R5.5: un lastMoveId ajeno o inexistente se descarta sin error visible", async ({ page }) => {
    await newUserLoggedIn(page, "descarta");
    await createMoveAndRoom(page, "Mía", "Salón");
    await page.evaluate(() => localStorage.setItem("moveeasy.lastMoveId", "44444444-4444-4444-8444-444444444444"));
    await page.goto("/account");
    // sin última abierta válida se aplica la mudanza por defecto (R5.12): no hay selector vacío
    await expect(page.getByRole("button", { name: "Mudanza activa: Mía" })).toBeVisible();
    await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toHaveCount(0);
    expect(await page.evaluate(() => localStorage.getItem("moveeasy.lastMoveId"))).toBeNull();
  });
});
