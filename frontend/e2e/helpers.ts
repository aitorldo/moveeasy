import { expect, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

export const PASSWORD = "una-contraseña-larga-123";
export const VALID_IMAGE = fileURLToPath(new URL("../../docs/ejemplos/habitacion-valida.jpg", import.meta.url));
export const GIF_IMAGE = fileURLToPath(new URL("../../docs/ejemplos/tipo-no-permitido.gif", import.meta.url));

let counter = 0;
/** Email único por ejecución y por test: ningún test depende de otro. */
export function uniqueEmail(tag = "e2e"): string {
  counter += 1;
  return `${tag}-${Date.now().toString(36)}-${counter}@example.com`;
}

/** Alta directa por la API (a través del proxy del frontend). */
export async function registerViaApi(request: APIRequestContext, email: string, password = PASSWORD) {
  const response = await request.post("/api/v1/auth/register", { data: { email, password } });
  expect(response.status(), await response.text()).toBe(201);
}

export async function loginViaUi(page: Page, email: string, password = PASSWORD, next?: string) {
  await page.goto(next ? `/login?next=${encodeURIComponent(next)}` : "/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Contraseña").fill(password);
  await page.getByRole("button", { name: "Entrar" }).click();
}

export async function newUserLoggedIn(page: Page, tag = "e2e"): Promise<string> {
  const email = uniqueEmail(tag);
  await registerViaApi(page.request, email);
  await loginViaUi(page, email);
  await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
  return email;
}

/** Texto "N de L" de la cuota visible en la pantalla. */
export async function quotaOf(page: Page): Promise<{ used: number; limit: number }> {
  const text = await page.getByText(/\d+ de \d+/).first().innerText();
  const match = /(\d+) de (\d+)/.exec(text);
  if (!match) throw new Error(`No se encontró la cuota en: ${text}`);
  return { used: Number(match[1]), limit: Number(match[2]) };
}

/** Región de aviso con texto. Next inserta además un `role="alert"` vacío (anunciador de rutas). */
export function alertOf(scope: Page | Locator): Locator {
  return scope.getByRole("alert").filter({ hasText: /\S/ });
}

/** Crea una mudanza con una habitación por la UI y devuelve los ids de la URL. */
export async function createMoveAndRoom(page: Page, moveName = "Mudanza e2e", roomName = "Salón") {
  await page.goto("/moves");
  await page.getByLabel("Nombre", { exact: true }).fill(moveName);
  await page.getByRole("button", { name: "Crear mudanza" }).click();
  // Spec 13: crear una mudanza lleva al primer paso, /moves/{id}/details (Datos de la mudanza)
  await page.waitForURL(/\/moves\/[^/]+\/details$/);
  await expect(page.getByRole("heading", { level: 1, name: "Datos de la mudanza" })).toBeVisible();
  const moveId = /\/moves\/([^/]+)/.exec(new URL(page.url()).pathname)?.[1] ?? "";
  // Estos tests no prueban los datos: pasan al segundo paso con «Siguiente» (el flujo real del usuario)
  await page.getByRole("link", { name: /^Siguiente: Habitaciones/ }).click();
  await page.waitForURL(/\/moves\/[^/]+\/rooms$/);
  await expect(page.getByRole("heading", { level: 1, name: "Habitaciones" })).toBeVisible();
  await page.getByRole("button", { name: "Añadir habitación" }).click();
  const dialog = page.getByRole("dialog", { name: "Añadir habitación" });
  await dialog.getByLabel("Nombre de la habitación").fill(roomName);
  await dialog.getByRole("button", { name: "Añadir", exact: true }).click();
  await expect(page.getByRole("heading", { level: 3 }).filter({ hasText: roomName })).toBeVisible();
  await page.getByRole("link", { name: roomName, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: roomName })).toBeVisible();
  const roomId = /\/rooms\/([^/]+)/.exec(new URL(page.url()).pathname)?.[1] ?? "";
  return { moveId, roomId };
}

/** Falla el test si la página abre un `alert()` (señal de XSS) y devuelve cuántos se abrieron. */
export function failOnDialogs(page: Page): { count: () => number } {
  let n = 0;
  page.on("dialog", (d) => {
    n++;
    void d.dismiss();
  });
  return { count: () => n };
}
