import { expect, test } from "@playwright/test";

import { createMoveAndRoom, newUserLoggedIn } from "./helpers";

// Spec 12, fase D: flujo guiado. D1: ruta /rooms y redirección de /moves/[id].

test.describe("rutas del flujo (D1)", () => {
  test("AC-03: crear una mudanza aterriza en /moves/{id}/rooms con el estado vacío (CL3)", async ({ page }) => {
    await newUserLoggedIn(page, "d1crear");
    await page.goto("/moves");
    await page.getByLabel("Nombre", { exact: true }).fill("Nueva");
    await page.getByRole("button", { name: "Crear mudanza" }).click();
    await expect(page).toHaveURL(/\/moves\/[^/]+\/rooms$/);
    await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
    await expect(page.getByText(/aún no tiene habitaciones/i)).toBeVisible();
    await expect(page.getByRole("button", { name: "Añadir habitación" }).last()).toBeVisible();
  });

  test("AC-04: /moves/{id} redirige al paso recomendado (Habitaciones mientras no haya objetos)", async ({ page }) => {
    await newUserLoggedIn(page, "d1redir");
    const { moveId } = await createMoveAndRoom(page, "Redirige", "Salón");
    await page.goto(`/moves/${moveId}`);
    await expect(page).toHaveURL(`/moves/${moveId}/rooms`);
    await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
  });
});
