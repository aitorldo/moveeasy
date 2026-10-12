import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, loginViaUi, newUserLoggedIn, PASSWORD } from "./helpers";

// Spec 12 fase F1: mudanza por defecto (R5.12; AC-28) y desplegable con acceso directo a los pasos
// (R5.13, R5.14; AC-29, AC-30, AC-31).

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

const noHorizontalScroll = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

const steps = (page: Page) => page.getByRole("list", { name: "Pasos de la mudanza activa" });

/** «Vieja» se crea primero, «Nueva» después, y luego se vuelve a tocar «Vieja» (una habitación más). */
async function twoMovesOldestTouchedLast(page: Page, tag: string) {
  const email = await newUserLoggedIn(page, tag);
  const old = await createMoveAndRoom(page, "Vieja", "Salón");
  await createMoveAndRoom(page, "Nueva", "Cocina");
  await page.goto(`/moves/${old.moveId}/rooms`);
  await page.getByRole("button", { name: "Añadir habitación" }).click();
  const dialog = page.getByRole("dialog", { name: "Añadir habitación" });
  await dialog.getByLabel("Nombre de la habitación").fill("Baño");
  await dialog.getByRole("button", { name: "Añadir", exact: true }).click();
  await expect(page.getByRole("link", { name: "Baño", exact: true })).toBeVisible();
  await page.waitForLoadState("networkidle");
  return { email, old };
}

test.describe("mudanza por defecto (AC-28)", () => {
  test("tras cerrar sesión y volver a entrar, Inicio muestra la modificada más recientemente (no la creada última)", async ({ page }) => {
    const { email } = await twoMovesOldestTouchedLast(page, "f1defecto");
    await page.getByRole("button", { name: "Cerrar sesión" }).first().click();
    await expect(page).toHaveURL(/\/login/);
    expect(await page.evaluate(() => localStorage.getItem("moveeasy.lastMoveId"))).toBeNull(); // AC-07
    await loginViaUi(page, email, PASSWORD);
    await expect(page.getByRole("heading", { level: 1, name: "Inicio" })).toBeVisible();
    // «Vieja» recibió actividad después de crear «Nueva»: es la que se muestra
    await expect(page.getByRole("region", { name: "Vieja" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Mudanza activa: Vieja" })).toBeVisible();
    expect(await page.evaluate(() => localStorage.getItem("moveeasy.lastMoveId"))).toBeNull(); // la por defecto no se guarda
  });
});

for (const vp of [
  { name: "360", width: 360, height: 740 },
  { name: "1280", width: 1280, height: 800 },
] as const) {
  test.describe(`desplegable de la cabecera a ${vp.name} px`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height } });

    test("AC-29: desde Inicio, Cuenta y otro paso se llega a cualquier paso en un clic", async ({ page }) => {
      const { old } = await twoMovesOldestTouchedLast(page, `f1pasos${vp.name}`);
      // Cierra y entra de nuevo para que la activa sea la por defecto («Vieja»), sin última abierta
      await page.evaluate(() => localStorage.removeItem("moveeasy.lastMoveId"));
      for (const from of ["/", "/account", `/moves/${old.moveId}/rooms`]) {
        await page.goto(from);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        await page.getByRole("button", { name: /^Mudanza activa:/ }).click();
        await expect(steps(page).getByRole("listitem")).toHaveCount(4);
        const planner = steps(page).getByRole("link", { name: /Planificador/ });
        await expect(planner).toBeVisible();
        await planner.click();
        await expect(page).toHaveURL(/\/moves\/[^/]+\/planner$/);
      }
    });

    test("AC-30: operable solo con teclado, sin scroll horizontal y sin violaciones axe", async ({ page }) => {
      await twoMovesOldestTouchedLast(page, `f1teclado${vp.name}`);
      await page.goto("/");
      const button = page.getByRole("button", { name: /^Mudanza activa:/ });
      await button.focus();
      await page.keyboard.press("Enter");
      await expect(button).toHaveAttribute("aria-expanded", "true");
      expect(await noHorizontalScroll(page), "scroll horizontal").toBeLessThanOrEqual(0);
      await expect(steps(page).getByRole("link", { name: /Habitaciones/ })).toContainText(/Completado|Pendiente|En curso|Falta/);
      expect(await seriousViolations(page), "axe").toEqual([]);

      for (const link of await steps(page).getByRole("link").all()) {
        const box = await link.boundingBox();
        expect(box!.height).toBeGreaterThanOrEqual(44);
      }
      await page.keyboard.press("Tab");
      await expect(steps(page).getByRole("link").first()).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(button).toBeFocused();
      await expect(button).toHaveAttribute("aria-expanded", "false");
      await page.keyboard.press(" ");
      await expect(button).toHaveAttribute("aria-expanded", "true");
      await page.keyboard.press("Escape");
    });

    test("AC-31: elegir otra mudanza lleva a su paso recomendado y actualiza «última abierta»", async ({ page }) => {
      const { old } = await twoMovesOldestTouchedLast(page, `f1cambio${vp.name}`);
      await page.goto(`/moves/${old.moveId}/rooms`);
      await page.getByRole("button", { name: "Mudanza activa: Vieja" }).click();
      await page.getByRole("list", { name: "Otras mudanzas" }).getByRole("link", { name: /Nueva/ }).click();
      await expect(page).toHaveURL(/\/moves\/[^/]+\/rooms$/); // sin objetos, el paso recomendado es Habitaciones
      await expect(page.getByRole("button", { name: "Mudanza activa: Nueva" })).toBeVisible();
      const stored = await page.evaluate(() => localStorage.getItem("moveeasy.lastMoveId"));
      expect(stored).not.toBe(old.moveId);
      expect(page.url()).toContain(stored ?? "no-hay-id");
    });
  });
}
