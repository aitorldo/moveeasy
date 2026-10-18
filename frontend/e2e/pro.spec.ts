import { expect, test } from "@playwright/test";

import { alertOf } from "./helpers";
import { publicImageUrls } from "./image-assets";

// Contra `make pro` (puerto 3001): npx playwright test --project=pro
test.describe("producción (CA-13)", () => {
  test("/diagnostics y /health/* no existen: 404 reales", async ({ request }) => {
    for (const path of ["/diagnostics", "/health/live", "/health/ready", "/docs", "/openapi.json"]) {
      expect((await request.get(path)).status(), path).toBe(404);
    }
  });

  test("spec 12 AC-02: /analyze (solo diagnóstico) redirige a /moves en el servidor", async ({ request }) => {
    const response = await request.get("/analyze", { maxRedirects: 0 });
    expect([307, 308]).toContain(response.status());
    expect(new URL(response.headers().location ?? "", "http://localhost").pathname).toBe("/moves");
  });

  test("cabeceras de seguridad y CSP estricta con nonce", async ({ request }) => {
    const response = await request.get("/login");
    const h = response.headers();
    expect(h["x-content-type-options"]).toBe("nosniff");
    expect(h["referrer-policy"]).toBe("no-referrer");
    expect(h["permissions-policy"]).toContain("camera=()");
    expect(h["x-frame-options"]).toBe("DENY");
    const csp = h["content-security-policy"] ?? "";
    expect(csp).toMatch(/script-src 'self' 'nonce-[^']+'/);
    expect(csp).not.toMatch(/unsafe-inline|unsafe-eval/);
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("connect-src 'self'");
    expect(csp).toContain("img-src 'self' blob:");
    expect(h["x-powered-by"]).toBeUndefined();
  });

  test("sin source maps públicos", async ({ page, request }) => {
    const scripts: string[] = [];
    page.on("response", (r) => {
      if (r.url().endsWith(".js")) scripts.push(r.url());
    });
    await page.goto("/login");
    await page.waitForLoadState("networkidle");
    expect(scripts.length).toBeGreaterThan(0);
    for (const url of scripts.slice(0, 5)) {
      expect((await request.get(`${url}.map`)).status(), `${url}.map`).toBe(404);
      const body = await (await request.get(url)).text();
      expect(body).not.toMatch(/sourceMappingURL=/);
    }
  });

  test("la app funciona bajo la CSP: sin violaciones y el login hidrata", async ({ page }) => {
    const violations: string[] = [];
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("pageerror", (e) => violations.push(e.message));
    await page.goto("/login");
    await page.getByRole("button", { name: "Entrar" }).click(); // solo funciona si React hidrató
    await expect(alertOf(page)).toBeVisible();
    expect(violations).toEqual([]);
  });

  test("login: la foto responde 200 del mismo origen y la fuente se sirve de 'self' (spec 14a)", async ({ page, baseURL }) => {
    const external: string[] = [];
    const violations: string[] = [];
    const origin = new URL(baseURL ?? "http://localhost:3001").origin;
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    const hero = page.waitForResponse((r) => r.url().endsWith("/images/login-hero-full.webp"));
    await page.goto("/login");
    expect((await hero).status()).toBe(200);
    await page.evaluate(() => document.fonts.ready);
    expect(await page.evaluate(() => [...document.fonts].some((f) => f.family.includes("Plus Jakarta Sans") && f.status === "loaded"))).toBe(true);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("assets visuales: todos los ficheros de public/images responden 200 del mismo origen (spec 14b)", async ({ request, baseURL }) => {
    const urls = publicImageUrls();
    expect(urls.length).toBeGreaterThan(30); // 14m: tras retirar los renders sin uso quedan 35 ficheros (antes > 40)
    for (const url of urls) {
      const response = await request.get(url);
      expect(response.status(), url).toBe(200);
      expect(new URL(response.url()).origin).toBe(new URL(baseURL ?? "http://localhost:3001").origin);
      expect(response.headers()["content-type"], url).toMatch(/^image\/(webp|png|svg\+xml)/);
    }
  });

  test("identidad: iconos de app y marca responden 200 del mismo origen y la cabecera los carga sin violaciones CSP (spec 14b-bis)", async ({ page, request, baseURL }) => {
    const violations: string[] = [];
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    const mark = page.waitForResponse((r) => r.url().endsWith("/images/brand/moveeasy-mark.svg"));
    await page.goto("/login");
    const response = await mark;
    expect(response.status()).toBe(200);
    expect(new URL(response.url()).origin).toBe(new URL(baseURL ?? "http://localhost:3001").origin);
    for (const url of ["/favicon.ico", "/icon.png", "/apple-icon.png"]) expect((await request.get(url)).status(), url).toBe(200);
    expect(violations).toEqual([]);
  });

  test("Registro y Cuenta bajo la CSP: /register no amplía la CSP del resto y /account se pinta sin style inline (API simulada, spec 14c)", async ({ page, request }) => {
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    // /register (cerrado simulado, sin Turnstile externo) y /account (sesión simulada)
    const registrationOpen = false;
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/config/public")) return json(route, { registration: { open: registrationOpen, captcha: null } });
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, []);
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    // La CSP de /register es la única relajada (Turnstile); /account y /login conservan la estricta
    const cspOf = async (path: string) => (await request.get(path)).headers()["content-security-policy"] ?? "";
    const strict = await cspOf("/login");
    expect(await cspOf("/account")).toMatch(/script-src 'self' 'nonce-/);
    expect(await cspOf("/account")).not.toMatch(/challenges\.cloudflare\.com/);
    expect(strict).not.toMatch(/challenges\.cloudflare\.com/);
    await page.setViewportSize({ width: 360, height: 800 });
    await page.goto("/register");
    await expect(page.getByRole("heading", { level: 1, name: "Crear cuenta" })).toBeVisible();
    await expect(page.getByText("El registro está cerrado por ahora.")).toBeVisible();
    await page.goto("/account");
    await expect(page.getByRole("heading", { level: 1, name: "Cuenta" })).toBeVisible();
    await expect(page.getByRole("progressbar", { name: "Análisis usados hoy" })).toBeVisible();
    expect(await page.locator("main [style]").count()).toBe(0);
    await page.waitForTimeout(500);
    expect(violations).toEqual([]);
  });

  test("Primera vez bajo la CSP: Inicio sin mudanzas, Mis mudanzas vacío y Habitaciones vacío con los renders de 'self' y sin style inline (API simulada, spec 14n)", async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 0, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, []);
      if (pathname.endsWith(`/api/v1/moves/${id}`)) return json(route, { id, name: "Piso nuevo", move_date: null, rooms: [], total_volume_m3: "0.00", pending_review: 0 });
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const rendersFailed: string[] = [];
    const origin = new URL(process.env.E2E_PRO_URL ?? "http://localhost:3001").origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    page.on("response", (r) => {
      if (r.url().includes("/images/renders/") && r.status() !== 200) rendersFailed.push(`${r.status()} ${r.url()}`);
    });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 2, name: "Empieza tu mudanza" })).toBeVisible();
    await expect(page.getByRole("list", { name: "Tu mudanza en 5 pasos" }).getByRole("listitem")).toHaveCount(5);
    await page.goto("/moves");
    await expect(page.getByText("Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.")).toBeVisible();
    await page.goto(`/moves/${id}/rooms`);
    await expect(page.getByText("Esta mudanza aún no tiene habitaciones. Añade la primera.")).toBeVisible();
    // los renders decorativos salen del mismo origen (fondos CSS) y ningún elemento lleva style=""
    const arts = await page.evaluate(() => Array.from(document.querySelectorAll("[class*='-art']")).map((e) => getComputedStyle(e).backgroundImage));
    expect(arts.some((bg) => bg.includes("/images/renders/"))).toBe(true);
    expect(await page.locator("main [style]").count()).toBe(0);
    await page.waitForTimeout(500);
    expect(rendersFailed).toEqual([]);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("shell autenticado (barra lateral, navegación inferior, chip y lanzador) bajo la CSP, con la API simulada (spec 14d)", async ({ page }) => {
    // Pro no deja registrar usuarios de prueba: se simula la API para ver el shell real bajo la CSP estricta
    const id = "11111111-1111-4111-8111-111111111111";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, [{ id, name: "Piso Madrid", move_date: null, created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" }]);
      if (pathname.endsWith(`/api/v1/moves/${id}`)) return json(route, { id, name: "Piso Madrid", move_date: null, rooms: [{ id: "r1", name: "Salón", item_count: 2 }], total_volume_m3: "1.00", pending_review: 2 });
      // «aún no existe» (404 esperado) del presupuesto guardado y del planificador: el flujo los trata como pendientes
      if (pathname.endsWith("/budget/inputs")) return json(route, { error: { code: "BUDGET_INPUTS_NOT_FOUND", message: "x" } }, 404);
      if (pathname.endsWith("/planner") || pathname.endsWith("/planner/progress")) return json(route, { error: { code: "PLANNER_NOT_FOUND", message: "x" } }, 404);
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const origin = new URL(page.url() === "about:blank" ? (process.env.E2E_PRO_URL ?? "http://localhost:3001") : page.url()).origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/");
    await expect(page.getByRole("navigation", { name: "Pasos en la barra lateral" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Cuenta: ana@example.com" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Abrir asistente" })).toBeVisible();
    // el logotipo, el símbolo y el avatar del asistente son fondos CSS servidos desde 'self'
    const backgrounds = await page.evaluate(() =>
      [".brand-logo-dark", ".assistant-avatar"].map((sel) => getComputedStyle(document.querySelector(sel)!).backgroundImage),
    );
    for (const background of backgrounds) expect(background).toContain("/images/");
    expect(backgrounds[1]).toContain("/images/brand/assistant-icon.svg"); // icono nuevo del asistente (spec 14l)
    // Inicio (spec 14e): las ilustraciones del hero y de la siguiente acción son fondos CSS de 'self'
    await expect(page.getByRole("region", { name: "Revisa los objetos pendientes" })).toBeVisible();
    const art = await page.evaluate(() => [".hero-art", ".next-art"].map((sel) => getComputedStyle(document.querySelector(sel)!).backgroundImage));
    expect(art[0]).toContain("/images/brand/hero-move.webp");
    expect(art[1]).toContain("/images/brand/next-action.webp");
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.getByRole("navigation", { name: "Secciones" })).toBeVisible();
    await page.waitForTimeout(500);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("Mis mudanzas bajo la CSP: la imagen y los iconos salen de 'self' y la lista se pinta (API simulada, spec 14f)", async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, [{ id, name: "Piso Madrid", move_date: "2026-12-01", created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" }]);
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const origin = new URL(process.env.E2E_PRO_URL ?? "http://localhost:3001").origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/moves");
    await expect(page.getByRole("link", { name: "Abrir Piso Madrid" })).toBeVisible();
    const art = await page.evaluate(() => getComputedStyle(document.querySelector(".boxes-art")!).backgroundImage);
    expect(art).toContain("/images/renders/boxes-pile.webp");
    await page.waitForTimeout(500);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("Datos de la mudanza bajo la CSP: la imagen y los iconos salen de 'self' y el formulario se pinta (API simulada, spec 14g)", async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    const place = { municipality: null, floor: null, elevator: null };
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, [{ id, name: "Piso Madrid", move_date: null, created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" }]);
      if (pathname.endsWith(`/api/v1/moves/${id}`)) return json(route, { id, name: "Piso Madrid", move_date: null, rooms: [], total_volume_m3: "0", pending_review: 0 });
      if (pathname.endsWith(`/api/v1/moves/${id}/profile`)) return json(route, { move_id: id, move_date: null, origin: place, destination: place, municipality_changed: null, moving_mode: null, effective_moving_mode: null, chosen_scenario: null, updated_at: null });
      if (pathname.endsWith("/budget/inputs")) return json(route, { error: { code: "BUDGET_INPUTS_NOT_FOUND", message: "x" } }, 404);
      if (pathname.endsWith("/planner")) return json(route, { error: { code: "PLANNER_NOT_FOUND", message: "x" } }, 404);
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const origin = new URL(process.env.E2E_PRO_URL ?? "http://localhost:3001").origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(`/moves/${id}/details`);
    await expect(page.getByRole("group", { name: "Origen", exact: true })).toBeVisible();
    const art = await page.evaluate(() => getComputedStyle(document.querySelector(".house-art")!).backgroundImage);
    expect(art).toContain("/images/renders/house-pin.webp");
    await page.waitForTimeout(500);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("Habitaciones y Habitación bajo la CSP: ilustraciones e iconos salen de 'self' y las pestañas se pintan (API simulada, spec 14h)", async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const r1 = "22222222-2222-4222-8222-222222222222";
    const r2 = "33333333-3333-4333-8333-333333333333";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    const card = (rid: string, name: string, room_type: string) => ({ id: rid, move_id: id, name, room_type, position: 0, created_at: "2026-10-04T10:00:00Z", updated_at: "2026-10-04T10:00:00Z", item_count: 0, total_volume_m3: "0", pending_review: 0 });
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, [{ id, name: "Piso Madrid", move_date: null, created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" }]);
      if (pathname.endsWith(`/api/v1/moves/${id}`)) return json(route, { id, name: "Piso Madrid", move_date: null, rooms: [card(r1, "Salón", "salon"), card(r2, "Terraza", "terraza")], total_volume_m3: "0", pending_review: 0 });
      if (pathname.endsWith(`/api/v1/rooms/${r1}`)) return json(route, { ...card(r1, "Salón", "salon"), catalog_version: "2.0.0", groups: [], totals: { item_count: 0, total_volume_m3: "0", pending_review: 0, provisional_volume_m3: "0" } });
      if (pathname.endsWith("/catalog")) return json(route, { catalog_version: "2.0.0", content_hash: "h", items: [] });
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const origin = new URL(process.env.E2E_PRO_URL ?? "http://localhost:3001").origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(`/moves/${id}/rooms`);
    await expect(page.getByRole("link", { name: "Salón", exact: true })).toBeVisible();
    const arts = await page.evaluate(() => [...document.querySelectorAll("[class*='room-art-']")].map((e) => getComputedStyle(e).backgroundImage));
    expect(arts.join(" ")).toContain("/images/renders/room-living.webp");
    expect(arts.join(" ")).toContain("/images/renders/box-stack.webp");
    await page.goto(`/moves/${id}/rooms/${r1}?tab=analyze`);
    await expect(page.getByRole("heading", { level: 1, name: "Salón" })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "Analizar fotos" })).toBeVisible();
    await page.waitForTimeout(500);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("Cajas y materiales bajo la CSP: ilustraciones e iconos salen de 'self' y la <meter> y las tarjetas se pintan (API simulada, spec 14i)", async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const room = "22222222-2222-4222-8222-222222222222";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    const sizes = { pequena: 0, mediana: 1, grande: 0 };
    const plan = {
      content_level: "normal", rules_version: "1.1.0", catalog_version: "2.0.0", boxes_to_buy: sizes, boxes_planned: sizes, fragile_boxes: 0,
      materials: [{ material: "cinta_adhesiva", quantity: 1, unit: "rollo" }, { material: "papel_embalar", quantity: 2, unit: "kg" }],
      furniture_volume_m3: "0", boxed_volume_m3: "0.05", total_volume_m3: "0.05", provisional: { count: 0, volume_m3: "0" },
      rooms: [{
        room_id: room, name: "Salón", room_type: "salon", boxes_by_size: sizes, fragile_boxes: 0, content_volume_m3: "0.05", furniture_volume_m3: "0", provisional: { count: 0, volume_m3: "0" },
        boxes: [{ id: `${room}-mediana-1`, room_id: room, size: "mediana", fragile: false, fill_percent: "82.0", used_volume_m3: "0.04", capacity_m3: "0.05", has_provisional: false, fragile_items: [], contents: [] }],
        outside_boxes: [], estimated_content: [],
      }],
      omitted_rooms: [], warnings: [],
    };
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, [{ id, name: "Piso Madrid", move_date: null, created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" }]);
      if (pathname.endsWith(`/api/v1/moves/${id}`)) return json(route, { id, name: "Piso Madrid", move_date: null, rooms: [], total_volume_m3: "0", pending_review: 0 });
      if (pathname.endsWith("/packing-plan")) return json(route, plan);
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const origin = new URL(process.env.E2E_PRO_URL ?? "http://localhost:3001").origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(`/moves/${id}/packing`);
    await expect(page.getByRole("heading", { level: 1, name: "Plan de cajas" })).toBeVisible();
    await expect(page.getByRole("meter", { name: /Llenado de Mediana n\.º 1/ })).toBeVisible();
    const tape = await page.locator("img[src$='packing-tape.webp']").evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0);
    expect(tape).toBe(true);
    await page.waitForTimeout(500);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("Presupuesto bajo la CSP: la ilustración de la ruta y los iconos salen de 'self' y las tarjetas de escenario se pintan (API simulada, spec 14j)", async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    const madrid = { ine_code: "28079", name: "Madrid", province_name: "Madrid", autonomous_community: "Comunidad de Madrid" };
    const place = { municipality: madrid, floor: 3, elevator: "no" };
    const scenario = (sid: string) => ({
      id: sid, available: true, reason: null, total: { min: 90000, typical: 99000, max: 120000 },
      breakdown: [{ key: "base", label: "Transporte", typical: 50000, min: 45000, max: 60000 }],
      assumptions: [{ key: "a", text: "No incluye seguro adicional." }], main_driver: "base", rounding_note: false,
    });
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, [{ id, name: "Piso Madrid", move_date: null, created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" }]);
      if (pathname.endsWith(`/api/v1/moves/${id}`)) return json(route, { id, name: "Piso Madrid", move_date: null, rooms: [], total_volume_m3: "0", pending_review: 0 });
      if (pathname.endsWith("/profile")) return json(route, { move_id: id, move_date: null, origin: place, destination: place, municipality_changed: false, moving_mode: null, effective_moving_mode: null, chosen_scenario: "diy", updated_at: "2026-10-01T10:00:00Z" });
      if (pathname.endsWith("/budget/inputs")) return json(route, { origin_municipality: "28079", destination_municipality: "28079", origin: madrid, destination: madrid, origin_floor: 3, destination_floor: 3, origin_elevator: "no", destination_elevator: "no", distance_km_override: null, needs_disassembly_assembly: false, diy_helpers: 0, diy_helpers_paid: false, created_at: "2026-10-01T10:00:00Z", updated_at: "2026-10-01T10:00:00Z" });
      if (pathname.endsWith("/budget")) {
        return json(route, {
          tariff_version: 1, tariff_collected_from: "2026-09-01", tariff_collected_to: "2026-09-20", stale: false,
          context: { volume_m3: { min: "18.00", typical: "20.00", max: "22.00" }, quantities: {}, fragile_boxes: 0, distance: { km_used: 10, source: "estimated", band: "b100" }, price_zone: "28" },
          scenarios: [scenario("company_full"), scenario("company_transport"), scenario("diy")], warnings: [], unpriced_materials: [],
          disclaimer: "Estimación orientativa y no vinculante.", geo_attribution: null,
        });
      }
      if (pathname.endsWith("/planner")) return json(route, { error: { code: "PLANNER_NOT_FOUND", message: "x" } }, 404);
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const origin = new URL(process.env.E2E_PRO_URL ?? "http://localhost:3001").origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(`/moves/${id}/budget`);
    await expect(page.getByRole("heading", { level: 2, name: "Resultado del presupuesto" })).toBeVisible();
    await expect(page.getByText("Elegido", { exact: true })).toBeVisible();
    const route = await page.locator("img[src$='route.svg']").evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0);
    expect(route).toBe(true);
    await page.waitForTimeout(500);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("Planificador bajo la CSP: la barra de progreso, los iconos y las tarjetas se pintan sin style inline (API simulada, spec 14k)", async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    const madrid = { ine_code: "28079", name: "Madrid", province_name: "Madrid", autonomous_community: "Comunidad de Madrid" };
    const place = { municipality: madrid, floor: 3, elevator: "no" };
    const today = new Date();
    const iso = (days: number) => new Date(today.getTime() + days * 86400000).toISOString().slice(0, 10);
    const item = (n: number, over: Record<string, unknown> = {}) => ({
      id: `00000000-0000-4000-8000-00000000000${n}`, template_id: null, title: `Tarea ${n}`, description: "", phase: "1_month", due_date: iso(20),
      status: "pending", priority: "normal", category: null, is_custom: false, compressed: false, due_date_overridden: false, note: "",
      guide_topic: null, assistant_prompt: null, app_link: null, completed_at: null, sort_order: n, urgency: "upcoming", ...over,
    });
    const items = [item(1, { status: "done" }), item(2), item(3, { urgency: "overdue", due_date: iso(-2), phase: "2_months" })];
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, [{ id, name: "Piso Madrid", move_date: iso(30), created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" }]);
      if (pathname.endsWith(`/api/v1/moves/${id}`)) return json(route, { id, name: "Piso Madrid", move_date: iso(30), rooms: [], total_volume_m3: "0", pending_review: 0 });
      if (pathname.endsWith("/profile")) return json(route, { move_id: id, move_date: iso(30), origin: place, destination: place, municipality_changed: false, moving_mode: null, effective_moving_mode: null, chosen_scenario: null, updated_at: "2026-10-01T10:00:00Z" });
      if (pathname.endsWith("/budget/inputs")) return json(route, { error: { code: "BUDGET_INPUTS_NOT_FOUND", message: "x" } }, 404);
      if (pathname.endsWith("/planner/items")) return json(route, items);
      if (pathname.endsWith("/planner")) {
        return json(route, {
          move_id: id, move_date: iso(30), version: 1, catalog_version: 1, created_at: "2026-10-01T10:00:00Z", updated_at: "2026-10-01T10:00:00Z",
          profile: { moving_mode: "unknown", housing_origin: "unknown", elevator_origin: "unknown", elevator_destination: "unknown", change_municipality: false, has_pets: false, has_school_children: false, needs_storage: false },
        });
      }
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const origin = new URL(process.env.E2E_PRO_URL ?? "http://localhost:3001").origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(`/moves/${id}/planner`);
    await expect(page.getByRole("progressbar", { name: "Progreso del planificador" })).toBeVisible();
    await expect(page.getByRole("region", { name: /^Vencidas/ })).toBeVisible();
    expect(await page.locator("main [style]").count()).toBe(0);
    await page.waitForTimeout(500);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("Diálogos y estados globales bajo la CSP: plantilla común, 404 y estado de error, sin violaciones (API simulada, spec 14m)", async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const json = (route: import("@playwright/test").Route, body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    const move = { id, name: "Piso Madrid", move_date: null, created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" };
    await page.route("**/api/v1/**", (route) => {
      const { pathname } = new URL(route.request().url());
      if (pathname.endsWith("/auth/refresh")) return json(route, { access_token: "t", token_type: "bearer", expires_in: 900 });
      if (pathname.endsWith("/users/me")) return json(route, { id: "u1", email: "ana@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" } });
      if (pathname.endsWith("/api/v1/moves")) return json(route, [move]);
      return json(route, { error: { code: "NOT_FOUND", message: "x" } }, 404);
    });
    const violations: string[] = [];
    const external: string[] = [];
    const origin = new URL(process.env.E2E_PRO_URL ?? "http://localhost:3001").origin;
    page.on("console", (m) => {
      if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text());
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(origin) && !r.url().startsWith("blob:")) external.push(r.url());
    });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/moves");
    await page.getByRole("button", { name: "Borrar la mudanza Piso Madrid" }).click();
    const dialog = page.getByRole("dialog", { name: /Borrar/ });
    await expect(dialog.getByRole("button", { name: "Cancelar" })).toBeFocused();
    await expect(dialog.getByRole("button", { name: "Cerrar", exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await page.goto("/una-ruta-que-no-existe");
    await expect(page.getByRole("heading", { level: 1, name: "Página no encontrada" })).toBeVisible();
    await page.goto(`/moves/${id}/rooms`);
    await expect(page.getByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeVisible();
    expect(await page.locator("main [style]").count()).toBe(0);
    await page.waitForTimeout(500);
    expect(external).toEqual([]);
    expect(violations).toEqual([]);
  });

  test("login y cookie de refresh en pro (Secure, HttpOnly, Lax, Path)", async ({ page, context, request }) => {
    const email = `pro-${Date.now().toString(36)}@example.com`;
    const password = "una-contraseña-larga-123";
    expect((await request.post("/api/v1/auth/register", { data: { email, password } })).status()).toBe(201);
    await page.goto("/login");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Contraseña").fill(password);
    await page.getByRole("button", { name: "Entrar" }).click();
    await expect(page.getByRole("heading", { name: "Inicio" })).toBeVisible();
    const cookie = (await context.cookies()).find((c) => c.name === "refresh_token");
    expect(cookie).toMatchObject({ httpOnly: true, secure: true, sameSite: "Lax", path: "/api/v1/auth" });
    expect(await page.evaluate(() => ({ l: { ...localStorage }, s: { ...sessionStorage }, c: document.cookie }))).toEqual({
      l: {},
      s: {},
      c: "",
    });
  });
});
