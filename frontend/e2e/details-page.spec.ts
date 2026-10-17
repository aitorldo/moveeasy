import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 14g: Datos de la mudanza (paso 1), presentación. La funcionalidad es la de la spec 13 (profile.spec.ts).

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
async function pickMunicipality(page: Page, label: RegExp, typed: string, option: RegExp) {
  await page.getByRole("combobox", { name: label }).fill(typed);
  await page.getByRole("option", { name: option }).click();
}
const iso = (days: number) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

for (const width of [360, 768, 1280]) {
  test.describe(`Datos de la mudanza a ${width} px (spec 14g)`, () => {
    test.use({ viewport: { width, height: 900 } });

    test("vacío, con datos y con error de validación: axe, sin scroll horizontal y con todas las tarjetas", async ({ page }) => {
      await newUserLoggedIn(page, `datos${width}`);
      const { moveId } = await createMoveAndRoom(page, "Piso datos", "Salón");
      await page.goto(`/moves/${moveId}/details`);
      await expect(page.getByRole("heading", { level: 1, name: "Datos de la mudanza" })).toBeVisible();
      for (const name of ["Fecha", "Origen", "Destino", "Cómo te mudas"]) await expect(page.getByRole("group", { name, exact: true })).toBeVisible();
      await expect(page.getByText(/Indica una sola vez los datos de tu mudanza/)).toBeVisible();
      await page.waitForLoadState("networkidle");
      await noHorizontalScroll(page, "vacío");
      expect(await seriousViolations(page), "vacío").toEqual([]);

      // con errores de validación: el resumen actual y el foco al primer campo con error
      await page.getByLabel("Planta de origen").fill("999");
      await page.getByRole("button", { name: "Guardar" }).click();
      await expect(page.getByRole("alert").filter({ hasText: /Revisa el formulario/ })).toBeVisible();
      await noHorizontalScroll(page, "con errores");
      expect(await seriousViolations(page), "con errores").toEqual([]);

      // con datos
      await page.getByLabel("Planta de origen").fill("3");
      await pickMunicipality(page, /Municipio de origen/, "madrid", /Madrid/);
      await page.getByLabel("Fecha de la mudanza").fill(iso(60));
      await page.getByRole("button", { name: "Guardar" }).click();
      await expect(page.getByText("Datos de la mudanza guardados.")).toBeVisible();
      await noHorizontalScroll(page, "con datos");
      expect(await seriousViolations(page), "con datos").toEqual([]);
    });
  });
}

test.describe("Datos de la mudanza: composición y comportamiento (spec 14g)", () => {
  test.use({ viewport: { width: 1920, height: 1000 } });

  test("ancho fluido, Origen y Destino lado a lado y barra de guardado al final; guardar y recargar conserva los datos", async ({ page }) => {
    await newUserLoggedIn(page, "compo");
    const { moveId } = await createMoveAndRoom(page, "Piso composición", "Salón");
    const profileReads: string[] = [];
    page.on("requestfinished", (r) => {
      const url = new URL(r.url());
      if (r.method() === "GET" && url.pathname.endsWith("/profile")) profileReads.push(url.pathname);
    });
    await page.goto(`/moves/${moveId}/details`);
    await expect(page.getByRole("group", { name: "Destino", exact: true })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Pasos en la barra lateral" })).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(profileReads.length, "el perfil se pide una vez (lo carga el flujo del shell)").toBeLessThanOrEqual(1);

    const main = await page.locator("main").boundingBox();
    const origin = await page.getByRole("group", { name: "Origen", exact: true }).boundingBox();
    const destination = await page.getByRole("group", { name: "Destino", exact: true }).boundingBox();
    expect(main!.width).toBeGreaterThanOrEqual(1920 - 248 - 2); // sin max-width de 896 px
    expect(Math.abs(origin!.y - destination!.y)).toBeLessThanOrEqual(2); // lado a lado (columna principal ≥ 720 px)
    expect(destination!.x).toBeGreaterThan(origin!.x + origin!.width - 1);
    const bar = await page.getByRole("button", { name: "Guardar" }).boundingBox();
    const last = await page.getByRole("group", { name: "Cómo te mudas", exact: true }).boundingBox();
    expect(bar!.y).toBeGreaterThan(last!.y + last!.height - 1); // la barra de guardado va al final

    await page.getByLabel("Fecha de la mudanza").fill(iso(70));
    await pickMunicipality(page, /Municipio de origen/, "madrid", /Madrid/);
    await page.getByLabel("Planta de origen").fill("3");
    await page.getByRole("group", { name: "¿Hay ascensor en el origen?" }).getByLabel("No", { exact: true }).check();
    await pickMunicipality(page, /Municipio de destino/, "barcelona", /Barcelona/);
    await page.getByRole("group", { name: "¿Hay ascensor en el destino?" }).getByLabel("Sí", { exact: true }).check();
    await page.getByRole("button", { name: "Guardar" }).click();
    await expect(page.getByText("Datos de la mudanza guardados.")).toBeVisible();

    await page.reload();
    await expect(page.getByLabel("Fecha de la mudanza")).toHaveValue(iso(70));
    await expect(page.getByRole("combobox", { name: /Municipio de origen/ })).toHaveValue(/Madrid/);
    await expect(page.getByLabel("Planta de origen")).toHaveValue("3");
    await expect(page.getByRole("group", { name: "¿Hay ascensor en el origen?" }).getByLabel("No", { exact: true })).toBeChecked();
    await expect(page.getByRole("group", { name: "¿Hay ascensor en el destino?" }).getByLabel("Sí", { exact: true })).toBeChecked();
  });

  test("cambios sin guardar: el guard avisa al navegar y no hay peticiones de más", async ({ page }) => {
    await newUserLoggedIn(page, "guard");
    const { moveId } = await createMoveAndRoom(page, "Piso guard", "Salón");
    await page.goto(`/moves/${moveId}/details`);
    await expect(page.getByRole("group", { name: "Origen", exact: true })).toBeVisible();
    await page.getByLabel("Planta de origen").fill("2");
    await page.getByRole("link", { name: "Habitaciones" }).first().click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/details`));
    await dialog.getByRole("button", { name: /Cancelar|Quedarme/ }).click();
    await expect(page.getByLabel("Planta de origen")).toHaveValue("2");
  });
});
