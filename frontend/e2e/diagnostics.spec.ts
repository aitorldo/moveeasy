import { expect, test } from "@playwright/test";

import { newUserLoggedIn } from "./helpers";

test.describe("diagnóstico (solo dev)", () => {
  test("estado de salud y sesión sin mostrar el token completo", async ({ page }) => {
    await newUserLoggedIn(page, "diag");
    await page.goto("/diagnostics");
    await expect(page.getByRole("heading", { name: /Diagnóstico/ })).toBeVisible();

    const session = page.getByRole("region", { name: "Sesión" });
    await expect(session.getByText(/sub:/)).toBeVisible();
    await expect(session.getByText(/Caduca en \d+ s/)).toBeVisible();
    const body = await page.locator("body").innerText();
    expect(body).not.toMatch(/eyJ[A-Za-z0-9_-]{15,}/); // nunca un JWT completo

    await page.getByRole("button", { name: "Consultar salud" }).click();
    const health = page.getByRole("region", { name: "Estado de salud" });
    await expect(health).toContainText('"status": "ok"');
    await expect(health).toContainText('"status": "ready"');
  });

  test("llamada protegida sin token: 401", async ({ page }) => {
    await newUserLoggedIn(page, "sintoken");
    await page.goto("/diagnostics");
    await page.getByRole("button", { name: /Llamada sin token/ }).click();
    await expect(page.getByText(/HTTP 401 · UNAUTHORIZED/)).toBeVisible();
  });

  test("CA-6: refresh doble concurrente = un 200, un 401, familia revocada y sesión cerrada", async ({ page }) => {
    await newUserLoggedIn(page, "doblerefresh");
    await page.goto("/diagnostics");
    await expect(page.getByText(/Caduca en/)).toBeVisible();

    await page.getByRole("button", { name: "Refresh doble concurrente" }).click();
    const region = page.getByRole("region", { name: "Refresh doble concurrente" });
    await expect(region).toContainText("HTTP 200");
    await expect(region).toContainText("HTTP 401");
    await expect(region).toContainText(/familia revocada/i);
    const text = await region.innerText();
    expect(text.match(/Petición \d: HTTP 200/g)).toHaveLength(1); // un 200...
    expect(text.match(/Petición \d: HTTP 401/g)).toHaveLength(1); // ...y un 401

    // la familia está revocada: el siguiente refresh normal falla y la sesión se cierra
    await page.getByRole("button", { name: "Forzar refresh" }).click();
    await expect(page).toHaveURL(/\/login/);
    await page.reload();
    await expect(page).toHaveURL(/\/login/); // y recargar no la recupera
  });

  test("forzar refresh normal mantiene la sesión", async ({ page }) => {
    await newUserLoggedIn(page, "refresh");
    await page.goto("/diagnostics");
    await page.getByRole("button", { name: "Forzar refresh" }).click();
    await expect(page.getByText(/Refresh correcto/)).toBeVisible();
    await expect(page).toHaveURL(/\/diagnostics/);
  });

  test("la cuota se refresca desde el diagnóstico", async ({ page }) => {
    await newUserLoggedIn(page, "cuota");
    await page.goto("/diagnostics");
    const region = page.getByRole("region", { name: "Cuota" });
    await expect(region.getByText(/0 de \d+/)).toBeVisible();
    await region.getByRole("button", { name: "Refrescar cuota" }).click();
    await expect(region.getByText(/0 de \d+/)).toBeVisible();
  });
});
