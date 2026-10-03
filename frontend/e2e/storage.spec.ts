import { expect, test } from "@playwright/test";

import { newUserLoggedIn } from "./helpers";

test("CA-3: ni el access token ni datos de sesión en localStorage, sessionStorage, URL o document.cookie", async ({
  page,
  context,
}) => {
  const email = await newUserLoggedIn(page, "almacen");
  const seen: string[] = [];
  for (const route of ["/", "/analyze", "/packing", "/account", "/diagnostics"]) {
    await page.goto(route);
    await expect(page.getByRole("heading").first()).toBeVisible();
    const snapshot = await page.evaluate(() => ({
      local: { ...localStorage },
      session: { ...sessionStorage },
      cookie: document.cookie,
      url: location.href,
      indexedDb: ("databases" in indexedDB ? true : null) as boolean | null,
    }));
    expect(snapshot.local, route).toEqual({});
    expect(snapshot.session, route).toEqual({});
    expect(snapshot.cookie, route).toBe(""); // la cookie de refresh es HttpOnly: JS no la ve
    expect(snapshot.url, route).not.toMatch(/token|eyJ/);
    seen.push(snapshot.url);
  }
  // La cookie de refresh existe, pero HttpOnly y acotada al Path de /api/v1/auth
  const cookies = await context.cookies();
  const refresh = cookies.find((c) => c.name === "refresh_token");
  expect(refresh?.httpOnly).toBe(true);
  expect(refresh?.path).toBe("/api/v1/auth");
  expect(refresh?.sameSite).toBe("Lax");
  expect(cookies.map((c) => c.name)).toEqual(["refresh_token"]); // ninguna cookie más
  expect(seen.join()).not.toContain(email);
});

test("el access token no llega a las respuestas de navegación (HTML) ni a la URL", async ({ page }) => {
  await newUserLoggedIn(page, "html");
  const html = await (await page.request.get("/")).text();
  expect(html).not.toMatch(/eyJ[A-Za-z0-9_-]{10,}\./); // ningún JWT incrustado
});
