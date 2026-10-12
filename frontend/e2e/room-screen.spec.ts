import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createMoveAndRoom, loginViaUi, newUserLoggedIn, PASSWORD, VALID_IMAGE } from "./helpers";

// Spec 12 fase F2: pantalla de habitación (R6.4, R8.1-R8.3; AC-07, AC-15 a AC-18, AC-20, AC-21, AC-24, AC-26, AC-27).

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}
const noHorizontalScroll = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

/** Mudanza con «Salón» (con un objeto) y «Cocina». Termina en la habitación «Salón». */
async function twoRooms(page: Page, tag: string, roomName = "Salón") {
  const email = await newUserLoggedIn(page, tag);
  const { moveId, roomId } = await createMoveAndRoom(page, "Piso", roomName);
  await page.getByRole("button", { name: "Añadir objeto" }).click();
  const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
  await dialog.getByLabel("Buscar en el catálogo").fill("silla");
  await dialog.getByRole("radio", { name: /Silla/ }).first().check();
  await dialog.getByRole("button", { name: "Añadir objeto" }).click();
  await expect(page.getByRole("row", { name: /Silla/ })).toBeVisible();
  await page.goto(`/moves/${moveId}/rooms`);
  await page.getByRole("button", { name: "Añadir habitación" }).click();
  const add = page.getByRole("dialog", { name: "Añadir habitación" });
  await add.getByLabel("Nombre de la habitación").fill("Cocina");
  await add.getByRole("button", { name: "Añadir", exact: true }).click();
  await expect(page.getByRole("link", { name: "Cocina", exact: true })).toBeVisible();
  await page.goto(`/moves/${moveId}/rooms/${roomId}`);
  await expect(page.getByRole("heading", { level: 1, name: roomName })).toBeVisible();
  await page.waitForLoadState("networkidle");
  return { email, moveId, roomId };
}

for (const vp of [
  { name: "360", width: 360, height: 740, mobile: true },
  { name: "768", width: 768, height: 900, mobile: false },
  { name: "1280", width: 1280, height: 800, mobile: false },
] as const) {
  test.describe(`habitación a ${vp.name} px`, () => {
    test.use({ viewport: { width: vp.width, height: vp.height } });

    test("AC-18, AC-20, AC-26: sin scroll horizontal, tabla/tarjetas con acciones ≥ 44 px y sin violaciones axe", async ({ page }) => {
      await twoRooms(page, `f2pantalla${vp.name}`, "H".repeat(80)); // CL10: nombre largo
      expect(await noHorizontalScroll(page), "scroll horizontal").toBeLessThanOrEqual(0);

      const row = page.getByRole("row", { name: /Silla/ });
      const display = await row.evaluate((el) => getComputedStyle(el).display);
      expect(display).toBe(vp.mobile ? "block" : "table-row"); // AC-20: tarjeta en móvil, tabla desde 768 px
      for (const name of [/^Editar Silla/, /^Borrar Silla/]) {
        const box = await row.getByRole("button", { name }).boundingBox();
        expect(box!.height).toBeGreaterThanOrEqual(vp.mobile ? 44 : 20);
        expect(box!.x + box!.width).toBeLessThanOrEqual(vp.width); // la acción cabe en pantalla
      }
      await page.waitForLoadState("networkidle");
      expect(await seriousViolations(page), "axe en Objetos").toEqual([]);

      await page.getByRole("tab", { name: /Analizar con IA/ }).click();
      expect(await noHorizontalScroll(page), "scroll horizontal en Analizar").toBeLessThanOrEqual(0);
      expect(await seriousViolations(page), "axe en Analizar").toEqual([]);
    });

    test("AC-15: cambiar de habitación conserva la pestaña activa y mueve el foco y el título", async ({ page }) => {
      const { moveId } = await twoRooms(page, `f2cambio${vp.name}`);
      await page.getByRole("tab", { name: /Analizar con IA/ }).click();
      await expect(page).toHaveURL(/\?tab=analyze$/);
      if (vp.mobile) {
        await page.locator("#room-switcher").selectOption({ label: "Cocina" });
      } else {
        await page.getByRole("navigation", { name: "Habitaciones de la mudanza" }).getByRole("link", { name: "Cocina" }).click();
      }
      await expect(page).toHaveURL(new RegExp(`/moves/${moveId}/rooms/[^/]+\\?tab=analyze$`));
      await expect(page.getByRole("heading", { level: 1, name: "Cocina" })).toBeFocused(); // R10.5
      await expect(page).toHaveTitle("Cocina · Analizar con IA");
      await expect(page.getByRole("tab", { name: /Analizar con IA/ })).toHaveAttribute("aria-selected", "true");
    });
  });
}

test.describe("habitación: teclado, borrador, sesión y casos límite (1280 px)", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("AC-24: pestañas con flechas y conmutador operables solo con teclado", async ({ page }) => {
    await twoRooms(page, "f2teclado");
    const objects = page.getByRole("tab", { name: "Objetos" });
    await objects.focus();
    await page.keyboard.press("ArrowRight");
    const analyze = page.getByRole("tab", { name: /Analizar con IA/ });
    await expect(analyze).toBeFocused();
    await expect(analyze).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("Home");
    await expect(objects).toBeFocused();
    const cocina = page.getByRole("navigation", { name: "Habitaciones de la mudanza" }).getByRole("link", { name: "Cocina" });
    await cocina.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { level: 1, name: "Cocina" })).toBeVisible();
  });

  test("R8.3: «Continuar en {habitación}» en /rooms lleva a la última abierta", async ({ page }) => {
    const { moveId, roomId } = await twoRooms(page, "f2ultima");
    await page.goto(`/moves/${moveId}/rooms`);
    const link = page.getByRole("link", { name: "Continuar en Salón" });
    await expect(link).toHaveAttribute("href", `/moves/${moveId}/rooms/${roomId}`);
    await link.click();
    await expect(page.getByRole("heading", { level: 1, name: "Salón" })).toBeVisible();
  });

  test("habitación borrada desde otra pestaña: aterriza en /rooms con un aviso y sin «Continuar en»", async ({ page, request }) => {
    const { moveId, roomId } = await twoRooms(page, "f2borrada");
    const token = await page.evaluate(async () => {
      const response = await fetch("/api/v1/auth/refresh", { method: "POST" });
      return response.ok ? ((await response.json()) as { access_token: string }).access_token : "";
    });
    void request;
    if (token) {
      const deleted = await page.request.delete(`/api/v1/rooms/${roomId}`, { headers: { authorization: `Bearer ${token}` } });
      expect([204, 404]).toContain(deleted.status());
    }
    await page.reload();
    await expect(page).toHaveURL(`/moves/${moveId}/rooms?aviso=habitacion-borrada`);
    await expect(page.getByText(/La habitación ya no existe/)).toBeVisible();
    await expect(page.getByRole("link", { name: "Continuar en Salón" })).toHaveCount(0);
  });

  test("AC-07, A07: al cerrar sesión no quedan lastMove, lastRoom ni borradores", async ({ page }) => {
    const { email } = await twoRooms(page, "f2sesion");
    await page.getByRole("tab", { name: /Analizar con IA/ }).click();
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await page.getByRole("button", { name: "Analizar foto", exact: true }).click();
    await expect(page.getByRole("region", { name: /Propuesta del análisis/ })).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => Object.keys(sessionStorage).length)).toBe(1);
    expect(await page.evaluate(() => Object.keys(localStorage).length)).toBe(2);
    page.on("dialog", (d) => void d.accept());
    await page.getByRole("button", { name: "Cerrar sesión" }).first().click();
    const confirm = page.getByRole("dialog", { name: "Tienes cambios sin guardar" });
    if (await confirm.isVisible().catch(() => false)) await confirm.getByRole("button", { name: "Salir sin guardar" }).click();
    await expect(page).toHaveURL(/\/login/);
    expect(await page.evaluate(() => ({ local: Object.keys(localStorage), session: Object.keys(sessionStorage) }))).toEqual({ local: [], session: [] });
    await loginViaUi(page, email, PASSWORD);
    await expect(page.getByRole("heading", { level: 1, name: "Inicio" })).toBeVisible();
  });

  test("un borrador de otra sesión/pestaña manipulado con una imagen se descarta sin error", async ({ page }) => {
    const { moveId, roomId } = await twoRooms(page, "f2manipulado");
    await page.evaluate(
      ([key]) =>
        sessionStorage.setItem(
          key as string,
          JSON.stringify({ v: 1, warnings: [], entries: [{ uid: "u", name: "x", photo: "data:image/png;base64,AAAA" }] }),
        ),
      [`moveeasy.proposal:${moveId}:${roomId}`],
    );
    await page.reload();
    await expect(page.getByRole("heading", { level: 1, name: "Salón" })).toBeVisible();
    await expect(page.getByRole("status", { name: "Propuesta sin guardar" })).toHaveCount(0);
    await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toHaveCount(0);
    expect(await page.evaluate(() => Object.keys(sessionStorage).length)).toBe(0);
  });
});
