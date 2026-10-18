import { expect, test } from "@playwright/test";

import { publicImageUrls } from "./image-assets";

// Spec 14b §5: cada fichero de public/images/** se sirve (200) desde el mismo origen
test("los assets visuales de public/images responden 200 con su tipo de imagen", async ({ request }) => {
  const urls = publicImageUrls();
  expect(urls.length).toBeGreaterThan(30); // 14m: tras retirar los renders sin uso quedan 35 ficheros (antes > 40) // 35 renders + 10 ilustraciones + 3 patrones + fondo del login
  for (const url of urls) {
    const response = await request.get(url);
    expect(response.status(), url).toBe(200);
    expect(response.headers()["content-type"], url).toMatch(/^image\/(webp|png|svg\+xml)/);
  }
});

// Spec 14b-bis §5: favicon, iconos de app y marca desde el mismo origen, enlazados en <head>
test("favicon, icon.png y apple-icon.png responden 200 y el <head> los enlaza", async ({ page, request }) => {
  await page.goto("/login");
  const hrefs = await page.locator('head link[rel~="icon"], head link[rel="apple-touch-icon"]').evaluateAll((els) => els.map((e) => (e as HTMLLinkElement).getAttribute("href") ?? ""));
  for (const base of ["/favicon.ico", "/icon.png", "/apple-icon.png"]) {
    expect(hrefs.some((h) => h.startsWith(base)), base).toBe(true);
    const response = await request.get(base);
    expect(response.status(), base).toBe(200);
    expect(response.headers()["content-type"], base).toMatch(/^image\//);
  }
});

test("la cabecera de /login muestra el símbolo de la marca junto al nombre «MoveEasy»", async ({ page }) => {
  const mark = page.waitForResponse((r) => r.url().endsWith("/images/brand/moveeasy-mark.svg"));
  await page.goto("/login");
  expect((await mark).status()).toBe(200);
  await expect(page.getByRole("link", { name: "MoveEasy" })).toBeVisible();
});
