import { expect, test } from "@playwright/test";

import { loginViaUi, PASSWORD, registerViaApi, uniqueEmail, alertOf } from "./helpers";

test.describe("varias pestañas (RN-2/RN-18, CA-5, CA-11)", () => {
  test("CA-5: dos pestañas recargadas a la vez conservan ambas la sesión (varias veces)", async ({ page, context }) => {
    const email = uniqueEmail("tabs");
    await registerViaApi(page.request, email);
    await loginViaUi(page, email);
    await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
    const other = await context.newPage();
    await other.goto("/account");
    await expect(other.getByRole("heading", { name: "Cuenta" })).toBeVisible();

    for (let i = 0; i < 4; i++) {
      await Promise.all([page.reload(), other.reload()]);
      await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
      await expect(other.getByRole("heading", { name: "Cuenta" })).toBeVisible();
      expect(page.url()).not.toContain("/login");
      expect(other.url()).not.toContain("/login");
    }
    // y la sesión sigue viva en el servidor: una tercera carga también entra
    const third = await context.newPage();
    await third.goto("/packing");
    await expect(third.getByRole("heading", { name: "Cajas y materiales" })).toBeVisible();
  });

  test("tres pestañas abiertas a la vez con el mismo cookie", async ({ page, context }) => {
    const email = uniqueEmail("tres");
    await registerViaApi(page.request, email);
    await loginViaUi(page, email);
    await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
    const tabs = await Promise.all([context.newPage(), context.newPage(), context.newPage()]);
    await Promise.all(tabs.map((t) => t.goto("/analyze")));
    for (const tab of tabs) await expect(tab.getByRole("heading", { name: "Analizar habitación" })).toBeVisible();
  });

  test("el logout en una pestaña deja anónimas a las demás", async ({ page, context }) => {
    const email = uniqueEmail("logout");
    await registerViaApi(page.request, email);
    await loginViaUi(page, email);
    const other = await context.newPage();
    await other.goto("/account");
    await expect(other.getByRole("heading", { name: "Cuenta" })).toBeVisible();

    await page.getByRole("button", { name: "Cerrar sesión" }).first().click();
    await expect(page).toHaveURL(/\/login/);
    await expect(other).toHaveURL(/\/login/); // BroadcastChannel
  });

  test("CA-11: el borrado de cuenta expulsa a las otras pestañas e impide volver a entrar", async ({ page, context }) => {
    const email = uniqueEmail("borrar");
    await registerViaApi(page.request, email);
    await loginViaUi(page, email);
    const other = await context.newPage();
    await other.goto("/");
    await expect(other.getByRole("heading", { name: "Inicio" })).toBeVisible();

    await page.goto("/account");
    await page.getByRole("button", { name: "Borrar mi cuenta" }).click();
    const dialog = page.getByRole("dialog", { name: "Borrar la cuenta" });
    await expect(dialog.getByLabel("Contraseña")).toBeFocused();
    await dialog.getByLabel("Contraseña").fill("contraseña-equivocada-1");
    await dialog.getByRole("button", { name: "Borrar cuenta", exact: true }).click();
    await expect(alertOf(dialog)).toContainText(/contraseña no es correcta/i);
    await expect(page).toHaveURL("/account"); // sigue la cuenta

    await dialog.getByLabel("Contraseña").fill(PASSWORD);
    await dialog.getByRole("button", { name: "Borrar cuenta", exact: true }).click();
    await expect(page).toHaveURL(/\/login/);
    await expect(other).toHaveURL(/\/login/);

    await loginViaUi(page, email); // la cuenta ya no existe
    await expect(alertOf(page)).toContainText(/no son correctos/i);
  });

  test("la cuenta borrada con otra pestaña sin avisar: la siguiente llamada da 401 y pasa a anónimo", async ({
    page,
    context,
  }) => {
    const email = uniqueEmail("borrar401");
    await registerViaApi(page.request, email);
    await loginViaUi(page, email);
    await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
    // Se borra la cuenta por la API (sin pasar por la UI: ninguna pestaña es avisada)
    const token = await page.evaluate(async () => {
      const response = await fetch("/api/v1/auth/refresh", { method: "POST" });
      return ((await response.json()) as { access_token: string }).access_token;
    });
    const deleted = await page.request.delete("/api/v1/users/me", {
      headers: { authorization: `Bearer ${token}` },
      data: { password: PASSWORD },
    });
    expect(deleted.status()).toBe(204);
    const other = await context.newPage();
    await other.goto("/analyze");
    await expect(other).toHaveURL(/\/login/); // el refresh falla: anónimo
  });
});
