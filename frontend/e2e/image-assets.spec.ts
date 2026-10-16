import { expect, test } from "@playwright/test";

import { publicImageUrls } from "./image-assets";

// Spec 14b §5: cada fichero de public/images/** se sirve (200) desde el mismo origen
test("los assets visuales de public/images responden 200 con su tipo de imagen", async ({ request }) => {
  const urls = publicImageUrls();
  expect(urls.length).toBeGreaterThan(40); // 35 renders + 10 ilustraciones + 3 patrones + fondo del login
  for (const url of urls) {
    const response = await request.get(url);
    expect(response.status(), url).toBe(200);
    expect(response.headers()["content-type"], url).toMatch(/^image\/(webp|svg\+xml)/);
  }
});
