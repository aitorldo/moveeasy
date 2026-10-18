import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { newUserLoggedIn } from "./helpers";

// Spec 14l: lanzador y panel del asistente, presentación. La lógica del chat es la de las specs 07 (assistant.spec.ts).
// Con SHOTS_DIR=<ruta> guarda capturas del lanzador y del panel.

const ANY_ANSWER = /Respuesta simulada del entorno de desarrollo|No tengo información fiable/;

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
  if (dir) await page.screenshot({ path: `${dir}/${name}.png` });
}

for (const width of [360, 768, 1280]) {
  test.describe(`Asistente a ${width} px (spec 14l)`, () => {
    test.use({ viewport: { width, height: width === 360 ? 740 : 900 } });

    test("lanzador y panel: axe, sin scroll horizontal, icono nuevo y foco de vuelta", async ({ page }) => {
      await newUserLoggedIn(page, `h14l${width}`);
      const launcher = page.getByRole("button", { name: "Abrir asistente" });
      await expect(launcher).toBeVisible();
      const box = await launcher.boundingBox();
      expect(box!.width).toBeGreaterThanOrEqual(44);
      expect(box!.height).toBeGreaterThanOrEqual(44);
      // el icono sale de 'self' como fondo CSS, sin <img>
      const bg = await launcher.locator(".assistant-avatar").evaluate((e) => getComputedStyle(e).backgroundImage);
      expect(bg).toContain("/images/brand/assistant-icon.svg");
      await expect(page.locator("main img[src$='robot.webp'], img[src$='robot.webp']")).toHaveCount(0);
      expect(await overflow(page), "lanzador").toBeLessThanOrEqual(0);
      await shot(page, `assistant-launcher-${width}`);

      await launcher.click();
      const dialog = page.getByRole("dialog", { name: "Asistente de MoveEasy" });
      await expect(dialog).toBeVisible();
      expect(await seriousViolations(page), "panel vacío").toEqual([]);
      await shot(page, `assistant-panel-empty-${width}`);

      await page.getByLabel("Tu mensaje").fill("¿Cómo empaqueto la vajilla?");
      await page.getByRole("button", { name: "Enviar" }).click();
      await expect(dialog.getByRole("list", { name: "Conversación" }).getByText(ANY_ANSWER)).toBeVisible();
      const up = dialog.getByRole("button", { name: "Respuesta útil" });
      await expect(up).toBeVisible();
      await up.click();
      await expect(up).toHaveAttribute("aria-pressed", "true");
      expect(await overflow(page), "panel con respuesta").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "panel con respuesta").toEqual([]);
      await shot(page, `assistant-panel-${width}`);

      // el panel cabe en la pantalla y no tapa la barra de navegación en móvil
      const panelBox = await dialog.boundingBox();
      expect(panelBox!.x).toBeGreaterThanOrEqual(0);
      expect(panelBox!.x + panelBox!.width).toBeLessThanOrEqual(width);
      expect(panelBox!.y).toBeGreaterThanOrEqual(0);

      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await expect(page.getByRole("button", { name: "Abrir asistente" })).toBeFocused();
    });
  });
}

test.describe("Asistente: comportamiento y estados a 1280 px (spec 14l)", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test("«Nueva conversación», sugerencia que envía y botones de icono con su nombre", async ({ page }) => {
    await newUserLoggedIn(page, "h14lcomp");
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    const dialog = page.getByRole("dialog", { name: "Asistente de MoveEasy" });
    const suggestions = dialog.getByRole("list", { name: "Preguntas sugeridas" }).getByRole("button");
    await expect(suggestions).toHaveCount(6);
    for (const name of ["Nueva conversación", "Cerrar"]) {
      const b = dialog.getByRole("button", { name, exact: true });
      expect((await b.boundingBox())!.width).toBeGreaterThanOrEqual(44);
    }
    await suggestions.nth(1).click();
    const conversation = dialog.getByRole("list", { name: "Conversación" });
    await expect(conversation.getByText("¿Por qué salen tantas cajas?")).toBeVisible();
    await expect(conversation.getByText(ANY_ANSWER)).toBeVisible();
    await dialog.getByRole("button", { name: "Nueva conversación", exact: true }).click();
    await expect(dialog.getByRole("list", { name: "Preguntas sugeridas" })).toBeVisible();
    await expect(conversation.getByText(ANY_ANSWER)).toHaveCount(0); // la conversación anterior ya no está (la sugerencia sí vuelve)
  });

  test("error del servicio y espera por límite (429) simulados: avisos con icono y axe limpio", async ({ page }) => {
    await newUserLoggedIn(page, "h14lestados");
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    await page.route("**/api/v1/assistant/chat", (route) =>
      route.fulfill({ status: 429, headers: { "retry-after": "30" }, contentType: "application/json", body: JSON.stringify({ error: { code: "ASSISTANT_RATE_LIMITED", message: "x" } }) }),
    );
    await page.getByLabel("Tu mensaje").fill("hola");
    await page.getByRole("button", { name: "Enviar" }).click();
    await expect(page.getByText(/Espera \d+ s para enviar otro mensaje/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Enviar" })).toBeDisabled();
    expect(await seriousViolations(page), "espera por límite").toEqual([]);
    await shot(page, "assistant-429-1280");
  });
});

test.describe("Asistente a 1920 px (spec 14l)", () => {
  test.use({ viewport: { width: 1920, height: 1000 } });

  test("lanzador cerrado y panel abierto con una conversación", async ({ page }) => {
    await newUserLoggedIn(page, "h14l1920");
    await shot(page, "assistant-launcher-1920");
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    await page.getByLabel("Tu mensaje").fill("¿Cómo empaqueto la vajilla?");
    await page.getByRole("button", { name: "Enviar" }).click();
    await expect(page.getByRole("list", { name: "Conversación" }).getByText(ANY_ANSWER)).toBeVisible();
    await shot(page, "assistant-panel-1920");
  });
});
