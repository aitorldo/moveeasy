import { expect, test } from "@playwright/test";

import { loginViaUi, newUserLoggedIn, PASSWORD, registerViaApi, uniqueEmail, alertOf } from "./helpers";

test.describe("registro, login y sesión (CA-2, CA-4, CA-10, CA-12)", () => {
  test("registro, página privada, recarga y logout de extremo a extremo", async ({ page }) => {
    const email = uniqueEmail("ruta");
    await page.goto("/register");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Contraseña").fill(PASSWORD);
    await page.getByRole("button", { name: "Crear cuenta" }).click();

    await expect(page).toHaveURL("/");
    await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
    await expect(page.getByText(email).first()).toBeVisible(); // el chip de cuenta de escritorio repite el correo (spec 14d)

    await page.reload(); // CA-4: la sesión se restaura desde la cookie de refresh
    await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
    await expect(page.getByText(email).first()).toBeVisible(); // el chip de cuenta de escritorio repite el correo (spec 14d)

    await page.getByRole("button", { name: "Cerrar sesión" }).first().click();
    await expect(page).toHaveURL(/\/login/);
    await page.reload(); // tras logout, recargar deja anónimo
    await expect(page).toHaveURL(/\/login/);
    await page.goto("/");
    await expect(page).toHaveURL(/\/login\?next=%2F$/);
  });

  test("las rutas privadas redirigen a /login con next y se vuelve tras el login", async ({ page }) => {
    const email = uniqueEmail("next");
    await registerViaApi(page.request, email);
    for (const route of ["/", "/analyze", "/packing", "/account"]) {
      await page.goto(route);
      await expect(page).toHaveURL(new RegExp(`/login\\?next=${encodeURIComponent(route).replace(/%/g, "%")}`));
    }
    await loginViaUi(page, email, PASSWORD, "/account");
    await expect(page).toHaveURL("/account");
    await expect(page.getByRole("heading", { name: "Cuenta" })).toBeVisible();
  });

  test("un next externo se ignora y se va a /", async ({ page }) => {
    const email = uniqueEmail("ext");
    await registerViaApi(page.request, email);
    for (const next of ["https://otro-sitio.com", "//otro-sitio.com", "/\\otro-sitio.com", "javascript:alert(1)"]) {
      await loginViaUi(page, email, PASSWORD, next);
      await expect(page).toHaveURL("/");
      expect(new URL(page.url()).origin).toBe(new URL(test.info().project.use.baseURL ?? "http://localhost:3000").origin);
      await page.getByRole("button", { name: "Cerrar sesión" }).first().click();
      await expect(page).toHaveURL(/\/login/);
    }
  });

  test("credenciales incorrectas: mismo mensaje para email inexistente y contraseña errónea", async ({ page }) => {
    const email = uniqueEmail("cred");
    await registerViaApi(page.request, email);
    await loginViaUi(page, email, "contraseña-equivocada-1");
    const wrong = await alertOf(page).innerText();
    await loginViaUi(page, uniqueEmail("nadie"), "contraseña-equivocada-1");
    const unknown = await alertOf(page).innerText();
    expect(wrong).toMatch(/email o la contraseña no son correctos/i);
    expect(unknown).toBe(wrong);
  });

  test("registro: email duplicado y contraseña corta", async ({ page }) => {
    const email = uniqueEmail("dup");
    await registerViaApi(page.request, email);
    await page.goto("/register");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Contraseña").fill(PASSWORD);
    await page.getByRole("button", { name: "Crear cuenta" }).click();
    await expect(alertOf(page)).toContainText(/ya existe una cuenta/i);

    await page.getByLabel("Email").fill(uniqueEmail("corta"));
    await page.getByLabel("Contraseña").fill("corta");
    await page.getByRole("button", { name: "Crear cuenta" }).click();
    await expect(alertOf(page)).toContainText(/al menos 12 caracteres/i);
  });

  test("CA-10: tras 5 fallos el 6.º intento muestra la cuenta atrás de Retry-After", async ({ page }) => {
    const email = uniqueEmail("limite");
    await registerViaApi(page.request, email);
    await page.goto("/login");
    for (let i = 0; i < 5; i++) {
      await page.getByLabel("Email").fill(email);
      await page.getByLabel("Contraseña").fill(`mala-contraseña-${i}-xx`);
      await page.getByRole("button", { name: "Entrar" }).click();
      await expect(alertOf(page)).toContainText(/no son correctos/i);
    }
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Contraseña").fill(PASSWORD); // aunque sea la correcta
    await page.getByRole("button", { name: "Entrar" }).click();
    await expect(alertOf(page)).toContainText(/demasiados intentos/i);
    const button = page.getByRole("button", { name: /^Espera \d+ s$/ });
    await expect(button).toBeVisible();
    await expect(button).toBeDisabled();
    const first = Number(/(\d+)/.exec(await button.innerText())?.[1]);
    await page.waitForTimeout(2200);
    const later = Number(/(\d+)/.exec(await page.getByRole("button", { name: /^Espera \d+ s$/ }).innerText())?.[1]);
    expect(later).toBeLessThan(first); // la cuenta atrás avanza
  });

  test("doble clic en Entrar = una sola petición de login", async ({ page }) => {
    const email = uniqueEmail("doble");
    await registerViaApi(page.request, email);
    let logins = 0;
    await page.route("**/api/v1/auth/login", async (route) => {
      logins++;
      await new Promise((r) => setTimeout(r, 300));
      await route.continue();
    });
    await page.goto("/login");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Contraseña").fill(PASSWORD);
    await page.getByRole("button", { name: "Entrar" }).dblclick();
    await expect(page).toHaveURL("/");
    expect(logins).toBe(1);
  });
});

test("usuario demo de dev (make seed-demo) puede entrar", async ({ page }) => {
  const demoPassword = process.env.MOVEEASY_DEMO_PASSWORD;
  test.skip(!process.env.E2E_DEMO || !demoPassword, "Solo si se ha ejecutado make seed-demo con MOVEEASY_DEMO_PASSWORD (E2E_DEMO=1)");
  await loginViaUi(page, "demo@moveeasy.dev", demoPassword ?? "");
  await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
});

test("el helper de usuario nuevo funciona", async ({ page }) => {
  await newUserLoggedIn(page, "helper");
  await expect(page.getByRole("navigation", { name: "Principal" })).toBeVisible();
});
