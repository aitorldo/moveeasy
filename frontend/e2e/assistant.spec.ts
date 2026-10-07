import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { newUserLoggedIn } from "./helpers";

// En dev el modelo es el LLM falso (sin red ni clave) y los embeddings son hashing, no semánticos:
// una pregunta suelta puede quedar sin cobertura y recibir la respuesta fija de RN-05. Con un campo
// enfocado (ayuda del catálogo) el agente SIEMPRE llama al modelo, así que responde la frase simulada.
const SIMULATED = /Respuesta simulada del entorno de desarrollo/;
const ANY_ANSWER = /Respuesta simulada del entorno de desarrollo|No tengo información fiable/;

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

test.describe("asistente de chat (AC-14, AC-22)", () => {
  test("solo con teclado: abrir, preguntar con Enter, Esc y foco de vuelta", async ({ page }) => {
    await newUserLoggedIn(page, "chat");
    const launcher = page.getByRole("button", { name: "Abrir asistente" });
    await launcher.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Asistente de MoveEasy" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText("No incluyas datos personales")).toBeVisible();
    await expect(page.getByLabel("Tu mensaje")).toBeFocused();

    await page.keyboard.type("¿Cómo empaqueto la vajilla?");
    await page.keyboard.press("Enter");
    await expect(dialog.getByRole("list", { name: "Conversación" }).getByText(ANY_ANSWER)).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Respuesta útil" })).toBeVisible();

    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(page.getByRole("button", { name: "Abrir asistente" })).toBeFocused();
  });

  test("panel abierto con una conversación: cero violaciones serious/critical (incluido el contraste)", async ({ page }) => {
    await newUserLoggedIn(page, "chataxe");
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    expect(await seriousViolations(page), "panel vacío").toEqual([]);
    await page.getByLabel("Tu mensaje").fill("Hola");
    await page.getByRole("button", { name: "Enviar" }).click();
    await expect(page.getByRole("list", { name: "Conversación" }).getByText(ANY_ANSWER)).toBeVisible();
    expect(await seriousViolations(page), "panel con respuesta").toEqual([]);
  });

  test("recoge el campo enfocado y el historial se pierde al recargar", async ({ page }) => {
    await newUserLoggedIn(page, "chatfield");
    await page.goto("/moves");
    await page.getByLabel("Fecha (opcional)").focus();
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    await expect(page.getByText(/Pregunta sobre el campo/)).toContainText("Fecha (opcional)");
    await page.getByLabel("Tu mensaje").fill("¿Qué pongo aquí?");
    await page.getByRole("button", { name: "Enviar" }).click();
    await expect(page.getByRole("list", { name: "Conversación" }).getByText(SIMULATED)).toBeVisible();

    await page.reload();
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    await expect(page.getByText("Pregúntame sobre tu mudanza")).toBeVisible();
    await expect(page.getByText(SIMULATED)).toHaveCount(0);
  });

  test("no hay asistente sin sesión", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("button", { name: "Abrir asistente" })).toHaveCount(0);
  });

  test("preguntas sugeridas: accesibles con contraste real y usables con teclado (spec 07b)", async ({
    page,
  }) => {
    await newUserLoggedIn(page, "chatchips");
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    const chips = page.getByRole("list", { name: "Preguntas sugeridas" }).getByRole("button");
    await expect(chips).toHaveCount(4);
    expect(await seriousViolations(page), "panel con sugerencias").toEqual([]);

    await chips.nth(1).focus();
    await expect(chips.nth(1)).toBeFocused();
    await page.keyboard.press("Enter");
    const conversation = page.getByRole("list", { name: "Conversación" });
    await expect(conversation.getByText("¿Por qué salen tantas cajas?")).toBeVisible();
    // con herramientas registradas no hay respuesta fija: siempre contesta el modelo (aquí, el falso)
    await expect(conversation.getByText(SIMULATED)).toBeVisible();
    await expect(page.getByRole("list", { name: "Preguntas sugeridas" })).toHaveCount(0);
    expect(await seriousViolations(page), "panel tras una sugerencia").toEqual([]);
  });
});
