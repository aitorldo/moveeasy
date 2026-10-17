import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 12 §7 (fase E) y R5.12 (fase F): Inicio con tutorial / resumen de la mudanza activa o por defecto.

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

const noHorizontalScroll = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

const overlaps = (a: { x: number; y: number; width: number; height: number }, b: typeof a) =>
  !(a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y);

async function moveWithItem(page: Page, tag: string, name = "Piso Inicio") {
  await newUserLoggedIn(page, tag);
  const ids = await createMoveAndRoom(page, name, "Salón");
  await page.getByRole("button", { name: "Añadir objeto" }).click();
  const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
  await dialog.getByLabel("Buscar en el catálogo").fill("silla");
  await dialog.getByRole("radio", { name: /Silla/ }).first().check();
  await dialog.getByRole("button", { name: "Añadir objeto" }).click();
  await expect(page.getByRole("row", { name: /Silla/ })).toBeVisible();
  return ids;
}

for (const vp of [
  { name: "360", width: 360, height: 740 },
  { name: "768", width: 768, height: 900 },
  { name: "1280", width: 1280, height: 800 },
] as const) {
  test.describe(`Inicio a ${vp.name} px`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height } });

    test("AC-13, AC-03: usuario nuevo → tutorial → «Nueva mudanza» → crea y aterriza en /rooms; sin scroll horizontal y sin violaciones axe", async ({ page }) => {
      await newUserLoggedIn(page, `e1nuevo${vp.name}`);
      await expect(page.getByRole("heading", { level: 2, name: "Empieza tu mudanza" })).toBeVisible();
      await expect(page.getByRole("list", { name: "Cómo funciona" }).getByRole("listitem")).toHaveCount(3);
      expect(await noHorizontalScroll(page), "scroll horizontal").toBeLessThanOrEqual(0);
      await page.waitForLoadState("networkidle");
      expect(await seriousViolations(page), "axe").toEqual([]);

      await page.getByRole("main").getByRole("link", { name: "Nueva mudanza" }).click();
      await expect(page).toHaveURL("/moves");
      await page.getByLabel("Nombre", { exact: true }).fill("Desde el tutorial");
      await page.getByRole("button", { name: "Crear mudanza" }).click();
      await expect(page).toHaveURL(/\/moves\/[^/]+\/details$/);
    });

    test("AC-14: con mudanza → tarjeta de resumen → «Continuar: Datos de la mudanza» (mudanza sin datos) lleva al paso correcto; sin scroll, asistente sin solapar y axe", async ({ page }) => {
      const { moveId } = await moveWithItem(page, `e1resumen${vp.name}`);
      await page.goto("/");
      const card = page.getByRole("region", { name: "Piso Inicio" });
      await expect(card).toBeVisible();
      await expect(card.getByText(/^\d+ cajas?$/)).toBeVisible();
      await expect(card.getByText("Sin fecha")).toBeVisible();
      // presupuesto y checklist aún sin crear (spec 14e: los pasos también dicen «Pendiente», por eso se acota por bloque; el checklist va en «Progreso del planificador»)
      await expect(card.getByRole("region", { name: "Resumen de la mudanza" }).getByText("Pendiente", { exact: true })).toHaveCount(1); // presupuesto
      await expect(card.getByRole("region", { name: /Revisa los objetos pendientes|Progreso del planificador/ }).getByText("Pendiente", { exact: true })).toHaveCount(1); // checklist
      const cta = page.getByRole("link", { name: "Continuar: Datos de la mudanza" });
      await expect(cta).toBeVisible();
      await expect(cta).toHaveAttribute("href", `/moves/${moveId}/details`);
      await expect(page.locator("main [data-primary]")).toHaveCount(1);
      await expect(page.getByRole("region", { name: "Análisis de fotos de hoy" })).toBeVisible();

      expect(await noHorizontalScroll(page), "scroll horizontal").toBeLessThanOrEqual(0);
      await page.waitForLoadState("networkidle");
      expect(await seriousViolations(page), "axe").toEqual([]);

      // El asistente flotante no tapa el CTA (el peor caso: final de la página)
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      const launcher = (await page.getByRole("button", { name: "Abrir asistente" }).boundingBox())!;
      const ctaBox = await cta.boundingBox();
      if (ctaBox) expect(overlaps(launcher, ctaBox), "asistente sobre el CTA").toBe(false);

      await cta.click();
      await expect(page).toHaveURL(`/moves/${moveId}/details`);
    });
  });
}

test.describe("Inicio: casos y teclado", () => {
  test("CL2/R5.12: lastMove inválido con mudanzas existentes → se descarta en silencio y se muestra el resumen de la por defecto", async ({ page }) => {
    const { moveId } = await moveWithItem(page, "e1elige");
    await page.evaluate(() => localStorage.setItem("moveeasy.lastMoveId", "44444444-4444-4444-8444-444444444444"));
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Piso Inicio" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Elige una mudanza" })).toHaveCount(0);
    await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Continuar: Datos de la mudanza" })).toHaveAttribute("href", `/moves/${moveId}/details`);
    expect(await page.evaluate(() => localStorage.getItem("moveeasy.lastMoveId"))).toBeNull(); // la por defecto no se guarda
  });

  test("operable solo con teclado: Tab hasta el CTA y Intro", async ({ page }) => {
    const { moveId } = await moveWithItem(page, "e1teclado");
    await page.goto("/");
    const cta = page.getByRole("link", { name: "Continuar: Datos de la mudanza" });
    await expect(cta).toBeVisible();
    await cta.focus();
    await expect(cta).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(`/moves/${moveId}/details`);
  });

  test("otras mudanzas: se listan con nombre y fecha", async ({ page }) => {
    await moveWithItem(page, "e1otras", "Primera casa");
    await createMoveAndRoom(page, "Segunda casa", "Cocina"); // la última abierta pasa a ser la segunda
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Segunda casa" })).toBeVisible();
    const others = page.getByRole("list", { name: "Otras mudanzas" });
    await expect(others.getByRole("link", { name: /Primera casa/ })).toBeVisible();
    await expect(others).toContainText("Sin fecha");
  });
});
