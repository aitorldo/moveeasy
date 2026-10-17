import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 14d: barra lateral (escritorio), cabecera y navegación inferior (móvil), estados de pasos y peticiones.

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

for (const width of [360, 768, 1280]) {
  test.describe(`shell a ${width} px: axe, un solo nav expuesto y sin scroll horizontal`, () => {
    test.use({ viewport: { width, height: 800 } });

    test("Inicio, Mis mudanzas y un paso", async ({ page }) => {
      await newUserLoggedIn(page, `shell${width}`);
      const { moveId } = await createMoveAndRoom(page, "Mudanza shell", "Salón");
      for (const path of ["/", "/moves", `/moves/${moveId}/rooms`]) {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        await page.waitForLoadState("networkidle");
        await noHorizontalScroll(page, path);
        expect(await seriousViolations(page), path).toEqual([]);
        // Solo uno de los dos navs está expuesto a este ancho (display:none quita el otro del árbol de accesibilidad)
        const side = page.getByRole("navigation", { name: "Pasos en la barra lateral" });
        const bottom = page.getByRole("navigation", { name: "Secciones" });
        if (width >= 1024) {
          await expect(side).toBeVisible();
          await expect(bottom).toHaveCount(0);
        } else {
          await expect(bottom).toBeVisible();
          await expect(side).toHaveCount(0);
        }
        await expect(page.getByRole("main")).toHaveCount(1);
        await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
      }
    });
  });
}

test.describe("escritorio 1280: barra lateral", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("recorre los 5 pasos, cambia de mudanza y cierra sesión", async ({ page }) => {
    await newUserLoggedIn(page, "lateral");
    const first = await createMoveAndRoom(page, "Piso uno", "Salón");
    const second = await createMoveAndRoom(page, "Piso dos", "Cocina");
    await page.goto(`/moves/${first.moveId}/rooms`);
    const steps = page.getByRole("navigation", { name: "Pasos en la barra lateral" });
    for (const [label, route] of [
      ["Datos de la mudanza", "details"],
      ["Habitaciones", "rooms"],
      ["Cajas y materiales", "packing"],
      ["Presupuesto", "budget"],
      ["Planificador", "planner"],
    ] as const) {
      await steps.getByRole("link", { name: new RegExp(label) }).click();
      await expect(page).toHaveURL(new RegExp(`/moves/${first.moveId}/${route}`));
      await expect(steps.getByRole("link", { name: new RegExp(label) })).toHaveAttribute("aria-current", "page");
    }
    // el estado va como texto (no solo con color)
    await expect(steps.getByRole("link", { name: /Habitaciones/ })).toContainText(/Completado|En curso|Pendiente|Falta/);

    // cambiar de mudanza desde el selector (R10.5: tras cambiar de paso el foco pasa al h1; esperarlo evita que
    // llegue tarde y cierre el desplegable recién abierto)
    await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
    await page.getByRole("button", { name: /^Mudanza activa:/ }).click();
    await page.getByRole("link", { name: /Piso dos/ }).click();
    // /moves/{id} redirige al paso recomendado: se espera a él para que el redirect no pise la navegación siguiente
    await expect(page).toHaveURL(new RegExp(`/moves/${second.moveId}/(details|rooms|packing|budget|planner)`));

    // Cuenta y Cerrar sesión
    await page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: "Cuenta" }).click();
    await expect(page).toHaveURL(/\/account$/, { timeout: 30_000 }); // en dev la primera visita compila la ruta
    await page.getByRole("navigation", { name: "Principal" }).getByRole("button", { name: "Cerrar sesión" }).click();
    await expect(page).toHaveURL(/\/login/);
  });
});

test.describe("móvil 360: cabecera y navegación inferior", () => {
  test.use({ viewport: { width: 360, height: 740 } });

  test("recorre los pasos desde la navegación inferior, llega al paso 1 y a Cuenta y cierra sesión", async ({ page }) => {
    await newUserLoggedIn(page, "inferior");
    const { moveId } = await createMoveAndRoom(page, "Piso móvil", "Salón");
    await page.goto("/");
    const bottom = page.getByRole("navigation", { name: "Secciones" });
    await expect(bottom.getByRole("link", { name: "Inicio" })).toHaveAttribute("aria-current", "page");
    for (const [label, route] of [
      ["Habitaciones", "rooms"],
      ["Cajas y materiales", "packing"],
      ["Presupuesto", "budget"],
      ["Planificador", "planner"],
    ] as const) {
      await bottom.getByRole("link", { name: label }).click();
      await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/${route}`));
      await expect(bottom.getByRole("link", { name: label })).toHaveAttribute("aria-current", "page");
      await noHorizontalScroll(page, route);
    }
    // la navegación inferior no tapa el contenido: las acciones del paso y el lanzador quedan sobre ella
    const navBox = await bottom.boundingBox();
    const launcher = await page.getByRole("button", { name: "Abrir asistente" }).boundingBox();
    expect(launcher!.y + launcher!.height).toBeLessThanOrEqual(navBox!.y);
    // paso 1 desde el selector (5 pestañas, no 6); se espera al foco en el h1 (R10.5) para que no cierre el desplegable
    await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
    await page.getByRole("button", { name: /^Mudanza activa:/ }).click();
    await page.getByRole("list", { name: "Pasos de la mudanza activa" }).getByRole("link", { name: /Datos de la mudanza/ }).click();
    await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/details`));
    // Cuenta y Cerrar sesión desde el botón «Menú»
    await page.getByRole("button", { name: "Menú" }).click();
    await page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: "Cuenta" }).click();
    await expect(page).toHaveURL(/\/account$/, { timeout: 30_000 }); // en dev la primera visita compila la ruta
    await page.getByRole("button", { name: "Menú" }).click();
    await page.getByRole("button", { name: "Cerrar sesión" }).click();
    await expect(page).toHaveURL(/\/login/);
  });
});

test.describe("peticiones y degradación (spec 14d §2.3)", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  /** Peticiones de datos TERMINADAS (las abortadas por StrictMode en dev no cuentan): GET a la API, método y ruta sin ids. */
  function trackApi(page: Page) {
    const done: string[] = [];
    page.on("requestfinished", (r) => {
      const url = new URL(r.url());
      if (url.pathname.startsWith("/api/v1/") && r.method() === "GET") done.push(url.pathname.replace(/[0-9a-f-]{36}/g, ":id"));
    });
    return { done, reset: () => done.splice(0) };
  }

  test("cargar Inicio hace ≤ 10 peticiones y volver a él con la caché no repite las de estado", async ({ page }) => {
    await newUserLoggedIn(page, "conteo");
    await createMoveAndRoom(page, "Piso conteo", "Salón");
    const api = trackApi(page);
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Piso conteo" })).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(api.done.length, api.done.join("\n")).toBeLessThanOrEqual(10);
    expect(new Set(api.done).size).toBeLessThanOrEqual(10);

    // Inicio → paso → Inicio (navegación de cliente): al volver, ninguna petición de estado de pasos
    await page.getByRole("link", { name: /Continuar:/ }).click();
    await expect(page).toHaveURL(/\/moves\/[^/]+\/(details|rooms|packing|budget|planner)/);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForTimeout(1500); // que terminen las cargas del paso antes de medir la vuelta
    api.reset();
    await page.getByRole("link", { name: "MoveEasy", exact: true }).click();
    await expect(page.getByRole("region", { name: "Piso conteo" })).toBeVisible();
    await page.waitForTimeout(1500);
    const state = api.done.filter((p) => /^\/api\/v1\/moves\/:id(\/profile|\/budget\/inputs|\/planner)?$/.test(p));
    expect(state, `peticiones de estado al volver a Inicio:\n${api.done.join("\n")}`).toEqual([]);
  });

  test("429 en el estado de los pasos: Inicio y la navegación siguen usables, sin insignias y con aviso discreto", async ({ page }) => {
    await newUserLoggedIn(page, "limite");
    const { moveId } = await createMoveAndRoom(page, "Piso límite", "Salón");
    await page.route(new RegExp(`/api/v1/moves/${moveId}/(budget/inputs|planner)$`), (route) =>
      route.fulfill({ status: 429, headers: { "retry-after": "30", "content-type": "application/json" }, body: JSON.stringify({ error: { code: "RATE_LIMITED", message: "x" } }) }),
    );
    await page.goto("/");
    const steps = page.getByRole("navigation", { name: "Pasos en la barra lateral" });
    await expect(steps.getByRole("status")).toContainText("No se ha podido cargar el estado de los pasos");
    await expect(steps.getByRole("link")).toHaveCount(5);
    await steps.getByRole("link", { name: /Habitaciones/ }).click();
    await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/rooms`));
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });
});
