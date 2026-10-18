import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 14j: Presupuesto (/moves/[id]/budget), presentación. El cálculo, la elección de escenario y el perfil son los de las
// specs 11 y 13 (profile.spec.ts). Con SHOTS_DIR=<ruta> guarda capturas de cada vista.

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
async function pickMunicipality(page: Page, label: RegExp, typed: string, option: RegExp) {
  await page.getByRole("combobox", { name: label }).fill(typed);
  await page.getByRole("option", { name: option }).click();
}

/** Mudanza con «Salón» (con o sin una silla) y origen y destino guardados; termina en /budget. */
async function budgetReady(page: Page, tag: string, withItem = true) {
  await newUserLoggedIn(page, tag);
  const { moveId } = await createMoveAndRoom(page, "Piso presupuesto", "Salón");
  if (withItem) {
    await page.getByRole("button", { name: "Añadir objeto" }).click();
    const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
    await dialog.getByLabel("Buscar en el catálogo").fill("silla");
    await dialog.getByRole("radio", { name: /Silla/ }).first().check();
    await dialog.getByRole("button", { name: "Añadir objeto" }).click();
    await expect(page.getByRole("row", { name: /Silla/ })).toBeVisible();
  }
  await page.goto(`/moves/${moveId}/budget`);
  await expect(page.getByRole("heading", { name: "Faltan datos para calcular" })).toBeVisible();
  await page.getByRole("link", { name: "Ir a Datos de la mudanza" }).click();
  await pickMunicipality(page, /Municipio de origen/, "madrid", /Madrid/);
  await page.getByLabel("Planta de origen").fill("3");
  await page.getByRole("group", { name: "¿Hay ascensor en el origen?" }).getByLabel("No", { exact: true }).check();
  await pickMunicipality(page, /Municipio de destino/, "barcelona", /Barcelona/);
  await page.getByRole("group", { name: "¿Hay ascensor en el destino?" }).getByLabel("Sí", { exact: true }).check();
  await page.getByRole("button", { name: "Guardar" }).click();
  await expect(page).toHaveURL(`/moves/${moveId}/budget`);
  await expect(page.getByRole("form", { name: "Datos del presupuesto" })).toBeVisible();
  return { moveId };
}
const calculate = async (page: Page) => {
  await page.getByRole("button", { name: /Guardar y calcular presupuesto/ }).click();
  await expect(page.getByRole("list", { name: /Comparación de los tres escenarios/ })).toBeVisible();
  await page.waitForLoadState("networkidle");
};

for (const width of [360, 768, 1280]) {
  test.describe(`Presupuesto a ${width} px (spec 14j)`, () => {
    test.use({ viewport: { width, height: 900 } });

    test("con resultado y con escenario elegido: axe y sin scroll horizontal", async ({ page }) => {
      await budgetReady(page, `h14j${width}`);
      await expect(page.locator("main img[src$='route.svg']")).toHaveCount(1);
      expect(await overflow(page), "formulario").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "formulario").toEqual([]);
      await calculate(page);
      expect(await overflow(page), "resultado").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "resultado").toEqual([]);
      await shot(page, `budget-${width}`);
      await page.getByRole("button", { name: /Elegir este escenario: Por tu cuenta/ }).click();
      await expect(page.getByText("Elegido", { exact: true })).toBeVisible();
      expect(await overflow(page), "elegido").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "elegido").toEqual([]);
      await shot(page, `budget-chosen-${width}`);
    });

    test("faltan datos, sin inventario (NO_INVENTORY) y 429 con cuenta atrás: axe y sin scroll horizontal", async ({ page }) => {
      await newUserLoggedIn(page, `h14jvacio${width}`);
      const { moveId } = await createMoveAndRoom(page, "Piso sin datos", "Salón");
      await page.goto(`/moves/${moveId}/budget`);
      await expect(page.getByRole("heading", { name: "Faltan datos para calcular" })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await overflow(page), "faltan datos").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "faltan datos").toEqual([]);
      await shot(page, `budget-missing-${width}`);

      // sin inventario: datos de origen y destino, pero ningún objeto
      await page.getByRole("link", { name: "Ir a Datos de la mudanza" }).click();
      await pickMunicipality(page, /Municipio de origen/, "madrid", /Madrid/);
      await pickMunicipality(page, /Municipio de destino/, "barcelona", /Barcelona/);
      await page.getByRole("button", { name: "Guardar" }).click();
      await expect(page).toHaveURL(`/moves/${moveId}/budget`);
      await page.getByRole("button", { name: /Guardar y calcular presupuesto/ }).click();
      await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toBeVisible();
      expect(await overflow(page), "NO_INVENTORY").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "NO_INVENTORY").toEqual([]);

      // 429 simulado con cuenta atrás
      await page.route("**/api/v1/moves/*/budget", (route) =>
        route.fulfill({ status: 429, headers: { "retry-after": "20" }, contentType: "application/json", body: JSON.stringify({ error: { code: "RATE_LIMITED", message: "x" } }) }),
      );
      await page.getByRole("button", { name: /Guardar y calcular presupuesto/ }).click();
      await expect(page.getByRole("button", { name: /Espera \d+ s/ })).toBeVisible();
      expect(await overflow(page), "429").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "429").toEqual([]);
    });
  });
}

test.describe("Presupuesto: composición y comportamiento a 1920 px (spec 14j)", () => {
  test.use({ viewport: { width: 1920, height: 1000 } });

  test("ancho fluido, tarjetas de origen/destino y formulario, tres escenarios en una fila y mapa", async ({ page }) => {
    await budgetReady(page, "h14jcompo");
    await calculate(page);
    const main = await page.locator("main").boundingBox();
    expect(main!.width).toBeGreaterThanOrEqual(1920 - 248 - 2); // sin max-width de 896 px
    const place = await page.getByRole("region", { name: "Datos de la mudanza" }).boundingBox();
    const form = await page.getByRole("form", { name: "Datos del presupuesto" }).boundingBox();
    expect(place!.width).toBeGreaterThan(main!.width - 120);
    expect(form!.width).toBeGreaterThan(main!.width - 120);
    const ys = await page.getByRole("list", { name: /Comparación de los tres escenarios/ }).getByRole("heading", { level: 3 }).evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
    expect(ys).toHaveLength(3);
    expect(new Set(ys).size, "tres escenarios en una fila").toBe(1);
    await expect(page.getByRole("region", { name: "Empresas cercanas" })).toBeVisible();
    for (const name of ["Guardar y calcular presupuesto", "Borrar los datos del presupuesto"]) {
      const box = await page.getByRole("button", { name }).boundingBox();
      expect(box!.height).toBeGreaterThanOrEqual(44);
    }
    await shot(page, "budget-1920");
  });

  test("elegir y quitar escenario con persistencia al recargar; «Editar datos» vuelve con next", async ({ page }) => {
    const { moveId } = await budgetReady(page, "h14jelegir");
    await calculate(page);
    await page.getByRole("button", { name: /Elegir este escenario: Empresa con embalaje/ }).click();
    await expect(page.getByText("Elegido", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Mostrar datos" })).toBeVisible(); // elegir pliega los datos de entrada
    await expect(page.getByRole("form", { name: "Datos del presupuesto" })).toBeHidden();
    await page.reload();
    await expect(page.getByText("Elegido", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Mostrar datos" })).toBeVisible(); // y entran plegados con un escenario elegido
    await page.getByRole("button", { name: "Mostrar datos" }).click();
    await expect(page.getByRole("form", { name: "Datos del presupuesto" })).toBeVisible();
    await page.getByRole("button", { name: /Quitar elección: Empresa con embalaje/ }).click();
    await expect(page.getByText("Elegido", { exact: true })).toHaveCount(0);
    // tras recargar con un escenario elegido los datos entran plegados; al quitar la elección vuelven a verse
    await expect(page.getByRole("link", { name: "Editar datos" })).toBeVisible();
    await page.getByRole("link", { name: "Editar datos" }).click();
    await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/details\\?next=`));
  });

  test("borrar los datos con confirmación y peticiones al entrar", async ({ page }) => {
    const { moveId } = await budgetReady(page, "h14jborrar");
    await calculate(page);
    const seen: string[] = [];
    page.on("request", (r) => {
      const url = new URL(r.url());
      if (r.method() === "GET" && /\/api\/v1\/moves\/[^/]+\/(budget|budget\/inputs|profile)$/.test(url.pathname)) seen.push(url.pathname.replace(moveId, "{id}"));
    });
    await page.goto(`/moves/${moveId}/budget`);
    await expect(page.getByRole("list", { name: /Comparación de los tres escenarios/ })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const count = (suffix: string) => seen.filter((p) => p.endsWith(suffix)).length;
    // Mismas peticiones que antes del rediseño (medido en main): budget/inputs se pide 3 veces (duplicación conocida), budget 1 y profile 1
    expect(count("/budget/inputs"), "budget/inputs").toBeLessThanOrEqual(3);
    expect(seen.filter((p) => p.endsWith("/budget")).length, "budget").toBe(1);
    expect(count("/profile"), "profile").toBeLessThanOrEqual(1);

    await page.getByRole("button", { name: "Borrar los datos del presupuesto" }).click();
    const dialog = page.getByRole("dialog", { name: "Borrar los datos del presupuesto" });
    await dialog.getByRole("button", { name: "Cancelar" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Borrar los datos del presupuesto" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Borrar", exact: true }).click();
    await expect(page.getByText("Datos del presupuesto borrados.")).toBeVisible();
    await expect(page.getByRole("list", { name: /Comparación de los tres escenarios/ })).toHaveCount(0);
  });
});
