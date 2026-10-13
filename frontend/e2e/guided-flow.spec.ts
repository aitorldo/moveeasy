import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 12, fase D: flujo guiado. D1: ruta /rooms y redirección de /moves/[id].

test.describe("rutas del flujo (D1)", () => {
  test("AC-03 (spec 13): crear una mudanza aterriza en /moves/{id}/details (primer paso) y «Siguiente» lleva a Habitaciones con el estado vacío (CL3)", async ({ page }) => {
    await newUserLoggedIn(page, "d1crear");
    await page.goto("/moves");
    await page.getByLabel("Nombre", { exact: true }).fill("Nueva");
    await page.getByRole("button", { name: "Crear mudanza" }).click();
    await expect(page).toHaveURL(/\/moves\/[^/]+\/details$/);
    await expect(page.getByRole("heading", { level: 1, name: "Datos de la mudanza" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Pasos de la mudanza" }).getByRole("link", { name: /Datos de la mudanza/ })).toHaveAttribute("aria-current", "step");
    await page.getByRole("link", { name: /^Siguiente: Habitaciones/ }).click();
    await expect(page).toHaveURL(/\/moves\/[^/]+\/rooms$/);
    await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
    await expect(page.getByText(/aún no tiene habitaciones/i)).toBeVisible();
    await expect(page.getByRole("button", { name: "Añadir habitación" })).toBeVisible();
  });

  test("AC-04 (spec 13): /moves/{id} redirige al paso recomendado (Datos de la mudanza mientras falten fecha, origen o destino)", async ({ page }) => {
    await newUserLoggedIn(page, "d1redir");
    const { moveId } = await createMoveAndRoom(page, "Redirige", "Salón");
    await page.goto(`/moves/${moveId}`);
    await expect(page).toHaveURL(`/moves/${moveId}/details`);
    await expect(page.getByRole("heading", { level: 1, name: "Datos de la mudanza" })).toBeVisible();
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

  test("AC-10, AC-11, AC-25: Siguiente y Anterior recorren los 5 pasos, el foco va al h1 y el título refleja el paso", async ({ page }) => {
    const { moveId } = await moveWithItem(page, "d2flujo");
    await page.goto(`/moves/${moveId}`);
    await expect(page).toHaveURL(`/moves/${moveId}/details`); // AC-04: sin datos de la mudanza, el primero sin completar es el 1
    await page.goto(`/moves/${moveId}/details`);

    const steps = page.getByRole("navigation", { name: "Pasos de la mudanza" });
    await expect(steps.getByRole("listitem")).toHaveCount(5);
    await expect(steps.getByRole("link", { name: /Datos de la mudanza/ })).toHaveAttribute("aria-current", "step");
    await expect(page.getByRole("navigation", { name: "Acciones del paso" }).getByRole("link", { name: /Anterior/ })).toHaveCount(0);

    for (const [next, title] of [
      ["Habitaciones", /Habitaciones/],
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
    await expect(steps.getByRole("listitem").nth(1)).toContainText("Completado"); // Habitaciones (Datos de la mudanza es el primero y aquí está pendiente)
  });

  test("AC-24, AC-26: operable solo con teclado y sin violaciones axe en cada paso", async ({ page }) => {
    const { moveId } = await moveWithItem(page, "d2teclado");
    for (const step of ["details", "rooms", "packing", "budget", "planner"]) {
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

// --- D3: móvil, tablet y escritorio -----------------------------------------------------------

const VIEWPORTS = [
  { name: "360", width: 360, height: 740, mobile: true },
  { name: "768", width: 768, height: 900, mobile: false },
  { name: "1280", width: 1280, height: 800, mobile: false },
] as const;

const STEPS = ["details", "rooms", "packing", "budget", "planner"] as const;

for (const vp of VIEWPORTS) {
  test.describe(`flujo guiado a ${vp.name} px`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height } });

    test("AC-10, AC-18, AC-23, AC-26: recorre los 5 pasos con Siguiente/Anterior, sin scroll horizontal, con objetivos ≥ 44 px y sin violaciones axe", async ({ page }) => {
      const { moveId } = await moveWithItem(page, `d3f${vp.name}`);
      await page.goto(`/moves/${moveId}/details`);

      for (const [index, step] of STEPS.entries()) {
        const steps = page.getByRole("navigation", { name: "Pasos de la mudanza" });
        await expect(steps).toBeVisible();
        await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
        await page.waitForLoadState("networkidle");

        // AC-18: sin scroll horizontal de página
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect(overflow, `scroll horizontal en ${step} a ${vp.name}`).toBeLessThanOrEqual(0);

        // AC-23: Anterior/Siguiente y el control del stepper miden ≥ 44×44
        const bar = page.getByRole("navigation", { name: "Acciones del paso" });
        for (const link of await bar.getByRole("link").all()) {
          const box = await link.boundingBox();
          expect(box!.height, `${step} alto`).toBeGreaterThanOrEqual(44);
          expect(box!.width, `${step} ancho`).toBeGreaterThanOrEqual(44);
        }
        if (vp.mobile) {
          const toggle = steps.getByRole("button", { name: new RegExp(`^Paso ${index + 1} de 5`) }); // AC-19
          const box = await toggle.boundingBox();
          expect(box!.height).toBeGreaterThanOrEqual(44);
        }

        // AC-26: axe (incluido el contraste real, AC-27)
        expect(await seriousViolations(page), `${step} a ${vp.name}`).toEqual([]);

        if (index < STEPS.length - 1) {
          await page.getByRole("link", { name: /^Siguiente:/ }).click();
          await expect(page).toHaveURL(`/moves/${moveId}/${STEPS[index + 1]}`);
        }
      }

      // y de vuelta con Anterior
      await page.getByRole("link", { name: /^← Anterior/ }).click();
      await expect(page).toHaveURL(`/moves/${moveId}/budget`);
    });

    test("AC-22: el asistente flotante no solapa Anterior/Siguiente (cerrado en todos los tamaños; abierto en móvil)", async ({ page }) => {
      const { moveId } = await moveWithItem(page, `d3asist${vp.name}`);
      await page.goto(`/moves/${moveId}/budget`);
      const bar = page.getByRole("navigation", { name: "Acciones del paso" });
      const links = bar.getByRole("link");
      await expect(links).toHaveCount(2);
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight)); // el peor caso: final de la página
      const overlaps = (a: { x: number; y: number; width: number; height: number }, b: typeof a) =>
        !(a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y);

      const launcher = page.getByRole("button", { name: "Abrir asistente" });
      await expect(launcher).toBeVisible();
      const launcherBox = (await launcher.boundingBox())!;
      for (const link of await links.all()) expect(overlaps(launcherBox, (await link.boundingBox())!), `lanzador a ${vp.name}`).toBe(false);

      if (vp.mobile) {
        await launcher.click();
        const panel = page.getByRole("dialog", { name: "Asistente de MoveEasy" });
        await expect(panel).toBeVisible();
        const panelBox = (await panel.boundingBox())!;
        for (const link of await links.all()) expect(overlaps(panelBox, (await link.boundingBox())!), "panel abierto").toBe(false);
        await page.keyboard.press("Escape");
        await expect(panel).toHaveCount(0);
      }
    });

    if (vp.mobile) {
      test("AC-19: el stepper móvil muestra «Paso N de 5: {nombre}» y su desplegable permite cambiar de paso con Escape para cerrar", async ({ page }) => {
        const { moveId } = await moveWithItem(page, "d3toggle");
        await page.goto(`/moves/${moveId}/packing`);
        const steps = page.getByRole("navigation", { name: "Pasos de la mudanza" });
        const toggle = steps.getByRole("button", { name: /^Paso 3 de 5: Cajas y materiales/ });
        await expect(toggle).toBeVisible();
        await expect(steps.getByRole("link", { name: /Presupuesto/ })).toBeHidden(); // plegada
        await toggle.click();
        await expect(steps.getByRole("link", { name: /Presupuesto/ })).toBeVisible();
        await page.keyboard.press("Escape");
        await expect(steps.getByRole("link", { name: /Presupuesto/ })).toBeHidden();
        await expect(toggle).toBeFocused();
        await toggle.click();
        await steps.getByRole("link", { name: /Presupuesto/ }).click();
        await expect(page).toHaveURL(`/moves/${moveId}/budget`);
      });

    }
  });
}


// --- Fase B: rutas sueltas retiradas y alta manual absorbida en /rooms ---------------------------

test.describe("rutas sueltas retiradas (fase B)", () => {
  test("AC-01: /packing lleva a Cajas y materiales de la última mudanza abierta", async ({ page }) => {
    await newUserLoggedIn(page, "b1ultima");
    const { moveId } = await createMoveAndRoom(page, "Última", "Salón"); // abrirla la guarda como última
    await page.goto("/packing");
    await expect(page).toHaveURL(`/moves/${moveId}/packing`);
    await expect(page.getByRole("navigation", { name: "Pasos de la mudanza" })).toBeVisible();
  });

  test("CL1: /packing sin mudanzas lleva a /moves", async ({ page }) => {
    await newUserLoggedIn(page, "b1vacio");
    await page.goto("/packing");
    await expect(page).toHaveURL("/moves");
    await expect(page.getByRole("heading", { level: 1, name: "Mis mudanzas" })).toBeVisible();
  });

  test("CL2/AC-05: /packing con una última mudanza ajena o inexistente lleva a /moves y la descarta", async ({ page }) => {
    await newUserLoggedIn(page, "b1ajena");
    await createMoveAndRoom(page, "Mía", "Salón");
    await page.evaluate(() => localStorage.setItem("moveeasy.lastMoveId", "44444444-4444-4444-8444-444444444444"));
    await page.goto("/packing");
    await expect(page).toHaveURL("/moves");
    expect(await page.evaluate(() => localStorage.getItem("moveeasy.lastMoveId"))).toBeNull();
  });

  test("la cabecera y Inicio no enlazan a /analyze ni a /packing", async ({ page }) => {
    await newUserLoggedIn(page, "b1enlaces");
    for (const path of ["/", "/moves", "/account"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.locator('a[href="/analyze"], a[href="/packing"]'), path).toHaveCount(0);
    }
  });
});

for (const vp of [
  { name: "360", width: 360, height: 740 },
  { name: "1280", width: 1280, height: 800 },
] as const) {
  test.describe(`alta manual con objetos iniciales a ${vp.name} px`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height } });

    test("se añade con varios objetos, persiste, sin scroll horizontal y sin violaciones axe", async ({ page }) => {
      await newUserLoggedIn(page, `b2manual${vp.name}`);
      const { moveId } = await createMoveAndRoom(page, "Con manual", "Salón");
      await page.goto(`/moves/${moveId}/rooms`);
      await page.getByRole("button", { name: "Añadir habitación" }).click();
      const dialog = page.getByRole("dialog", { name: "Añadir habitación" });
      await dialog.getByLabel("Nombre de la habitación").fill("H".repeat(80)); // CL10
      await dialog.getByRole("button", { name: "Añadir objeto inicial" }).click();
      await dialog.getByLabel("Objeto 1", { exact: true }).selectOption("silla");
      await dialog.getByLabel("Cantidad del objeto 1").fill("4");
      await dialog.getByRole("button", { name: "Añadir objeto inicial" }).click();
      await dialog.getByLabel("Objeto 2", { exact: true }).selectOption("otro");
      await dialog.getByLabel(/Volumen estimado del objeto 2/).fill("0,40");

      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(overflow, "scroll horizontal con el diálogo").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "diálogo con filas").toEqual([]);

      await dialog.getByRole("button", { name: "Añadir", exact: true }).click();
      await expect(page.getByRole("dialog")).toHaveCount(0);
      await page.waitForLoadState("networkidle");
      await page.reload();
      const card = page.getByRole("link", { name: "H".repeat(80) });
      await expect(card).toBeVisible();
      await expect(card).toHaveAttribute("title", "H".repeat(80));
      await expect(page.getByText("2 objetos", { exact: true })).toBeVisible(); // 2 líneas: sillas ×4 y «otro» ×1
      const after = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(after, "scroll horizontal en /rooms").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "rooms con la nueva habitación").toEqual([]);
    });
  });
}
