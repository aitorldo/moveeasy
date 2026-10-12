import { expect, test } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

test.describe("acceso cruzado entre dos usuarios (spec 06, CA-9)", () => {
  test("un usuario no ve ni abre la mudanza, la habitación o el plan de otro", async ({ browser, page }) => {
    await newUserLoggedIn(page, "duena");
    const { moveId, roomId } = await createMoveAndRoom(page, "Mudanza privada", "Dormitorio secreto");

    const other = await browser.newContext({ baseURL: page.url().split("/moves")[0] });
    const intruder = await other.newPage();
    await newUserLoggedIn(intruder, "intruso");
    await intruder.goto("/moves");
    await expect(intruder.getByRole("link", { name: "Mudanza privada" })).toHaveCount(0);

    // Spec 12, AC-06 / R5.9: se queda en la ruta con «Mudanza no encontrada» (la API da 404 igual
    // para ajena que para inexistente) y la mudanza ajena no aparece en el selector de la cabecera.
    for (const path of [
      `/moves/${moveId}`,
      `/moves/${moveId}/packing`,
      `/moves/${moveId}/budget`,
      `/moves/${moveId}/planner`,
      `/moves/${moveId}/rooms/${roomId}`, // 404 de la habitación → mudanza → «no encontrada»
    ]) {
      await intruder.goto(path);
      await expect(intruder.getByRole("heading", { level: 1, name: "Mudanza no encontrada" }), path).toBeVisible();
      // el intruso no tiene mudanzas: la mudanza de la dueña no aparece en su cabecera
      await expect(intruder.getByRole("link", { name: "Crear mi primera mudanza" }), path).toBeVisible();
      expect(await intruder.evaluate(() => localStorage.getItem("moveeasy.lastMoveId")), path).toBeNull();
    }
    await expect(intruder.getByText("Dormitorio secreto")).toHaveCount(0);

    // y la dueña sigue viendo lo suyo
    await page.goto(`/moves/${moveId}/rooms`);
    await expect(page.getByRole("heading", { level: 3, name: "Dormitorio secreto" })).toBeVisible();
    await other.close();
  });

  test("sin sesión la API de inventario responde 401", async ({ page }) => {
    for (const path of ["/api/v1/moves", "/api/v1/catalog", "/api/v1/moves/00000000-0000-0000-0000-000000000001/packing-plan"]) {
      const r = await page.request.get(path);
      expect(r.status(), path).toBe(401);
    }
  });
});
