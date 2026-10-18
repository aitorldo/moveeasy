import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 13: datos de la mudanza unificados y decisión de escenario en el presupuesto.

const iso = (days: number) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

async function pickMunicipality(page: Page, label: RegExp, typed: string, option: RegExp) {
  const input = page.getByRole("combobox", { name: label });
  await input.fill(typed);
  await page.getByRole("option", { name: option }).click();
}

/** Mudanza SIN fecha, con una habitación y un objeto (hay con qué calcular el presupuesto). */
async function moveWithItem(page: Page, tag: string) {
  await newUserLoggedIn(page, tag);
  const ids = await createMoveAndRoom(page, "Piso datos", "Salón");
  await page.getByRole("button", { name: "Añadir objeto" }).click();
  const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
  await dialog.getByLabel("Buscar en el catálogo").fill("silla");
  await dialog.getByRole("radio", { name: /Silla/ }).first().check();
  await dialog.getByRole("button", { name: "Añadir objeto" }).click();
  await expect(page.getByRole("row", { name: /Silla/ })).toBeVisible();
  return ids;
}

test.describe("Datos de la mudanza (spec 13)", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("crear sin fecha → datos → elegir escenario → planificador sin preguntas duplicadas → cambiar la fecha → aviso", async ({ page }) => {
    const { moveId } = await moveWithItem(page, "p13flujo");

    // 1. Presupuesto sin datos: estado vacío con enlace; los pasos no se bloquean
    await page.goto(`/moves/${moveId}/budget`);
    await expect(page.getByRole("heading", { name: "Faltan datos para calcular" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Pasos de la mudanza" }).getByRole("listitem")).toHaveCount(5);

    // 2. «Datos de la mudanza»: fecha, origen y destino, una sola vez
    await page.getByRole("link", { name: "Ir a Datos de la mudanza" }).click();
    await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/details\\?next=`));
    await expect(page.getByRole("heading", { level: 1, name: "Datos de la mudanza" })).toBeVisible();
    const steps = page.getByRole("navigation", { name: "Pasos de la mudanza" });
    await expect(steps.getByRole("listitem")).toHaveCount(5); // es el primer paso, antes de Habitaciones
    await expect(steps.getByRole("link", { name: /Datos de la mudanza/ })).toHaveAttribute("aria-current", "step");
    await expect(page.getByText(/Indica una sola vez los datos de tu mudanza/)).toBeVisible();
    await page.getByLabel("Fecha de la mudanza").fill(iso(60));
    await pickMunicipality(page, /Municipio de origen/, "madrid", /Madrid/);
    await page.getByLabel("Planta de origen").fill("3");
    await page.getByRole("group", { name: "¿Hay ascensor en el origen?" }).getByLabel("No", { exact: true }).check();
    await pickMunicipality(page, /Municipio de destino/, "barcelona", /Barcelona/);
    await page.getByRole("group", { name: "¿Hay ascensor en el destino?" }).getByLabel("Sí", { exact: true }).check();
    expect(await seriousViolations(page)).toEqual([]);
    await page.getByRole("button", { name: "Guardar" }).click();

    // 3. Vuelve al presupuesto (next seguro) y calcula con esos datos
    await expect(page).toHaveURL(`/moves/${moveId}/budget`);
    const card = page.getByRole("region", { name: "Datos de la mudanza" });
    await expect(card).toContainText("Madrid (Madrid) · planta 3 · sin ascensor");
    await page.getByRole("button", { name: /Guardar y calcular presupuesto/ }).click();
    // 14j: la tabla comparativa pasa a una lista de tarjetas con el mismo nombre; los importes se leen de su texto
    const table = page.getByRole("list", { name: /Comparación de los tres escenarios/ });
    await expect(table).toBeVisible();
    const amounts = await table.getByText(/€/).allInnerTexts();

    // 4. Elegir escenario: marca «Elegido» y no cambia ningún importe
    await page.getByRole("button", { name: /Elegir este escenario: Por tu cuenta/ }).click();
    await expect(table.getByText("Elegido")).toBeVisible();
    expect(await table.getByText(/€/).allInnerTexts()).toEqual(amounts);
    expect(await seriousViolations(page)).toEqual([]);

    // 5. Planificador: solo sus preguntas propias y el modo derivado del escenario
    await page.goto(`/moves/${moveId}/planner`);
    await expect(page.getByRole("button", { name: "Crear mi planificador" })).toBeVisible();
    await expect(page.getByLabel("Fecha de la mudanza")).toHaveCount(0);
    await expect(page.getByRole("group", { name: "¿Cómo te vas a mudar?" })).toHaveCount(0);
    await expect(page.getByRole("group", { name: /¿Hay ascensor en la vivienda/ })).toHaveCount(0);
    await expect(page.getByRole("checkbox", { name: "Me cambio de municipio" })).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Datos de la mudanza" })).toContainText("Por tu cuenta");
    await page.getByRole("button", { name: "Crear mi planificador" }).click();
    await expect(page.getByText(/Planificador creado con \d+ tareas/)).toBeVisible();
    await expect(page.getByRole("status", { name: "Aviso de datos cambiados" })).toHaveCount(0);

    // 6. Cambiar la fecha → aviso en el planificador, sin regenerar nada solo
    await page.goto(`/moves/${moveId}/details`);
    await page.getByLabel("Fecha de la mudanza").fill(iso(75));
    await page.getByRole("button", { name: "Guardar" }).click();
    await expect(page.getByText("Datos de la mudanza guardados.")).toBeVisible();
    await page.goto(`/moves/${moveId}/planner`);
    const notice = page.getByRole("status", { name: "Aviso de datos cambiados" });
    await expect(notice).toContainText("Los datos de la mudanza han cambiado desde que creaste el planificador");
    await expect(page.getByText(/Fecha con la que se calcularon las tareas/)).toBeVisible();
    expect(await seriousViolations(page)).toEqual([]);
    await notice.getByRole("button", { name: "Revisar y regenerar" }).click();
    const dialog = page.getByRole("dialog", { name: "Confirmar los cambios" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Aplicar cambios" }).click();
    await expect(notice).toHaveCount(0);
  });

  test("A01: los datos de la mudanza de otra persona no se ven (404) y el destino de next solo vale dentro de la mudanza", async ({ browser, page }) => {
    const { moveId } = await moveWithItem(page, "p13duena");
    const other = await browser.newContext({ baseURL: page.url().split("/moves")[0] });
    const intruder = await other.newPage();
    await newUserLoggedIn(intruder, "p13intruso");
    await intruder.goto(`/moves/${moveId}/details`);
    await expect(intruder.getByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeVisible();
    await other.close();

    await page.goto(`/moves/${moveId}/details?next=${encodeURIComponent("https://evil.example/")}`);
    await expect(page.getByRole("heading", { level: 1, name: "Datos de la mudanza" })).toBeVisible();
    await expect(page.getByRole("link", { name: /sin guardar/ })).toHaveCount(0);
  });

  test("móvil: «Editar datos» y los enlaces se alcanzan sin scroll horizontal", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    const { moveId } = await moveWithItem(page, "p13movil");
    for (const step of ["budget", "planner"]) {
      await page.goto(`/moves/${moveId}/${step}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
      expect(overflow, step).toBe(false);
    }
    await page.goto(`/moves/${moveId}/details`);
    await expect(page.getByRole("heading", { level: 1, name: "Datos de la mudanza" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)).toBe(false);
    expect(await seriousViolations(page)).toEqual([]);
  });
});
