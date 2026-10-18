import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 14k: Planificador (/moves/[id]/planner), presentación. La lógica es la de la spec 09 y 13 (profile.spec.ts).
// Con SHOTS_DIR=<ruta> guarda capturas de cada vista.

// Peticiones al entrar medidas en main antes del rediseño (GET planner se repite: duplicación conocida)
const PLANNER_GETS_BASELINE = 3;

const iso = (days: number) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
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
  // El checklist tiene ~40 tareas: la captura recorta a los primeros 2600 px para poder revisarla
  const width = page.viewportSize()?.width ?? 1280;
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, fullPage: true, clip: { x: 0, y: 0, width, height: 2600 } });
}
async function pickMunicipality(page: Page, label: RegExp, typed: string, option: RegExp) {
  await page.getByRole("combobox", { name: label }).fill(typed);
  await page.getByRole("option", { name: option }).click();
}

/** Mudanza con fecha (en `days` días), origen y destino; termina en /planner SIN planificador (primera vez). */
async function firstTime(page: Page, tag: string, days = 10) {
  await newUserLoggedIn(page, tag);
  const { moveId } = await createMoveAndRoom(page, "Piso planificador", "Salón");
  await page.goto(`/moves/${moveId}/details`);
  await page.getByLabel("Fecha de la mudanza").fill(iso(days));
  await pickMunicipality(page, /Municipio de origen/, "madrid", /Madrid/);
  await pickMunicipality(page, /Municipio de destino/, "barcelona", /Barcelona/);
  await page.getByRole("button", { name: "Guardar" }).click();
  await expect(page.getByText("Datos de la mudanza guardados.")).toBeVisible();
  await page.goto(`/moves/${moveId}/planner`);
  await expect(page.getByRole("button", { name: "Crear mi planificador" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  return { moveId };
}
/** Igual, pero con el planificador creado (checklist). Con fecha cercana salen tareas vencidas. */
async function checklist(page: Page, tag: string, days = 1) {
  const { moveId } = await firstTime(page, tag, days);
  await page.getByRole("button", { name: "Crear mi planificador" }).click();
  await expect(page.getByText(/Planificador creado con \d+ tareas/)).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "Progreso del planificador" })).toBeVisible();
  await expect(page.getByRole("checkbox").first()).toBeVisible(); // las tareas llegan después del planificador
  await page.waitForLoadState("networkidle");
  return { moveId };
}

for (const width of [360, 768, 1280]) {
  test.describe(`Planificador a ${width} px (spec 14k)`, () => {
    test.use({ viewport: { width, height: 900 } });

    test("primera vez y falta de fecha: axe y sin scroll horizontal", async ({ page }) => {
      await firstTime(page, `h14kprim${width}`);
      expect(await overflow(page), "primera vez").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "primera vez").toEqual([]);
      await shot(page, `planner-first-${width}`);

    });

    test("falta la fecha: axe y sin scroll horizontal", async ({ page }) => {
      await newUserLoggedIn(page, `h14ksinfecha${width}`);
      const { moveId } = await createMoveAndRoom(page, "Sin fecha", "Salón");
      await page.goto(`/moves/${moveId}/planner`);
      await expect(page.getByRole("heading", { name: "Falta la fecha de la mudanza" })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await overflow(page), "sin fecha").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "sin fecha").toEqual([]);
    });

    test("checklist con vencidas y con datos cambiados: axe y sin scroll horizontal", async ({ page }) => {
      const { moveId } = await checklist(page, `h14kcheck${width}`);
      // El motor comprime las fechas dentro de [hoy, fecha de la mudanza]: nada nace vencido. Se simula una tarea vencida en la respuesta.
      await page.route("**/planner/items*", async (route) => {
        const response = await route.fetch();
        const json = await response.json();
        if (Array.isArray(json) && json.length > 0) json[0] = { ...json[0], status: "pending", urgency: "overdue", due_date: iso(-3) };
        await route.fulfill({ response, json });
      });
      await page.reload();
      await expect(page.getByRole("region", { name: /^Vencidas/ })).toBeVisible();
      expect(await overflow(page), "checklist").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "checklist").toEqual([]);
      await shot(page, `planner-${width}`);

      await page.goto(`/moves/${moveId}/details`);
      await page.getByLabel("Fecha de la mudanza").fill(iso(40));
      await page.getByRole("button", { name: "Guardar" }).click();
      await expect(page.getByText("Datos de la mudanza guardados.")).toBeVisible();
      await page.goto(`/moves/${moveId}/planner`);
      const notice = page.getByRole("status", { name: "Aviso de datos cambiados" });
      await expect(notice).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await overflow(page), "datos cambiados").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "datos cambiados").toEqual([]);
      await shot(page, `planner-changed-${width}`);
    });
  });
}

test.describe("Planificador: composición y comportamiento a 1920 px (spec 14k)", () => {
  test.use({ viewport: { width: 1920, height: 1000 } });

  test("ancho fluido, columna lateral de 320 px, tarjetas de fase y filas con control, fecha y píldora", async ({ page }) => {
    await checklist(page, "h14kcompo");
    const main = await page.locator("main").boundingBox();
    expect(main!.width).toBeGreaterThanOrEqual(1920 - 248 - 2); // sin max-width de 896 px
    const aside = await page.locator("aside").first().boundingBox();
    expect(Math.round(aside!.width)).toBe(320);
    const progress = await page.getByRole("region", { name: "Progreso" }).boundingBox();
    expect(aside!.x).toBeGreaterThan(progress!.x + progress!.width);
    const phases = page.getByRole("heading", { level: 2 }).filter({ hasText: /antes|Día de la mudanza|Después/ });
    expect(await phases.count()).toBeGreaterThan(0);
    const box = await page.getByRole("checkbox").first().locator("xpath=..").boundingBox();
    expect(box!.width).toBeGreaterThanOrEqual(44);
    // «Añadir una tarea propia» va en la columna lateral, bajo «Datos de la mudanza»
    const own = await page.getByRole("region", { name: "Añadir una tarea propia" }).boundingBox();
    const data = await page.getByRole("region", { name: "Datos de la mudanza" }).boundingBox();
    expect(own!.x).toBe(data!.x);
    expect(own!.y).toBeGreaterThan(data!.y + data!.height - 1);
    // cada fase se pliega: sus tareas dejan de verse y se recuperan
    const listId = await page.getByRole("button", { expanded: true }).filter({ hasText: /antes|Día de la mudanza|Después/ }).first().getAttribute("aria-controls");
    expect(listId).toBeTruthy();
    const first = page.locator(`button[aria-controls="${listId}"]`); // fijo: el localizador por «expanded» cambiaría al pulsar
    await first.click();
    await expect(first).toHaveAttribute("aria-expanded", "false");
    await expect(page.locator(`[id="${listId}"]`)).toBeHidden();
    await first.click();
    await expect(page.locator(`[id="${listId}"]`)).toBeVisible();
    await shot(page, "planner-1920");
  });

  test("marcar y desmarcar actualiza el progreso; filtrar; omitir y recuperar; añadir y borrar una tarea propia", async ({ page }) => {
    await checklist(page, "h14kacciones");
    const bar = page.getByRole("progressbar", { name: "Progreso del planificador" });
    const before = await bar.getAttribute("aria-valuetext");
    const first = page.getByRole("checkbox").first();
    const name = (await page.locator(`label[for="${await first.getAttribute("id")}"]`).innerText()).trim();
    // el checkbox es controlado: el estado cambia al volver el PATCH, así que se hace clic y se espera el resultado
    await first.click();
    await expect(first).toBeChecked();
    await expect(bar).not.toHaveAttribute("aria-valuetext", before ?? "");
    await first.click();
    await expect(first).not.toBeChecked();
    await expect(bar).toHaveAttribute("aria-valuetext", before ?? "");
    expect(name.length).toBeGreaterThan(0);

    const filters = page.getByRole("search", { name: "Filtrar tareas" });
    await filters.getByLabel("Estado").selectOption("done");
    await expect(page.getByText("Ninguna tarea coincide con el filtro.")).toBeVisible();
    await filters.getByLabel("Estado").selectOption("all");

    await page.getByRole("button", { name: /^Omitir:/ }).first().click();
    await expect(page.getByRole("button", { name: "Recuperar tarea" }).first()).toBeVisible();
    await page.getByRole("button", { name: "Recuperar tarea" }).first().click();
    await expect(page.getByRole("button", { name: "Recuperar tarea" })).toHaveCount(0);

    const custom = page.getByRole("form", { name: "Añadir tarea propia" });
    await custom.getByLabel("Título de la tarea").fill("Llamar al casero");
    await custom.getByRole("button", { name: "Añadir tarea" }).click();
    await expect(page.getByText("Tarea añadida.")).toBeVisible();
    await expect(page.getByRole("checkbox", { name: "Llamar al casero" })).toBeVisible();
    await page.getByRole("button", { name: "Borrar tarea propia: Llamar al casero" }).click();
    await expect(page.getByRole("checkbox", { name: "Llamar al casero" })).toHaveCount(0);
  });

  test("ir a Cajas desde una tarea y cambiar datos → aviso → «Revisar y regenerar»", async ({ page }) => {
    const { moveId } = await checklist(page, "h14kenlaces");
    const link = page.getByRole("link", { name: /Estimar cajas|Abrir etiquetas de cajas|Ver presupuesto/ }).first();
    if (await link.count()) {
      await link.click();
      await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/(packing|budget)`));
      await page.goto(`/moves/${moveId}/planner`);
    }
    await page.getByRole("link", { name: "Editar datos" }).click();
    await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/details\\?next=`));
    await page.getByLabel("Fecha de la mudanza").fill(iso(50));
    await page.getByRole("button", { name: "Guardar" }).click();
    await expect(page).toHaveURL(`/moves/${moveId}/planner`);
    const notice = page.getByRole("status", { name: "Aviso de datos cambiados" });
    await expect(notice).toBeVisible();
    await notice.getByRole("button", { name: "Revisar y regenerar" }).click();
    await page.getByRole("dialog", { name: "Confirmar los cambios" }).getByRole("button", { name: "Aplicar cambios" }).click();
    await expect(notice).toHaveCount(0);
  });

  test("peticiones al entrar y eliminar el planificador sigue alcanzable", async ({ page }) => {
    const { moveId } = await checklist(page, "h14kreq");
    const seen: string[] = [];
    page.on("request", (r) => {
      const u = new URL(r.url());
      if (u.pathname.startsWith("/api/v1/")) seen.push(`${r.method()} ${u.pathname.replace(moveId, "{id}")}`);
    });
    await page.goto(`/moves/${moveId}/planner`);
    await expect(page.getByRole("progressbar", { name: "Progreso del planificador" })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const tally: Record<string, number> = {};
    for (const s of seen) tally[s] = (tally[s] ?? 0) + 1;
    console.log("REQTALLY " + JSON.stringify(tally));
    expect(tally["GET /api/v1/moves/{id}/planner"] ?? 0).toBeLessThanOrEqual(PLANNER_GETS_BASELINE);

    await page.getByRole("button", { name: "Eliminar planificador" }).click();
    await page.getByRole("dialog", { name: "Eliminar el planificador" }).getByRole("button", { name: "Eliminar", exact: true }).click();
    await expect(page.getByRole("button", { name: "Crear mi planificador" })).toBeVisible();
  });
});
