import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "@/components/app-shell";
import { AppProvider } from "@/features/auth/session-context";
import { NavigationGuardProvider, useUnsavedGuard } from "@/features/navigation/navigation-guard";
import { createApp } from "@/lib/app";
import { LAST_MOVE_KEY } from "@/lib/navigation/last-move";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import { seriousViolations } from "@/test/axe";
import { apps, errorBody, loggedIn, nav, resetNav } from "@/test/helpers";
import { completeProfile, ORIGIN, server } from "@/test/server";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
const FOREIGN = "44444444-4444-4444-8444-444444444444";
const ROOM = "55555555-5555-4555-8555-555555555555";
// B es la modificada más recientemente (R5.12): la mudanza por defecto cuando no hay última abierta
const MOVES = [
  { id: A, name: "Piso Madrid", move_date: "2026-12-01", created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" },
  { id: B, name: "Trastero", move_date: null, created_at: "2026-09-03T10:00:00Z", updated_at: "2026-10-01T10:00:00Z" },
];

// Datos del estado de los pasos (los pide el punto único de carga, no el desplegable)
let flowCalls: string[];
function flowEndpoints(id: string, rooms: { item_count: number }[] = [{ item_count: 3 }]) {
  server.use(
    http.get(`${ORIGIN}/api/v1/moves/${id}`, () => (flowCalls.push(`move:${id}`), HttpResponse.json({ id, name: "x", move_date: null, rooms, total_volume_m3: "1", pending_review: 0 }))),
    http.get(`${ORIGIN}/api/v1/moves/${id}/profile`, () => HttpResponse.json({ ...completeProfile(id), move_date: null })),
    http.get(`${ORIGIN}/api/v1/moves/${id}/budget/inputs`, () => (flowCalls.push(`inputs:${id}`), HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 }))),
    http.get(`${ORIGIN}/api/v1/moves/${id}/planner`, () => (flowCalls.push(`planner:${id}`), HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 }))),
  );
}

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
  flowCalls = [];
  flowEndpoints(A);
  flowEndpoints(B);
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
  vi.restoreAllMocks();
});

/** Texto de una miga sin el separador decorativo (aria-hidden) */
const crumbText = (item: HTMLElement) => (item.textContent ?? "").replace(/^›/, "");

const selector = () => screen.findByRole("button", { name: /Mudanza activa|Elegir mudanza/ });

describe("Cabecera: contenido (R5.1, R5.2)", () => {
  it("R5.1: logo, selector, Cuenta y Cerrar sesión; Inicio y Mis mudanzas en la barra lateral (spec 14d); sin «Analizar habitación»", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    await selector();
    const header = screen.getByRole("banner");
    expect(within(header).getByRole("link", { name: "MoveEasy" })).toHaveAttribute("href", "/");
    expect(within(header).getByRole("link", { name: "Cuenta" })).toHaveAttribute("href", "/account");
    expect(within(header).getByRole("button", { name: "Cerrar sesión" })).toBeInTheDocument();
    // Spec 14d: la cabecera es ahora también la barra lateral (≥ 1024 px) y aloja Inicio, Mis mudanzas y los
    // pasos; lo que sigue sin existir es el acceso suelto a «Analizar habitación»
    expect(within(header).getByRole("link", { name: "Inicio" })).toHaveAttribute("href", "/");
    expect(within(header).getByRole("link", { name: "Mis mudanzas" })).toHaveAttribute("href", "/moves");
    expect(within(header).queryByRole("link", { name: "Analizar habitación" })).toBeNull();
  });

  it("el enlace «Diagnóstico» solo aparece con el flag de diagnóstico (spec 04; no se pierde con la cabecera nueva)", async () => {
    // El contenedor de dev (docker-compose) fija el flag a «true»: el test debe partir de «sin flag».
    vi.stubEnv("NEXT_PUBLIC_ENABLE_DIAGNOSTICS", "");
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

  it("R5.2: al crearse la primera mudanza (sin cambiar de ruta) el selector pasa de «Crear…» a la mudanza por defecto", async () => {
    listMoves([]);
    nav.pathname = "/moves";
    mount();
    await screen.findByRole("link", { name: "Crear mi primera mudanza" });
    listMoves();
    act(() => notifyMovesChanged());
    expect(await selector()).toHaveAccessibleName("Mudanza activa: Trastero"); // la por defecto (R5.12)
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

  it("AC-05/R5.5: un lastMoveId de otro usuario o inexistente se descarta sin error visible y se aplica la por defecto (R5.12)", async () => {
    localStorage.setItem(LAST_MOVE_KEY, FOREIGN);
    listMoves();
    nav.pathname = "/";
    mount();
    expect(await selector()).toHaveAccessibleName("Mudanza activa: Trastero");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull();
  });

  it("AC-28/R5.12: sin última abierta, la activa es la modificada más recientemente y NO se guarda como última abierta", async () => {
    listMoves();
    nav.pathname = "/account";
    mount();
    expect(await selector()).toHaveAccessibleName("Mudanza activa: Trastero");
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull();
  });

  it("R5.4: la última abierta válida gana a la modificada más reciente", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    listMoves();
    nav.pathname = "/account";
    mount();
    expect(await selector()).toHaveAccessibleName("Mudanza activa: Piso Madrid");
  });

  it("CL13: si falla el listado hay error recuperable con «Reintentar»; no «Crear mi primera mudanza» ni tutorial", async () => {
    let fail = true;
    server.use(http.get(`${ORIGIN}/api/v1/moves`, () => (fail ? HttpResponse.error() : HttpResponse.json(MOVES))));
    nav.pathname = "/account";
    mount();
    const retry = await screen.findByRole("button", { name: "Reintentar mudanzas" });
    expect(screen.queryByRole("link", { name: "Crear mi primera mudanza" })).toBeNull();
    fail = false;
    await userEvent.click(retry);
    expect(await selector()).toHaveAccessibleName("Mudanza activa: Trastero");
    expect(screen.queryByRole("button", { name: "Reintentar mudanzas" })).toBeNull();
  });

  it("AC-06/R5.9/CL9: si la URL apunta a una mudanza ajena o borrada, el selector queda sin activa y no se guarda", async () => {
    listMoves();
    nav.pathname = `/moves/${FOREIGN}/planner`;
    for (const path of ["", "/budget/inputs", "/planner"]) {
      server.use(http.get(`${ORIGIN}/api/v1/moves/${FOREIGN}${path}`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    }
    mount();
    // la URL manda: no se sustituye por la mudanza por defecto (se muestra «Mudanza no encontrada» en la pantalla)
    expect(await selector()).toHaveAccessibleName("Elegir mudanza");
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull();
  });

  it("R5.10: un error de red al cargar las mudanzas NO borra lo guardado ni rompe la cabecera", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    server.use(http.get(`${ORIGIN}/api/v1/moves`, () => HttpResponse.error()));
    nav.pathname = "/";
    mount();
    expect(await screen.findByRole("link", { name: "Cuenta" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Reintentar mudanzas" })).toBeInTheDocument();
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

describe("Desplegable de la cabecera con acceso directo a los pasos (R5.13, R5.14; AC-29, AC-30, AC-31)", () => {
  const stepLinks = () => within(screen.getByRole("list", { name: "Pasos de la mudanza activa" })).getAllByRole("link");

  it("AC-29: desde Inicio/Cuenta lista los 5 pasos de la mudanza activa (por defecto) con enlace directo y estado en texto e icono", async () => {
    listMoves();
    nav.pathname = "/account";
    mount();
    const user = userEvent.setup();
    await user.click(await selector());
    await waitFor(() => expect(stepLinks()[1]).toHaveTextContent("Completado")); // estado cargado al abrir
    expect(stepLinks().map((l) => l.getAttribute("href"))).toEqual([
      `/moves/${B}/details`,
      `/moves/${B}/rooms`,
      `/moves/${B}/packing`,
      `/moves/${B}/budget`,
      `/moves/${B}/planner`,
    ]);
    const labels = stepLinks().map((l) => l.textContent ?? "");
    expect(labels[0]).toMatch(/Datos de la mudanza.*Pendiente/); // sin fecha, aún no están completos
    expect(labels[1]).toMatch(/Habitaciones.*Completado/);
    expect(labels[2]).toMatch(/Cajas y materiales.*Completado/);
    expect(labels[3]).toMatch(/Presupuesto.*Pendiente/);
    expect(labels[4]).toMatch(/Planificador.*Falta: fecha de mudanza/);
    for (const link of stepLinks()) expect(link.querySelector("[aria-hidden='true']")).not.toBeNull(); // icono decorativo
  });

  it("spec 13: «Datos de la mudanza» es el primer paso de la lista, antes de Habitaciones (5 pasos)", async () => {
    listMoves();
    nav.pathname = "/account";
    mount();
    await userEvent.click(await selector());
    await waitFor(() => expect(stepLinks()[1]).toHaveTextContent("Completado"));
    expect(stepLinks()).toHaveLength(5);
    expect(stepLinks()[0]).toHaveTextContent("Datos de la mudanza");
    expect(stepLinks()[0]).toHaveAttribute("href", `/moves/${B}/details`);
    expect(stepLinks()[1]).toHaveTextContent("Habitaciones");
  });

  it("D3: ningún paso está bloqueado aunque falten datos (todos son enlaces)", async () => {
    flowEndpoints(B, []);
    listMoves();
    nav.pathname = "/account";
    mount();
    await userEvent.click(await selector());
    await waitFor(() => expect(stepLinks()[2]).toHaveTextContent(/Falta/));
    expect(stepLinks()).toHaveLength(5);
    for (const link of stepLinks()) expect(link).not.toHaveAttribute("aria-disabled");
  });

  it("R5.14: dentro de una mudanza no hace peticiones propias: usa las del stepper (una vez cada una)", async () => {
    listMoves();
    nav.pathname = `/moves/${A}/budget`;
    mount();
    await userEvent.click(await selector());
    await waitFor(() => expect(stepLinks()[1]).toHaveTextContent("Completado"));
    expect(flowCalls.filter((c) => c.endsWith(A)).sort()).toEqual([`inputs:${A}`, `move:${A}`, `planner:${A}`]);
    expect(flowCalls.filter((c) => c.endsWith(B))).toEqual([]); // nunca las de otras mudanzas
  });

  it("R5.14 (spec 14d): fuera de una mudanza la barra lateral carga el estado de la activa sin abrir el desplegable, una vez y solo de ella", async () => {
    listMoves();
    nav.pathname = "/";
    mount();
    const button = await selector();
    await waitFor(() => expect(flowCalls.length).toBe(3));
    expect(flowCalls.every((c) => c.endsWith(B))).toBe(true);
    await userEvent.click(button); // abrir el desplegable reutiliza lo cargado: ninguna petición más
    await new Promise((r) => setTimeout(r, 40));
    expect(flowCalls.length).toBe(3);
  });

  it("el paso de la pantalla actual lleva aria-current='page'", async () => {
    listMoves();
    nav.pathname = `/moves/${A}/budget`;
    mount();
    await userEvent.click(await selector());
    const current = stepLinks().filter((l) => l.getAttribute("aria-current") === "page");
    expect(current).toHaveLength(1);
    expect(current[0]).toHaveTextContent("Presupuesto");
  });

  it("(b) otras mudanzas con nombre y fecha; elegir una lleva a /moves/{id} (paso recomendado)", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    mount();
    await userEvent.click(await selector());
    const others = within(screen.getByRole("list", { name: "Otras mudanzas" })).getAllByRole("link");
    expect(others).toHaveLength(1);
    expect(others[0]).toHaveTextContent("Trastero");
    expect(others[0]).toHaveTextContent("Sin fecha");
    expect(others[0]).toHaveAttribute("href", `/moves/${B}`);
    expect(others[0]).toHaveClass("min-h-11");
  });

  it("(c)(d) «Todas mis mudanzas» y «Nueva mudanza» apuntan a /moves", async () => {
    listMoves();
    nav.pathname = "/";
    mount();
    await userEvent.click(await selector());
    expect(screen.getByRole("link", { name: "Todas mis mudanzas" })).toHaveAttribute("href", "/moves");
    expect(screen.getByRole("link", { name: "Nueva mudanza" })).toHaveAttribute("href", "/moves");
  });

  it("AC-30: botón de disclosure (aria-expanded/aria-controls, sin role=menu); Enter y Espacio abren, Escape cierra y devuelve el foco", async () => {
    listMoves();
    nav.pathname = "/";
    mount();
    const user = userEvent.setup();
    const button = await selector();
    expect(button).toHaveAttribute("aria-expanded", "false");
    button.focus();
    await user.keyboard("{Enter}");
    expect(button).toHaveAttribute("aria-expanded", "true");
    const panel = document.getElementById(button.getAttribute("aria-controls") ?? "");
    expect(panel).not.toBeNull();
    expect(screen.queryByRole("menu")).toBeNull();
    await user.keyboard("{Escape}");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveFocus();
    await user.keyboard(" ");
    expect(button).toHaveAttribute("aria-expanded", "true");
  });

  it("AC-30: se alcanza solo con teclado (Tab entra en los pasos) y se cierra al elegir un destino", async () => {
    listMoves();
    nav.pathname = "/";
    mount();
    const user = userEvent.setup();
    const button = await selector();
    button.focus();
    await user.keyboard("{Enter}");
    await user.tab();
    expect(stepLinks()[0]).toHaveFocus();
    await user.click(screen.getByRole("link", { name: "Nueva mudanza" }));
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  it("AC-30/R9.2: en móvil el panel se ancla a los márgenes de la cabecera (no al botón) y no puede desbordar la pantalla", async () => {
    listMoves();
    nav.pathname = "/";
    mount();
    const button = await selector();
    await userEvent.click(button);
    const panel = document.getElementById(button.getAttribute("aria-controls") ?? "") as HTMLElement;
    expect(panel).toHaveClass("left-4", "right-4"); // móvil: de margen a margen
    expect(panel.className).toContain("md:w-80"); // escritorio: ancho fijo bajo el botón
    expect(panel.className).not.toMatch(/(^|\s)w-80(\s|$)/); // un ancho fijo sin prefijo desbordaría a 360 px
    expect(button.parentElement?.className).toContain("md:relative"); // el ancla relativa solo en escritorio
  });

  it("AC-30: objetivos ≥ 44 px (min-h-11) en el botón y en todos los enlaces del desplegable", async () => {
    listMoves();
    nav.pathname = "/";
    mount();
    const button = await selector();
    await userEvent.click(button);
    expect(button).toHaveClass("min-h-11");
    const panel = document.getElementById(button.getAttribute("aria-controls") ?? "") as HTMLElement;
    for (const link of within(panel).getAllByRole("link")) expect(link).toHaveClass("min-h-11");
  });

  it("AC-31: con cambios sin guardar, elegir otra mudanza o un paso pide confirmación (NavigationGuard)", async () => {
    function Dirty() {
      useUnsavedGuard(true);
      return <p>sin guardar</p>;
    }
    listMoves();
    nav.pathname = `/moves/${A}/rooms`;
    const app = createApp();
    apps.push(app);
    render(
      <AppProvider app={app}>
        <NavigationGuardProvider>
          <AppShell>
            <Dirty />
          </AppShell>
        </NavigationGuardProvider>
      </AppProvider>,
    );
    const user = userEvent.setup();
    await user.click(await selector());
    await user.click(within(screen.getByRole("list", { name: "Otras mudanzas" })).getByRole("link", { name: /Trastero/ }));
    expect(await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancelar" }));
    await user.click(await selector());
    await user.click(stepLinks()[2]!);
    expect(await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" })).toBeInTheDocument();
  });

  it("AC-31/R5.14: al entrar en otra mudanza se actualiza «última abierta»", async () => {
    listMoves();
    nav.pathname = `/moves/${A}`;
    const view = mount();
    await selector();
    await waitFor(() => expect(localStorage.getItem(LAST_MOVE_KEY)).toBe(A));
    nav.pathname = `/moves/${B}`; // el usuario eligió «Trastero» en el desplegable y navegó
    view.rerender(
      <AppProvider app={view.app}>
        <NavigationGuardProvider>
          <AppShell>
            <h1>Contenido</h1>
          </AppShell>
        </NavigationGuardProvider>
      </AppProvider>,
    );
    await waitFor(() => expect(localStorage.getItem(LAST_MOVE_KEY)).toBe(B));
  });

  it("CL10/A03: nombres largos truncados con elipsis y tooltip; HTML como texto", async () => {
    const long = `<img src=x onerror=alert(1)>${"y".repeat(60)}`;
    listMoves([MOVES[0], { ...MOVES[1], name: long }]);
    nav.pathname = `/moves/${A}`;
    const { container } = mount();
    await userEvent.click(await selector());
    const link = within(screen.getByRole("list", { name: "Otras mudanzas" })).getByRole("link");
    expect(link).toHaveAttribute("title", long);
    expect(within(link).getByText(long)).toHaveClass("truncate");
    expect(container.querySelector("img")).toBeNull();
  });

  it("sin violaciones axe serious/critical con el desplegable abierto dentro y fuera de una mudanza", async () => {
    listMoves();
    for (const path of ["/", `/moves/${A}/budget`]) {
      nav.pathname = path;
      const { container, unmount } = mount();
      await userEvent.click(await selector());
      await waitFor(() => expect(stepLinks()[0]).toHaveTextContent(/Completado|Pendiente|En curso/));
      expect(await seriousViolations(container), path).toEqual([]);
      unmount();
      apps.splice(0).forEach((x) => x.session.dispose());
    }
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
    await screen.findByRole("list", { name: "Pasos de la mudanza activa" });
    expect(await seriousViolations(container)).toEqual([]);
  });
});
