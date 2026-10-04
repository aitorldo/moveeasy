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

    for (const [path, back] of [
      [`/moves/${moveId}`, "/moves"],
      [`/moves/${moveId}/packing`, "/moves"],
    ] as const) {
      await intruder.goto(path);
      await expect(intruder).toHaveURL(new RegExp(`${back}$`));
    }
    await intruder.goto(`/moves/${moveId}/rooms/${roomId}`);
    await expect(intruder).toHaveURL(/\/moves$/); // 404 de la habitación → mudanza → lista
    await expect(intruder.getByText("Dormitorio secreto")).toHaveCount(0);

    // y la dueña sigue viendo lo suyo
    await page.goto(`/moves/${moveId}`);
    await expect(page.getByText("Dormitorio secreto")).toBeVisible();
    await other.close();
  });

  test("sin sesión la API de inventario responde 401", async ({ page }) => {
    for (const path of ["/api/v1/moves", "/api/v1/catalog", "/api/v1/moves/00000000-0000-0000-0000-000000000001/packing-plan"]) {
      const r = await page.request.get(path);
      expect(r.status(), path).toBe(401);
    }
  });
});
