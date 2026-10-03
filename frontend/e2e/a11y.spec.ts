import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { newUserLoggedIn, PASSWORD, uniqueEmail, VALID_IMAGE, alertOf } from "./helpers";

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

test.describe("accesibilidad (CA-14)", () => {
  test("login y registro: cero violaciones serious/critical (incluido el contraste)", async ({ page }) => {
    for (const route of ["/login", "/register"]) {
      await page.goto(route);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      expect(await seriousViolations(page), route).toEqual([]);
    }
  });

  test("pantallas privadas con datos: cero violaciones serious/critical", async ({ page }) => {
    await newUserLoggedIn(page, "axe");
    for (const route of ["/", "/account", "/packing", "/diagnostics"]) {
      await page.goto(route);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await seriousViolations(page), route).toEqual([]);
    }
    await page.goto("/analyze");
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    expect(await seriousViolations(page), "/analyze con vista previa").toEqual([]);
    await page.getByRole("button", { name: "Analizar foto" }).click();
    await expect(page.getByRole("table", { name: "Objetos detectados" })).toBeVisible();
    expect(await seriousViolations(page), "/analyze con resultados").toEqual([]);
  });

  test("diálogo de borrado y errores de formulario sin violaciones", async ({ page }) => {
    await newUserLoggedIn(page, "axedlg");
    await page.goto("/account");
    await page.getByRole("button", { name: "Borrar mi cuenta" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    expect(await seriousViolations(page), "diálogo").toEqual([]);
    await page.keyboard.press("Escape");
    await page.context().clearCookies();
    await page.goto("/login");
    await page.getByRole("button", { name: "Entrar" }).click();
    await expect(alertOf(page)).toBeVisible();
    expect(await seriousViolations(page), "login con error").toEqual([]);
  });

  test("uso completo solo con teclado: skip link, login y navegación", async ({ page }) => {
    const email = uniqueEmail("teclado");
    await page.request.post("/api/v1/auth/register", { data: { email, password: PASSWORD } });
    await page.goto("/login");
    await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible(); // la app ya hidrató

    await page.keyboard.press("Tab");
    // En dev, Next inserta antes su indicador (<nextjs-portal>): no existe en producción
    if (await page.evaluate(() => document.activeElement?.tagName === "NEXTJS-PORTAL")) {
      await page.keyboard.press("Tab");
    }
    await expect(page.getByRole("link", { name: "Saltar al contenido" })).toBeFocused(); // skip link primero
    await page.keyboard.press("Tab"); // enlace "MoveEasy" de la cabecera
    await page.keyboard.press("Tab"); // email
    await expect(page.getByLabel("Email")).toBeFocused();
    await page.keyboard.type(email);
    await page.keyboard.press("Tab");
    await expect(page.getByLabel("Contraseña")).toBeFocused();
    await page.keyboard.type(PASSWORD);
    await page.keyboard.press("Enter"); // envía el formulario
    await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();

    // foco visible: el elemento enfocado tiene un contorno
    await page.keyboard.press("Tab");
    const outline = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement;
      const style = getComputedStyle(el);
      return { width: style.outlineWidth, style: style.outlineStyle };
    });
    expect(outline.style).not.toBe("none");
    expect(parseFloat(outline.width)).toBeGreaterThanOrEqual(2);

    // navegar por teclado a Cuenta
    const link = page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: "Cuenta" });
    await link.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Cuenta" })).toBeVisible();
    // tras navegar, el foco pasa al contenido principal (RN-13)
    await expect(page.locator("main#contenido")).toBeFocused();
  });

  test("zoom al 200 %: el contenido sigue usable sin scroll horizontal en login", async ({ page }) => {
    await page.setViewportSize({ width: 640, height: 800 }); // 1280 px a zoom 200 %
    await page.goto("/login");
    await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(overflow).toBe(false);
  });

  test("prefers-reduced-motion se respeta (sin animaciones largas)", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/login");
    const duration = await page.evaluate(() => getComputedStyle(document.body).animationDuration);
    expect(["0.01ms", "1e-05s", "0s"]).toContain(duration);
  });
});
