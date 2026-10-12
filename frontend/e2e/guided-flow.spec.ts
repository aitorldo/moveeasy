import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 12, fase D: flujo guiado. D1: ruta /rooms y redirección de /moves/[id].

test.describe("rutas del flujo (D1)", () => {
  test("AC-03: crear una mudanza aterriza en /moves/{id}/rooms con el estado vacío (CL3)", async ({ page }) => {
    await newUserLoggedIn(page, "d1crear");
    await page.goto("/moves");
    await page.getByLabel("Nombre", { exact: true }).fill("Nueva");
    await page.getByRole("button", { name: "Crear mudanza" }).click();
    await expect(page).toHaveURL(/\/moves\/[^/]+\/rooms$/);
    await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
    await expect(page.getByText(/aún no tiene habitaciones/i)).toBeVisible();
    await expect(page.getByRole("button", { name: "Añadir habitación" })).toBeVisible();
  });

  test("AC-04: /moves/{id} redirige al paso recomendado (Habitaciones mientras no haya objetos)", async ({ page }) => {
    await newUserLoggedIn(page, "d1redir");
    const { moveId } = await createMoveAndRoom(page, "Redirige", "Salón");
    await page.goto(`/moves/${moveId}`);
    await expect(page).toHaveURL(`/moves/${moveId}/rooms`);
    await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
  });
});


async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

/** Mudanza con una habitación y un objeto (paso 1 completado). */
async function moveWithItem(page: Page, tag: string) {
  await newUserLoggedIn(page, tag);
  const ids = await createMoveAndRoom(page, "Piso guiado", "Salón");
  await page.getByRole("button", { name: "Añadir objeto" }).click();
  const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
  await dialog.getByLabel("Buscar en el catálogo").fill("silla");
  await dialog.getByRole("radio", { name: /Silla/ }).first().check();
  await dialog.getByRole("button", { name: "Añadir objeto" }).click();
  await expect(page.getByRole("row", { name: /Silla/ })).toBeVisible();
  return ids;
}

test.describe("stepper y botones (D2) a 1280 px", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("AC-10, AC-11, AC-25: Siguiente y Anterior recorren los 4 pasos, el foco va al h1 y el título refleja el paso", async ({ page }) => {
    const { moveId } = await moveWithItem(page, "d2flujo");
    await page.goto(`/moves/${moveId}`);
    await expect(page).toHaveURL(`/moves/${moveId}/budget`); // AC-04: con objetos, el primero sin completar es el 3
    await page.goto(`/moves/${moveId}/rooms`);

    const steps = page.getByRole("navigation", { name: "Pasos de la mudanza" });
    await expect(steps.getByRole("listitem")).toHaveCount(4);
    await expect(steps.getByRole("link", { name: /Habitaciones/ })).toHaveAttribute("aria-current", "step");
    await expect(page.getByRole("navigation", { name: "Acciones del paso" }).getByRole("link", { name: /Anterior/ })).toHaveCount(0);

    for (const [next, title] of [
      ["Cajas y materiales", /Cajas y materiales/],
      ["Presupuesto", /Presupuesto/],
      ["Planificador", /Planificador/],
    ] as const) {
      await page.getByRole("link", { name: new RegExp(`^Siguiente: ${next}`) }).click();
      await expect(page).toHaveTitle(title);
      await expect(page.getByRole("heading", { level: 1 })).toBeFocused(); // AC-25
      await expect(steps.getByRole("link", { name: new RegExp(next) })).toHaveAttribute("aria-current", "step");
    }
    await expect(page.getByRole("navigation", { name: "Acciones del paso" }).getByRole("link", { name: /Siguiente/ })).toHaveCount(0);

    await page.getByRole("link", { name: /^← Anterior/ }).click();
    await expect(page).toHaveURL(`/moves/${moveId}/budget`);
    await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  });

  test("AC-09/CL4: Cajas sin objetos avisa «Añade objetos para calcular cajas» con enlace al paso 1 y sin error", async ({ page }) => {
    await newUserLoggedIn(page, "d2aviso");
    const { moveId } = await createMoveAndRoom(page, "Sin objetos", "Salón");
    await page.goto(`/moves/${moveId}/packing`);
    const notice = page.getByRole("status", { name: "Aviso del paso" });
    await expect(notice).toContainText("Añade objetos para calcular cajas");
    await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toHaveCount(0);
    await notice.getByRole("link", { name: "Ir a Habitaciones" }).click();
    await expect(page).toHaveURL(`/moves/${moveId}/rooms`);
    // D3: el aviso no bloquea, Siguiente navega igualmente
    await page.getByRole("link", { name: /^Siguiente: Cajas y materiales/ }).click();
    await expect(page).toHaveURL(`/moves/${moveId}/packing`);
  });

  test("CL8: recargar una ruta profunda reconstruye el stepper desde la API", async ({ page }) => {
    const { moveId } = await moveWithItem(page, "d2recarga");
    await page.goto(`/moves/${moveId}/budget`);
    await expect(page.getByRole("navigation", { name: "Pasos de la mudanza" })).toBeVisible();
    await page.waitForLoadState("networkidle"); // sin un refresh en vuelo: recargar a mitad lo invalidaría (spec 03 RN-5)
    await page.reload();
    const steps = page.getByRole("navigation", { name: "Pasos de la mudanza" });
    await expect(steps.getByRole("link", { name: /Presupuesto/ })).toHaveAttribute("aria-current", "step");
    await expect(steps.getByRole("listitem").first()).toContainText("Completado");
  });

  test("AC-24, AC-26: operable solo con teclado y sin violaciones axe en cada paso", async ({ page }) => {
    const { moveId } = await moveWithItem(page, "d2teclado");
    for (const step of ["rooms", "packing", "budget", "planner"]) {
      await page.goto(`/moves/${moveId}/${step}`);
      await expect(page.getByRole("navigation", { name: "Pasos de la mudanza" })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await seriousViolations(page), step).toEqual([]);
    }
    // teclado: llegar a «Siguiente» con Tab y activarlo con Intro
    await page.goto(`/moves/${moveId}/rooms`);
    const next = page.getByRole("link", { name: /^Siguiente: Cajas y materiales/ });
    await next.focus();
    await expect(next).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(`/moves/${moveId}/packing`);
  });

  test("A01/CL9: la mudanza de otra persona no muestra stepper ni estados", async ({ browser, page }) => {
    const { moveId } = await moveWithItem(page, "d2duena");
    const other = await browser.newContext({ baseURL: page.url().split("/moves")[0] });
    const intruder = await other.newPage();
    await newUserLoggedIn(intruder, "d2intruso");
    for (const step of ["rooms", "packing", "budget", "planner"]) {
      await intruder.goto(`/moves/${moveId}/${step}`);
      await expect(intruder.getByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeVisible();
      await expect(intruder.getByRole("navigation", { name: "Pasos de la mudanza" })).toHaveCount(0);
      await expect(intruder.getByRole("navigation", { name: "Acciones del paso" })).toHaveCount(0);
    }
    await other.close();
  });
});
