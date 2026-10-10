import { expect, test } from "@playwright/test";

import { GIF_IMAGE, newUserLoggedIn, quotaOf, VALID_IMAGE, alertOf } from "./helpers";

test.describe("análisis de habitación (CA-7) y packing (CA-8)", () => {
  test("foto válida con el proveedor fake: resultados, JSON crudo y cuota que baja (CA-9)", async ({ page }) => {
    await newUserLoggedIn(page, "analisis");
    await page.goto("/analyze");
    const before = await quotaOf(page);

    await page.getByLabel("Tipo de habitación").selectOption("salon");
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await expect(page.getByRole("img", { name: /Vista previa de la foto seleccionada/ })).toBeVisible();
    await page.getByRole("button", { name: "Analizar foto" }).click();

    const table = page.getByRole("table", { name: "Objetos detectados" });
    await expect(table).toBeVisible();
    await expect(table.getByRole("cell", { name: /Sof[aá] 3 plazas/ }).or(table.getByRole("rowheader", { name: /Sof[aá] 3 plazas/ }))).toBeVisible();
    await expect(page.getByText(/Volumen total estimado/)).toBeVisible();

    await page.getByText("Ver respuesta cruda (JSON)").click();
    await expect(page.getByText(/"catalog_version"/)).toBeVisible();

    await expect.poll(async () => (await quotaOf(page)).used).toBe(before.used + 1);
  });

  test("ficheros no válidos se rechazan en el cliente y no llegan a la API (spec 10)", async ({ page }) => {
    await newUserLoggedIn(page, "invalidos");
    await page.goto("/analyze");
    let sent = 0;
    await page.route("**/api/v1/rooms/analyze", (route) => {
      sent++;
      return route.continue();
    });
    const input = page.getByLabel("Foto de la habitación");

    await input.setInputFiles(GIF_IMAGE);
    await expect(alertOf(page)).toContainText(/formato no compatible/i);

    // Sobre el tope del cliente para la foto ORIGINAL (se rechaza antes de decodificar)
    await input.setInputFiles({ name: "enorme.jpg", mimeType: "image/jpeg", buffer: Buffer.alloc(30 * 1024 * 1024 + 1, 1) });
    await expect(alertOf(page)).toContainText(/archivo demasiado grande/i);

    await input.setInputFiles({ name: "vacio.jpg", mimeType: "image/jpeg", buffer: Buffer.alloc(0) });
    await expect(alertOf(page)).toContainText(/vacío/i);
    await expect(page.getByRole("button", { name: "Analizar foto" })).toBeDisabled();
    expect(sent).toBe(0);
  });

  test("un fichero con extensión de imagen pero contenido que no lo es no se puede decodificar: no se sube (D6)", async ({
    page,
  }) => {
    await newUserLoggedIn(page, "falsa");
    await page.goto("/analyze");
    let sent = 0;
    await page.route("**/api/v1/rooms/analyze", (route) => {
      sent++;
      return route.continue();
    });
    await page.getByLabel("Foto de la habitación").setInputFiles({
      name: "falsa.jpg",
      mimeType: "image/jpeg",
      buffer: Buffer.from("esto no es una imagen, es texto plano"),
    });
    await expect(alertOf(page)).toContainText(/formato no compatible/i);
    await expect(page.getByRole("button", { name: "Analizar foto" })).toBeDisabled();
    expect(sent).toBe(0);
  });

  test("un fallo del proveedor se muestra por código (simulado en el navegador)", async ({ page }) => {
    await newUserLoggedIn(page, "proveedor");
    await page.goto("/analyze");
    await page.route("**/api/v1/rooms/analyze", (route) =>
      route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "VISION_UNAVAILABLE", message: "texto interno del proveedor" } }),
      }),
    );
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await page.getByRole("button", { name: "Analizar foto" }).click();
    const alert = alertOf(page);
    await expect(alert).toContainText(/servicio de análisis no está disponible/i);
    await expect(alert).not.toContainText("texto interno");
  });

  test("texto del modelo que parece HTML se muestra literal (simulado)", async ({ page }) => {
    await newUserLoggedIn(page, "xss");
    await page.goto("/analyze");
    const hostile = '<img src=x onerror="window.__pwned=1">';
    await page.route("**/api/v1/rooms/analyze", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          room_type: "salon",
          catalog_version: "1.0.0",
          total_volume_m3: "0.20",
          warnings: [],
          items: [
            { catalog_key: "silla", name: hostile, quantity: 1, unit_volume_m3: "0.20", total_volume_m3: "0.20", confidence: 0.9, confidence_level: "alta", is_estimated: false, fragile: false },
          ],
        }),
      }),
    );
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await page.getByRole("button", { name: "Analizar foto" }).click();
    await expect(page.getByText(hostile, { exact: true }).first()).toBeVisible();
    expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
    expect(await page.locator("table img").count()).toBe(0);
  });

  test("CA-8: packing a partir del análisis y con entrada manual", async ({ page }) => {
    await newUserLoggedIn(page, "packing");
    await page.goto("/analyze");
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await page.getByRole("button", { name: "Analizar foto" }).click();
    await expect(page.getByRole("table", { name: "Objetos detectados" })).toBeVisible();
    await page.getByRole("button", { name: "Añadir a mi mudanza" }).click();
    await page.getByRole("link", { name: "Calcular cajas y materiales" }).click();

    await expect(page).toHaveURL("/packing");
    const rooms = page.getByRole("list", { name: "Habitaciones añadidas" });
    await expect(rooms.getByText("Salón")).toBeVisible();

    // entrada manual: una habitación más con un objeto «otro» con volumen
    const form = page.getByRole("form", { name: "Añadir una habitación a mano" });
    await form.getByLabel("Nombre de la habitación").fill("Garaje");
    await form.getByLabel("Tipo de habitación").selectOption("trastero");
    await form.getByLabel("Objeto 1", { exact: true }).selectOption("otro");
    await form.getByLabel(/Volumen estimado del objeto 1/).fill("0,40");
    await form.getByRole("button", { name: "Añadir habitación" }).click();
    await expect(rooms.getByText("Garaje")).toBeVisible();

    await page.getByLabel("Nivel de contenido").selectOption("abundante");
    await page.getByRole("button", { name: "Calcular cajas y materiales" }).click();
    await expect(page.getByRole("heading", { name: "Resultado" })).toBeVisible();
    const buy = page.getByRole("table", { name: "Cajas a comprar" });
    await expect(buy).toBeVisible();
    await expect(page.getByRole("table", { name: "Cajas por habitación" })).toContainText("Garaje");
    await expect(page.getByText(/Cinta adhesiva/)).toBeVisible();
    await expect(page.getByText(/Volumen total:/)).toBeVisible();
    await page.getByText("Ver respuesta cruda (JSON)").click();
    await expect(page.getByText(/"rules_version"/)).toBeVisible();
  });

  test("packing: entradas inválidas se explican y el servidor rechaza claves desconocidas", async ({ page }) => {
    await newUserLoggedIn(page, "packinvalido");
    await page.goto("/packing");
    await expect(page.getByText(/Aún no has añadido ninguna habitación/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Calcular cajas y materiales" })).toBeDisabled();
    const form = page.getByRole("form", { name: "Añadir una habitación a mano" });
    await form.getByLabel("Nombre de la habitación").fill("Cocina");
    await form.getByLabel("Objeto 1", { exact: true }).selectOption("silla");
    await form.getByLabel(/Cantidad del objeto 1/).fill("51");
    await form.getByRole("button", { name: "Añadir habitación" }).click();
    await expect(alertOf(form)).toContainText(/entero entre 1 y 50/);
  });

  test("CA-9: con la cuota agotada el botón queda deshabilitado y se muestra la hora de reinicio", async ({ page }) => {
    await newUserLoggedIn(page, "agotar");
    await page.goto("/analyze");
    const { limit } = await quotaOf(page);
    test.skip(limit > 5, `Esta prueba agota la cuota: usa make e2e (cuota 3). Cuota actual: ${limit}`);
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    for (let i = 0; i < limit; i++) {
      await page.getByRole("button", { name: "Analizar foto" }).click();
      await expect(page.getByRole("table", { name: "Objetos detectados" })).toBeVisible();
      await expect.poll(async () => (await quotaOf(page)).used).toBe(i + 1);
    }
    const exhausted = page.getByRole("button", { name: "Cuota agotada" });
    await expect(exhausted).toBeVisible();
    await expect(exhausted).toBeDisabled();
    await expect(page.getByText(/Has agotado la cuota de hoy/)).toBeVisible();
    await expect(page.getByText(/00:00 UTC/)).toBeVisible();
  });

  test("la cuota de un usuario no afecta a la de otro", async ({ browser }) => {
    const a = await (await browser.newContext()).newPage();
    const b = await (await browser.newContext()).newPage();
    await newUserLoggedIn(a, "ua");
    await newUserLoggedIn(b, "ub");
    await a.goto("/analyze");
    await a.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await a.getByRole("button", { name: "Analizar foto" }).click();
    await expect(a.getByRole("table", { name: "Objetos detectados" })).toBeVisible();
    await b.goto("/analyze");
    expect((await quotaOf(b)).used).toBe(0);
    await a.context().close();
    await b.context().close();
  });

  test("access token caducado durante la subida: refresh transparente y sigue en la pantalla", async ({ page }) => {
    await newUserLoggedIn(page, "caduca");
    await page.goto("/analyze");
    let first = true;
    await page.route("**/api/v1/rooms/analyze", (route) => {
      if (first) {
        first = false;
        return route.fulfill({
          status: 401,
          contentType: "application/json",
          body: JSON.stringify({ error: { code: "UNAUTHORIZED", message: "x" } }),
        });
      }
      return route.continue();
    });
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await page.getByRole("button", { name: "Analizar foto" }).click();
    await expect(page.getByRole("table", { name: "Objetos detectados" })).toBeVisible();
    await expect(page).toHaveURL("/analyze");
  });
});
