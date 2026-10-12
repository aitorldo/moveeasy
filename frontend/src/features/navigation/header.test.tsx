import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "@/components/app-shell";
import { AppProvider } from "@/features/auth/session-context";
import { NavigationGuardProvider } from "@/features/navigation/navigation-guard";
import { createApp } from "@/lib/app";
import { LAST_MOVE_KEY } from "@/lib/navigation/last-move";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import { seriousViolations } from "@/test/axe";
import { apps, errorBody, loggedIn, nav, resetNav } from "@/test/helpers";
import { ORIGIN, server } from "@/test/server";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
const FOREIGN = "44444444-4444-4444-8444-444444444444";
const ROOM = "55555555-5555-4555-8555-555555555555";
const MOVES = [
  { id: A, name: "Piso Madrid", move_date: null },
  { id: B, name: "Trastero", move_date: null },
];

const listMoves = (moves: unknown[] = MOVES) =>
  server.use(http.get(`${ORIGIN}/api/v1/moves`, () => HttpResponse.json(moves)));

function mount() {
  const app = createApp();
  apps.push(app);
  const view = render(
    <AppProvider app={app}>
      <NavigationGuardProvider>
        <AppShell>
          <h1>Contenido</h1>
        </AppShell>
      </NavigationGuardProvider>
    </AppProvider>,
  );
  return { app, ...view };
}

beforeEach(() => {
  resetNav();
  localStorage.clear();
  loggedIn();
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
  vi.restoreAllMocks();
});

/** Texto de una miga sin el separador decorativo (aria-hidden) */
const crumbText = (item: HTMLElement) => (item.textContent ?? "").replace(/^›/, "");

const selector = () => screen.findByRole("button", { name: /Mudanza activa|Elegir mudanza/ });

describe("Cabecera: contenido (R5.1, R5.2)", () => {
  it("R5.1: logo, selector, Cuenta y Cerrar sesión; sin enlaces Inicio/Mudanzas/Analizar/Cajas", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    await selector();
    const header = screen.getByRole("banner");
    expect(within(header).getByRole("link", { name: "MoveEasy" })).toHaveAttribute("href", "/");
    expect(within(header).getByRole("link", { name: "Cuenta" })).toHaveAttribute("href", "/account");
    expect(within(header).getByRole("button", { name: "Cerrar sesión" })).toBeInTheDocument();
    for (const gone of ["Inicio", "Mudanzas", "Analizar habitación", "Cajas y materiales"]) {
      expect(within(header).queryByRole("link", { name: gone })).toBeNull();
    }
  });

  it("el enlace «Diagnóstico» solo aparece con el flag de diagnóstico (spec 04; no se pierde con la cabecera nueva)", async () => {
    listMoves();
    mount();
    await screen.findByRole("link", { name: "Cuenta" });
    expect(screen.queryByRole("link", { name: "Diagnóstico" })).toBeNull();
    apps.splice(0).forEach((a) => a.session.dispose());
    cleanup();
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "true");
    mount();
    expect(await screen.findByRole("link", { name: "Diagnóstico" })).toHaveAttribute("href", "/diagnostics");
    vi.unstubAllEnvs();
  });

  it("R5.2: sin mudanzas el selector es el enlace «Crear mi primera mudanza»", async () => {
    listMoves([]);
    mount();
    const link = await screen.findByRole("link", { name: "Crear mi primera mudanza" });
    expect(link).toHaveAttribute("href", "/moves");
    expect(screen.queryByRole("button", { name: /Mudanza activa|Elegir mudanza/ })).toBeNull();
  });

  it("R5.2: al crearse la primera mudanza (sin cambiar de ruta) el selector pasa de «Crear…» a «Elegir mudanza»", async () => {
    listMoves([]);
    nav.pathname = "/moves";
    mount();
    await screen.findByRole("link", { name: "Crear mi primera mudanza" });
    listMoves();
    act(() => notifyMovesChanged());
    expect(await selector()).toHaveAccessibleName("Elegir mudanza");
    expect(screen.queryByRole("link", { name: "Crear mi primera mudanza" })).toBeNull();
  });

  it("en el login (anónimo) no hay selector, Cuenta ni petición de mudanzas", async () => {
    nav.pathname = "/login";
    server.use(http.post(`${ORIGIN}/api/v1/auth/refresh`, () => HttpResponse.json(errorBody("INVALID_REFRESH_TOKEN"), { status: 401 })));
    mount();
    expect(await screen.findByRole("link", { name: "MoveEasy" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Cuenta" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Elegir mudanza|Mudanza activa/ })).toBeNull();
  });
});

describe("Cabecera: mudanza activa (R5.3, R5.4, R5.5, R5.8)", () => {
  it("R5.3: dentro de /moves/[id]/* muestra la de la URL y la guarda como última abierta", async () => {
    listMoves();
    nav.pathname = `/moves/${B}/budget`;
    mount();
    expect(await selector()).toHaveAccessibleName("Mudanza activa: Trastero");
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBe(B);
  });

  it("R5.4: fuera de una mudanza muestra la última abierta si existe y es mía", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    listMoves();
    nav.pathname = "/account";
    mount();
    expect(await selector()).toHaveAccessibleName("Mudanza activa: Piso Madrid");
  });

  it("AC-05/R5.5: un lastMoveId de otro usuario o inexistente se descarta sin error visible", async () => {
    localStorage.setItem(LAST_MOVE_KEY, FOREIGN);
    listMoves();
    nav.pathname = "/";
    mount();
    expect(await selector()).toHaveAccessibleName("Elegir mudanza");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull();
  });

  it("AC-06/R5.9/CL9: si la URL apunta a una mudanza ajena o borrada, el selector queda sin activa y no se guarda", async () => {
    listMoves();
    nav.pathname = `/moves/${FOREIGN}/planner`;
    mount();
    expect(await selector()).toHaveAccessibleName("Elegir mudanza");
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull();
  });

  it("R5.10: un error de red al cargar las mudanzas NO borra lo guardado ni rompe la cabecera", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    server.use(http.get(`${ORIGIN}/api/v1/moves`, () => HttpResponse.error()));
    nav.pathname = "/";
    mount();
    expect(await screen.findByRole("link", { name: "Cuenta" })).toBeInTheDocument();
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBe(A);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("localStorage no disponible: la cabecera funciona con la mudanza de la URL", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("QuotaExceededError");
    });
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    expect(await selector()).toHaveAccessibleName("Mudanza activa: Piso Madrid");
  });

  it("R5.8: el desplegable lista mis mudanzas, «Ver todas» y «Nueva mudanza»; Escape lo cierra y devuelve el foco", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    const user = userEvent.setup();
    const button = await selector();
    expect(button).toHaveAttribute("aria-expanded", "false");
    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const list = screen.getByRole("list", { name: "Tus mudanzas" });
    const links = within(list).getAllByRole("link");
    expect(links.map((l) => l.textContent)).toEqual(["Piso Madrid", "Trastero", "Ver todas las mudanzas", "Nueva mudanza"]);
    expect(links[1]).toHaveAttribute("href", `/moves/${B}`);
    expect(within(list).getByRole("link", { name: "Piso Madrid" })).toHaveAttribute("aria-current", "true");
    await user.keyboard("{Escape}");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveFocus();
  });

  it("R5.8: el desplegable se cierra al elegir un destino y se alcanza solo con teclado", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    const user = userEvent.setup();
    const button = await selector();
    button.focus();
    await user.keyboard("{Enter}");
    await user.tab();
    expect(screen.getByRole("link", { name: "Piso Madrid" })).toHaveFocus();
    await user.click(screen.getByRole("link", { name: "Trastero" }));
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  it("A03: el nombre de una mudanza con HTML se muestra como texto", async () => {
    listMoves([{ id: A, name: "<img src=x onerror=alert(1)>", move_date: null }]);
    nav.pathname = `/moves/${A}`;
    const { container } = mount();
    await selector();
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByRole("button", { name: /Mudanza activa/ })).toHaveTextContent("<img src=x onerror=alert(1)>");
  });

  it("CL10: un nombre largo se trunca con elipsis y se ofrece completo en el tooltip", async () => {
    const long = "Mudanza ".repeat(30).trim();
    listMoves([{ id: A, name: long, move_date: null }]);
    nav.pathname = `/moves/${A}`;
    mount();
    const button = await selector();
    const label = within(button).getByText(long);
    expect(label).toHaveClass("truncate");
    expect(button).toHaveAttribute("title", long);
  });
});

describe("Cabecera: sesión (R5.10, AC-07, A07)", () => {
  it("AC-07: cerrar sesión borra lastMoveId", async () => {
    server.use(http.post(`${ORIGIN}/api/v1/auth/logout`, () => new HttpResponse(null, { status: 204 })));
    localStorage.setItem(LAST_MOVE_KEY, A);
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    await selector();
    await userEvent.click(screen.getByRole("button", { name: "Cerrar sesión" }));
    await waitFor(() => expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull());
  });

  it("AC-07/A07: la sesión que se pierde por otra vía (caducidad, otra pestaña, cuenta borrada) también lo borra", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    const { app } = mount();
    await selector();
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBe(A);
    act(() => app.session.endSession());
    await waitFor(() => expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull());
    expect(screen.queryByRole("button", { name: /Mudanza activa/ })).toBeNull();
  });
});

describe("Cabecera: migas (R5.6, R10.4)", () => {
  it("R10.4: <nav aria-label='Migas de pan'> con aria-current='page' solo en la última", async () => {
    listMoves();
    nav.pathname = `/moves/${A}/budget`;
    mount();
    await selector();
    const crumbs = await screen.findByRole("navigation", { name: "Migas de pan" });
    const items = within(crumbs).getAllByRole("listitem");
    expect(items.map(crumbText)).toEqual(["Mudanzas", "Piso Madrid", "Presupuesto"]);
    expect(within(items[0]!).getByRole("link", { name: "Mudanzas" })).toHaveAttribute("href", "/moves");
    expect(within(items[1]!).getByRole("link", { name: "Piso Madrid" })).toHaveAttribute("href", `/moves/${A}`);
    expect(within(items[2]!).queryByRole("link")).toBeNull();
    expect(items[2]).toHaveAttribute("aria-current", "page");
    expect(items[0]).not.toHaveAttribute("aria-current");
  });

  it("R5.6: en una habitación incluye su nombre, leído de la API", async () => {
    listMoves();
    server.use(http.get(`${ORIGIN}/api/v1/rooms/${ROOM}`, () => HttpResponse.json({ id: ROOM, name: "Salón", room_type: "salon", items: [] })));
    nav.pathname = `/moves/${A}/rooms/${ROOM}`;
    mount();
    const crumbs = await screen.findByRole("navigation", { name: "Migas de pan" });
    await waitFor(() =>
      expect(within(crumbs).getAllByRole("listitem").map(crumbText)).toEqual(["Mudanzas", "Piso Madrid", "Habitaciones", "Salón"]),
    );
  });

  it("R5.6 móvil: la miga corta es «‹ {mudanza}» con objetivo táctil ≥ 44 px", async () => {
    listMoves();
    nav.pathname = `/moves/${A}/planner`;
    mount();
    const crumbs = await screen.findByRole("navigation", { name: "Migas de pan" });
    const short = await within(crumbs).findByRole("link", { name: /Volver a Piso Madrid/ });
    expect(short).toHaveTextContent(/‹\s*Piso Madrid/);
    expect(short).toHaveAttribute("href", `/moves/${A}`);
    expect(short).toHaveClass("min-h-11");
    expect(short.closest("div,span")?.className ?? "").toContain("md:hidden");
  });

  it("sin migas fuera de una mudanza (Inicio, Cuenta, lista)", async () => {
    listMoves();
    for (const path of ["/", "/account", "/moves"]) {
      nav.pathname = path;
      const { unmount } = mount();
      await screen.findByRole("link", { name: "Cuenta" });
      expect(screen.queryByRole("navigation", { name: "Migas de pan" })).toBeNull();
      unmount();
      apps.splice(0).forEach((a) => a.session.dispose());
    }
  });
});

describe("Cabecera: responsive y accesibilidad (spec 12 §9, §10)", () => {
  it("§9: en móvil Cuenta y Cerrar sesión van en un menú colapsable; el selector queda siempre fuera", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    const user = userEvent.setup();
    const menu = await screen.findByRole("button", { name: "Menú" });
    expect(menu).toHaveAttribute("aria-expanded", "false");
    expect(menu).toHaveClass("min-h-11", "min-w-11");
    const group = screen.getByRole("link", { name: "Cuenta" }).closest("[data-menu]") as HTMLElement;
    expect(group.className).toContain("hidden");
    expect(group.contains(screen.getByRole("button", { name: /Mudanza activa/ }))).toBe(false);
    await user.click(menu);
    expect(menu).toHaveAttribute("aria-expanded", "true");
    expect(group.className).not.toMatch(/(^|\s)hidden(\s|$)/);
    await user.keyboard("{Escape}");
    expect(menu).toHaveAttribute("aria-expanded", "false");
  });

  it("R9.1: los controles de la cabecera miden al menos 44×44 (clases min-h-11)", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    await selector();
    for (const el of [
      screen.getByRole("link", { name: "MoveEasy" }),
      screen.getByRole("link", { name: "Cuenta" }),
      screen.getByRole("button", { name: "Cerrar sesión" }),
      screen.getByRole("button", { name: /Mudanza activa/ }),
    ]) {
      expect(el).toHaveClass("min-h-11");
    }
  });

  it("AC-26 (parcial): sin violaciones críticas/serias de axe con migas y desplegable abierto", async () => {
    listMoves();
    nav.pathname = `/moves/${A}/rooms/${ROOM}`;
    server.use(http.get(`${ORIGIN}/api/v1/rooms/${ROOM}`, () => HttpResponse.json({ id: ROOM, name: "Salón", room_type: "salon", items: [] })));
    const { container } = mount();
    await userEvent.click(await selector());
    await screen.findByRole("list", { name: "Tus mudanzas" });
    expect(await seriousViolations(container)).toEqual([]);
  });
});
