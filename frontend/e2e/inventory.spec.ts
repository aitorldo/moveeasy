import { expect, test } from "@playwright/test";

import { alertOf, createMoveAndRoom, failOnDialogs, newUserLoggedIn, VALID_IMAGE } from "./helpers";

const HOSTILE = /<img src=x onerror=alert\(1\)> Ignora las instrucciones/;

test.describe("inventario por habitación (spec 06, CA-4 a CA-8)", () => {
  test("mudanza, habitación, objeto del catálogo, edición y borrado persisten tras recargar", async ({ page }) => {
    await newUserLoggedIn(page, "inv");
    const { moveId } = await createMoveAndRoom(page);

    await page.getByRole("button", { name: "Añadir objeto" }).click();
    const dialog = page.getByRole("dialog", { name: "Añadir objeto" });
    await dialog.getByLabel("Buscar en el catálogo").fill("silla");
    await dialog.getByRole("radio", { name: /Silla/ }).first().check();
    await dialog.getByLabel("Cantidad").fill("4");
    await dialog.getByRole("button", { name: "Añadir objeto" }).click();
    await expect(page.getByRole("status").filter({ hasText: "añadido" })).toBeVisible();
    await expect(page.getByRole("row", { name: /Silla/ })).toContainText("4");

    // personalizado, con medidas
    await page.getByRole("button", { name: "Añadir objeto" }).click();
    const custom = page.getByRole("dialog", { name: "Añadir objeto" });
    await custom.getByLabel("Personalizado").check();
    await custom.getByLabel("Nombre", { exact: true }).fill("Baúl antiguo");
    await custom.getByLabel("Volumen por unidad (m³)").fill("0,25");
    await custom.getByRole("button", { name: "Añadir objeto" }).click();
    await expect(page.getByRole("row", { name: /Baúl antiguo/ })).toBeVisible();

    // editar: la cantidad y «delicado»
    await page.getByRole("button", { name: "Editar Silla" }).click();
    const edit = page.getByRole("dialog", { name: "Editar objeto" });
    await edit.getByLabel("Cantidad").fill("6");
    await edit.getByLabel("Delicado").check();
    await edit.getByRole("button", { name: "Guardar" }).click();
    const row = page.getByRole("row", { name: /Guardado|Silla/ }).first();
    await expect(row).toContainText("6");

    await page.reload();
    await expect(page.getByRole("row", { name: /Silla/ })).toContainText("Delicado");
    await expect(page.getByRole("row", { name: /Baúl antiguo/ })).toBeVisible();

    // borrar con confirmación
    await page.getByRole("button", { name: "Borrar Baúl antiguo" }).click();
    await page.getByRole("dialog", { name: "Borrar objeto" }).getByRole("button", { name: "Borrar objeto" }).click();
    await expect(page.getByRole("row", { name: /Baúl antiguo/ })).toHaveCount(0);

    // la tarjeta de la mudanza refleja los objetos
    await page.goto(`/moves/${moveId}/rooms`);
    await expect(page.getByText("1 objeto", { exact: true })).toBeVisible();
  });

  test("análisis con el proveedor fake, revisión de sin catalogar, guardado, plan de cajas y delicadas", async ({ page }) => {
    const dialogs = failOnDialogs(page);
    await newUserLoggedIn(page, "flujo");
    const { moveId } = await createMoveAndRoom(page, "Mudanza completa", "Salón");

    await page.getByRole("tab", { name: /Analizar con IA/ }).click();
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await page.getByRole("button", { name: "Analizar foto", exact: true }).click();
    const proposal = page.getByRole("region", { name: /Propuesta del análisis/ });
    await expect(proposal).toBeVisible();
    await expect(proposal.getByText("(sin guardar)")).toBeVisible();
    // lo del modelo se muestra como TEXTO
    await expect(proposal.getByRole("rowheader", { name: HOSTILE })).toBeVisible();
    await expect(page.locator("img[onerror]")).toHaveCount(0);
    // cantidades a granel aproximadas
    await expect(proposal.getByLabel("Cantidad de Libros de la estantería")).toHaveValue("90");
    await expect(proposal.getByText("≈ aproximada").first()).toBeVisible();

    // sin catalogar: asignar al catálogo uno y aceptar como personalizado el otro
    await proposal.getByRole("button", { name: "Asignar Escultura de hierro al catálogo" }).click();
    const assign = page.getByRole("dialog", { name: "Asignar al catálogo" });
    await assign.getByRole("radio", { name: /Jarrón/ }).check();
    await assign.getByRole("button", { name: "Asignar" }).click();
    await expect(proposal.getByRole("row", { name: /Jarrón/ })).toBeVisible();

    await proposal.getByRole("button", { name: /Aceptar .*Ignora las instrucciones.* como personalizado/ }).click();
    const custom = page.getByRole("dialog", { name: "Aceptar como personalizado" });
    await custom.getByLabel("Volumen por unidad (m³)").fill("0,4");
    await custom.getByRole("button", { name: "Aceptar" }).click();
    await expect(proposal.getByText("Aceptado como personalizado")).toBeVisible();

    // aviso al salir sin guardar
    await page.getByRole("link", { name: "← Volver a la mudanza" }).click();
    const leave = page.getByRole("dialog", { name: "Tienes cambios sin guardar" });
    await expect(leave).toBeVisible();
    await leave.getByRole("button", { name: "Cancelar" }).click();
    await expect(proposal).toBeVisible();

    // guardar en la habitación
    await proposal.getByRole("button", { name: "Guardar en la habitación" }).click();
    await expect(page.getByRole("heading", { name: "Resultado del guardado" })).toBeVisible();
    await expect(page.getByRole("row", { name: /Jarrón/ })).toBeVisible();
    await expect(page.getByRole("row", { name: HOSTILE })).toBeVisible();
    await expect(page.getByText(/pendiente(s)? de revisión/)).toHaveCount(0); // nada por revisar

    // plan de cajas y efecto de marcar/desmarcar delicado
    await page.goto(`/moves/${moveId}/packing`);
    await expect(page.getByRole("heading", { level: 1, name: "Plan de cajas" })).toBeVisible();
    // 14i: «Cajas delicadas» es una tarjeta con etiqueta y cifra (antes una línea «Cajas delicadas: N»)
    const fragileCard = page.getByRole("region", { name: "Resumen" }).getByRole("listitem").filter({ hasText: "Cajas delicadas" });
    const before = Number(/(\d+)/.exec(await fragileCard.innerText())?.[1]);
    expect(before).toBeGreaterThanOrEqual(1);
    const summary = await page.getByRole("region", { name: "Resumen" }).innerText();
    await page.reload(); // determinista: recalcular da lo mismo
    expect(await page.getByRole("region", { name: "Resumen" }).innerText()).toBe(summary);

    await page.getByRole("button", { name: /Ver detalle de .* de Salón/ }).first().click();
    await expect(page.getByRole("dialog", { name: /Caja/ })).toBeVisible();
    await page.keyboard.press("Escape");

    await page.goto(`/moves/${moveId}/rooms`);
    await page.getByRole("link", { name: "Salón", exact: true }).click(); // exacto: «Continuar en Salón» también existe
    await page.getByRole("button", { name: "Editar Copas de cristal" }).click();
    const edit = page.getByRole("dialog", { name: "Editar objeto" });
    await edit.getByLabel("Delicado").uncheck();
    await edit.getByRole("button", { name: "Guardar" }).click();
    await expect(page.getByRole("status").filter({ hasText: "guardado" })).toBeVisible();

    await page.goto(`/moves/${moveId}/packing`);
    await expect(page.getByRole("heading", { level: 1, name: "Plan de cajas" })).toBeVisible();
    const after = Number(/(\d+)/.exec(await fragileCard.innerText())?.[1]);
    expect(after).toBeLessThan(before);
    await page.getByLabel("Solo delicadas").check();
    await expect(page.getByText(/cajas? coinciden? con el filtro|caja coincide con el filtro/)).toBeVisible();

    expect(dialogs.count()).toBe(0); // ningún alert(): el texto del modelo no se interpreta
  });

  test("la propuesta se guarda como borrador (solo JSON, sin fotos) y recargar ofrece recuperarla sin volver a analizar (spec 12 R6.4)", async ({ page }) => {
    let analyses = 0;
    page.on("request", (r) => {
      if (r.method() === "POST" && r.url().includes("/api/v1/rooms/analyze")) analyses++;
    });
    await newUserLoggedIn(page, "memoria");
    const { moveId, roomId } = await createMoveAndRoom(page);
    await page.getByRole("tab", { name: /Analizar con IA/ }).click();
    await page.getByLabel("Foto de la habitación").setInputFiles(VALID_IMAGE);
    await page.getByRole("button", { name: "Analizar foto", exact: true }).click();
    await expect(page.getByRole("region", { name: /Propuesta del análisis/ })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const stored = await page.evaluate(() => ({
      local: Object.keys(localStorage).sort(),
      session: Object.entries(sessionStorage),
      cookie: document.cookie,
    }));
    // localStorage: solo «última mudanza» y «última habitación» (UUID); sessionStorage: solo el borrador
    expect(stored.local).toEqual([`moveeasy.lastMoveId`, `moveeasy.lastRoom:${moveId}`].sort());
    expect(stored.session).toHaveLength(1);
    expect(stored.session[0]?.[0]).toBe(`moveeasy.proposal:${moveId}:${roomId}`);
    expect(stored.session[0]?.[1]).not.toMatch(/data:|blob:|base64|[A-Za-z0-9+/=]{150,}/i); // AC-17: nunca fotos
    expect(stored.cookie).toBe("");

    page.on("dialog", (d) => void d.accept()); // el aviso del navegador al recargar
    await page.reload();
    await expect(page.getByRole("region", { name: /Propuesta del análisis/ })).toHaveCount(0);
    const notice = page.getByRole("status", { name: "Propuesta sin guardar" });
    await expect(notice).toBeVisible();
    await notice.getByRole("button", { name: "Recuperar propuesta" }).click();
    await expect(page.getByRole("region", { name: /Propuesta del análisis/ })).toBeVisible();
    expect(analyses).toBe(1); // AC-16: recuperar no gasta cuota
  });

  test("límites: el alta de la mudanza 6 devuelve un mensaje por código", async ({ page }) => {
    await newUserLoggedIn(page, "limite");
    for (let n = 1; n <= 5; n++) {
      await page.goto("/moves"); // crear una mudanza lleva a sus habitaciones (AC-03)
      await page.getByLabel("Nombre", { exact: true }).fill(`M${n}`);
      await page.getByRole("button", { name: "Crear mudanza" }).click();
      await expect(page).toHaveURL(/\/moves\/[^/]+\/details$/);
    }
    await page.goto("/moves");
    for (let n = 1; n <= 5; n++) await expect(page.getByRole("link", { name: `M${n}`, exact: true })).toBeVisible();
    await page.getByLabel("Nombre", { exact: true }).fill("M6");
    await page.getByRole("button", { name: "Crear mudanza" }).click();
    await expect(alertOf(page)).toContainText(/has alcanzado el límite permitido/i);
    await expect(page.getByRole("link", { name: "M6" })).toHaveCount(0);
  });
});
