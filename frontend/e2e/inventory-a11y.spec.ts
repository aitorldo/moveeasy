import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn, VALID_IMAGE } from "./helpers";

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

test.describe("accesibilidad de las pantallas nuevas (spec 06, CA-16)", () => {
  test("axe: mudanzas, mudanza, habitación, propuesta, diálogos y plan de cajas", async ({ page }) => {
    await newUserLoggedIn(page, "axeinv");
    await page.goto("/moves");
    await expect(page.getByRole("heading", { level: 1, name: "Mis mudanzas" })).toBeVisible();
    expect(await seriousViolations(page), "/moves").toEqual([]);

    const { moveId } = await createMoveAndRoom(page, "Mudanza axe", "Salón");
    await page.getByRole("button", { name: "Añadir objeto" }).click();
    const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
    await expect(dialog.getByRole("radio", { name: /Silla/ }).first()).toBeVisible();
    expect(await seriousViolations(page), "diálogo de alta").toEqual([]);
    await dialog.getByRole("radio", { name: /Silla/ }).first().check();
    await dialog.getByRole("button", { name: "Añadir objeto" }).click();
    await expect(page.getByRole("row", { name: /Silla/ })).toBeVisible();
    expect(await seriousViolations(page), "habitación con objetos").toEqual([]);

    await page.getByRole("tab", { name: /Analizar con IA/ }).click();
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await page.getByRole("button", { name: "Analizar foto", exact: true }).click();
    await expect(page.getByRole("region", { name: /Propuesta del análisis/ })).toBeVisible();
    expect(await seriousViolations(page), "propuesta").toEqual([]);
    await page.getByRole("button", { name: /Asignar Escultura de hierro al catálogo/ }).click();
    await expect(page.getByRole("dialog", { name: "Asignar al catálogo" }).getByRole("radio").first()).toBeVisible();
    expect(await seriousViolations(page), "diálogo de asignar").toEqual([]);
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Guardar en la habitación" }).click();
    await expect(page.getByRole("heading", { name: "Resultado del guardado" })).toBeVisible();

    await page.goto(`/moves/${moveId}/rooms`);
    await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
    expect(await seriousViolations(page), "mudanza").toEqual([]);

    await page.goto(`/moves/${moveId}/packing`);
    await expect(page.getByRole("heading", { name: "Resumen" })).toBeVisible();
    expect(await seriousViolations(page), "plan de cajas").toEqual([]);
    await page.getByRole("button", { name: /Ver detalle de .* de Salón/ }).first().click();
    await expect(page.getByRole("dialog", { name: /Caja/ })).toBeVisible();
    expect(await seriousViolations(page), "detalle de caja").toEqual([]);
  });

  test("solo con teclado: crear una mudanza, abrir y cerrar un diálogo con foco devuelto y foco atrapado", async ({ page }) => {
    await newUserLoggedIn(page, "teclado");
    await page.goto("/moves");
    const name = page.getByLabel("Nombre", { exact: true });
    await name.focus();
    await page.keyboard.type("Mudanza por teclado");
    await page.keyboard.press("Enter"); // envía el formulario
    await expect(page).toHaveURL(/\/moves\/[^/]+\/details$/); // AC-03 (spec 13): aterriza en el primer paso
    await page.goto("/moves");
    await expect(page.getByRole("link", { name: "Mudanza por teclado", exact: true })).toBeVisible();

    const rename = page.getByRole("button", { name: "Renombrar la mudanza Mudanza por teclado" });
    await rename.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Renombrar mudanza" });
    await expect(dialog).toBeVisible();
    // el foco no escapa del diálogo con Tab
    for (let i = 0; i < 6; i++) {
      await page.keyboard.press("Tab");
      expect(await page.evaluate(() => !!document.activeElement?.closest("[role=dialog]"))).toBe(true);
    }
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(rename).toBeFocused();

    const del = page.getByRole("button", { name: "Borrar la mudanza Mudanza por teclado" });
    await del.focus();
    await page.keyboard.press("Enter");
    const confirm = page.getByRole("dialog", { name: "Borrar mudanza" });
    await expect(confirm.getByRole("button", { name: "Cancelar" })).toBeFocused(); // la opción segura
    await page.keyboard.press("Escape");
    await expect(page.getByRole("link", { name: "Mudanza por teclado", exact: true })).toBeVisible();
    await expect(del).toBeFocused();
  });
});
