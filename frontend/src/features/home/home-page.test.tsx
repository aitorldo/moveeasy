import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProfileProvider } from "@/features/account/profile-context";
import { AppShell } from "@/components/app-shell";
import { AppProvider } from "@/features/auth/session-context";
import { NavigationGuardProvider } from "@/features/navigation/navigation-guard";
import { createApp } from "@/lib/app";
import { LAST_MOVE_KEY } from "@/lib/navigation/last-move";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, loggedIn, PROFILE, resetNav } from "@/test/helpers";
import { server } from "@/test/server";
import { HomePage } from "./home-page";

// Spec 12 §7 (fase E): Inicio con dos estados + el caso «hay mudanzas pero lastMove no vale».

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
const FOREIGN = "44444444-4444-4444-8444-444444444444";

interface World {
  moves: { id: string; name: string; move_date: string | null }[];
  move: Record<string, unknown>;
  plan: () => Response;
  budget: () => Response;
  progress: () => Response;
  moveStatus: number;
}
let world: World;
let calls: Record<string, number>;
const count = (key: string) => (calls[key] = (calls[key] ?? 0) + 1);

const detail = (over: Record<string, unknown> = {}) => ({
  id: A,
  name: "Piso Madrid",
  move_date: "2099-12-01",
  total_volume_m3: "12.40",
  pending_review: 2,
  rooms: [{ id: "r1", name: "Salón", item_count: 5 }],
  ...over,
});
const planOk = () => HttpResponse.json({ boxes_planned: { pequena: 4, mediana: 6, grande: 2 }, boxes_to_buy: { pequena: 5, mediana: 7, grande: 3 } });
const budgetOk = () =>
  HttpResponse.json({
    scenarios: [
      { id: "a", available: true, total: { min: 90_000, typical: 100_000, max: 140_000 } },
      { id: "b", available: true, total: { min: 60_000, typical: 80_000, max: 100_000 } },
    ],
  });
const noBudget = () => HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 });
const noPlanner = () => HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 });
const progressOk = () => HttpResponse.json({ total: 20, done: 5, skipped: 0, percent_done: 25, overdue: 0 });

beforeEach(() => {
  resetNav();
  localStorage.clear();
  loggedIn();
  calls = {};
  world = {
    moves: [
      { id: A, name: "Piso Madrid", move_date: "2099-12-01" },
      { id: B, name: "Trastero", move_date: null },
    ],
    move: detail(),
    plan: planOk,
    budget: budgetOk,
    progress: progressOk,
    moveStatus: 200,
  };
  server.use(
    http.get(`${API}/users/me`, () => HttpResponse.json(PROFILE)),
    http.get(`${API}/moves`, () => HttpResponse.json(world.moves)),
    http.get(`${API}/moves/:id`, ({ params }) => {
      count(`move:${params.id}`);
      if (world.moveStatus === 200) return HttpResponse.json(world.move);
      return HttpResponse.json(errorBody(world.moveStatus === 404 ? "NOT_FOUND" : "SERVICE_UNAVAILABLE"), { status: world.moveStatus });
    }),
    http.get(`${API}/moves/:id/packing-plan`, ({ params }) => (count(`plan:${params.id}`), world.plan())),
    http.get(`${API}/moves/:id/budget`, ({ params }) => (count(`budget:${params.id}`), world.budget())),
    http.get(`${API}/moves/:id/budget/inputs`, ({ params }) => (count(`inputs:${params.id}`), HttpResponse.json({}))),
    http.get(`${API}/moves/:id/planner`, ({ params }) => (count(`planner:${params.id}`), HttpResponse.json({ move_id: params.id }))),
    http.get(`${API}/moves/:id/planner/progress`, ({ params }) => (count(`progress:${params.id}`), world.progress())),
  );
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
  vi.useRealTimers();
});

function mount() {
  const app = createApp();
  apps.push(app);
  return render(
    <AppProvider app={app}>
      <NavigationGuardProvider>
        <ProfileProvider>
          <AppShell>
            <HomePage />
          </AppShell>
        </ProfileProvider>
      </NavigationGuardProvider>
    </AppProvider>,
  );
}
const main = () => screen.getByRole("main");
const total = (prefix: string) => Object.entries(calls).filter(([k]) => k.startsWith(prefix)).reduce((n, [, v]) => n + v, 0);

describe("Inicio sin mudanzas (AC-13, CL1)", () => {
  beforeEach(() => {
    world.moves = [];
  });

  it("AC-13: tutorial de 3 pasos y un único CTA primario «Nueva mudanza»", async () => {
    mount();
    expect(await screen.findByRole("heading", { level: 2, name: /Empieza tu mudanza/ })).toBeInTheDocument();
    const steps = within(screen.getByRole("list", { name: "Cómo funciona" })).getAllByRole("listitem");
    expect(steps).toHaveLength(3);
    expect(steps[0]).toHaveTextContent("Crea tu mudanza");
    expect(steps[1]).toHaveTextContent("Añade habitaciones y fotos");
    expect(steps[2]).toHaveTextContent("Calcula y planifica");
    const cta = within(main()).getByRole("link", { name: "Nueva mudanza" });
    expect(cta).toHaveAttribute("href", "/moves");
    expect(main().querySelectorAll("[data-primary]")).toHaveLength(1);
    expect(cta).toHaveAttribute("data-primary");
    expect(screen.queryByText(/Continuar:/)).toBeNull();
  });

  it("un solo h1 (Inicio), con el email y la cuota", async () => {
    mount();
    await screen.findByRole("heading", { level: 2, name: /Empieza tu mudanza/ });
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
    expect(await screen.findByText(/3 de 20/)).toBeInTheDocument();
  });

  it("no pide ningún dato de mudanza", async () => {
    mount();
    await screen.findByRole("heading", { level: 2, name: /Empieza tu mudanza/ });
    expect(Object.keys(calls)).toEqual([]);
  });

  it("sin violaciones axe serious/critical", async () => {
    const { container } = mount();
    await screen.findByRole("heading", { level: 2, name: /Empieza tu mudanza/ });
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("Inicio con mudanza activa (AC-14, R5.4)", () => {
  beforeEach(() => localStorage.setItem(LAST_MOVE_KEY, A));

  it("AC-14: tarjeta de resumen con todos los campos", async () => {
    mount();
    const card = await screen.findByRole("region", { name: "Piso Madrid" });
    expect(within(card).getByRole("heading", { level: 2, name: "Piso Madrid" })).toBeInTheDocument();
    await waitFor(() => expect(within(card).getByText("5 de 20 tareas")).toBeInTheDocument());
    expect(within(card).getByText("1 de diciembre de 2099")).toBeInTheDocument();
    expect(within(card).getByText(/Faltan \d+ días/)).toBeInTheDocument();
    expect(within(card).getByText("12.40 m³")).toBeInTheDocument();
    expect(within(card).getByText("2 objetos pendientes de revisión")).toBeInTheDocument();
    expect(within(card).getByText("12 cajas")).toBeInTheDocument();
    expect(within(card).getByText(/^de 600 € a 1\.?400 €$/)).toBeInTheDocument();
  });

  it("AC-14: un único CTA primario «Continuar: {paso}» = recommendedStep (aquí, Planificador)", async () => {
    mount();
    const cta = await screen.findByRole("link", { name: "Continuar: Planificador" });
    expect(cta).toHaveAttribute("href", `/moves/${A}/planner`);
    expect(main().querySelectorAll("[data-primary]")).toHaveLength(1);
    expect(cta).toHaveAttribute("data-primary");
  });

  it("el CTA cambia con el estado: sin presupuesto guardado → «Continuar: Presupuesto»", async () => {
    world.budget = noBudget;
    mount();
    const cta = await screen.findByRole("link", { name: "Continuar: Presupuesto" });
    expect(cta).toHaveAttribute("href", `/moves/${A}/budget`);
  });

  it("mudanza sin objetos → «Continuar: Habitaciones» (CL3/CL4)", async () => {
    world.move = detail({ rooms: [], total_volume_m3: "0.00", pending_review: 0 });
    world.plan = () => HttpResponse.json({ boxes_planned: { pequena: 0, mediana: 0, grande: 0 }, boxes_to_buy: { pequena: 0, mediana: 0, grande: 0 } });
    world.budget = noBudget;
    world.progress = noPlanner;
    mount();
    expect(await screen.findByRole("link", { name: "Continuar: Habitaciones" })).toHaveAttribute("href", `/moves/${A}/rooms`);
  });

  it("R5.4: solo con la última mudanza válida; también se muestra la cuota", async () => {
    mount();
    await screen.findByRole("region", { name: "Piso Madrid" });
    expect(await screen.findByRole("region", { name: "Cuota diaria de análisis" })).toBeInTheDocument();
  });

  it("la cuota va DESPUÉS de la tarjeta en el DOM (móvil: bajo la tarjeta; escritorio: lateral por CSS)", async () => {
    mount();
    const card = await screen.findByRole("region", { name: "Piso Madrid" });
    const quota = await screen.findByRole("region", { name: "Cuota diaria de análisis" });
    expect(card.compareDocumentPosition(quota) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("Peticiones: solo la mudanza activa, sin N+1 (decisión abierta nº 1)", () => {
  beforeEach(() => localStorage.setItem(LAST_MOVE_KEY, A));

  it("4 peticiones paralelas para la activa y NINGUNA para las demás", async () => {
    mount();
    await screen.findByText("5 de 20 tareas");
    expect(calls).toEqual({ [`move:${A}`]: 1, [`plan:${A}`]: 1, [`budget:${A}`]: 1, [`progress:${A}`]: 1 });
    expect(total("")).toBe(4);
    expect(total(`move:${B}`)).toBe(0);
  });

  it("lista breve de otras mudanzas: nombre y fecha, sin pedir su detalle", async () => {
    mount();
    const others = await screen.findByRole("list", { name: "Otras mudanzas" });
    const items = within(others).getAllByRole("listitem");
    expect(items).toHaveLength(1);
    expect(within(items[0]!).getByRole("link", { name: /Trastero/ })).toHaveAttribute("href", `/moves/${B}`);
    expect(items[0]).toHaveTextContent("Sin fecha");
    expect(total(`move:${B}`)).toBe(0);
  });

  it("una sola petición a /moves (la cabecera y Inicio comparten la lista)", async () => {
    let lists = 0;
    server.use(http.get(`${API}/moves`, () => (lists++, HttpResponse.json(world.moves))));
    mount();
    await screen.findByText("5 de 20 tareas");
    expect(lists).toBe(1);
  });
});

describe("hay mudanzas pero lastMove no vale (CL2, CL9; caso no cubierto por la spec)", () => {
  it("lastMove ajeno o inexistente → «Elige una mudanza» sin error visible y sin elegir ninguna", async () => {
    localStorage.setItem(LAST_MOVE_KEY, FOREIGN);
    mount();
    expect(await screen.findByRole("heading", { level: 2, name: "Elige una mudanza" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
    const list = screen.getByRole("list", { name: "Tus mudanzas" });
    expect(within(list).getAllByRole("link").map((l) => l.getAttribute("href"))).toEqual([`/moves/${A}`, `/moves/${B}`]);
    expect(within(main()).getByRole("link", { name: "Nueva mudanza" })).toHaveAttribute("data-primary");
    expect(main().querySelectorAll("[data-primary]")).toHaveLength(1);
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull();
    expect(Object.keys(calls)).toEqual([]); // no se pide el resumen de ninguna
    expect(screen.queryByText(/Continuar:/)).toBeNull();
  });

  it("sin lastMove guardado → también «Elige una mudanza»", async () => {
    mount();
    expect(await screen.findByRole("heading", { level: 2, name: "Elige una mudanza" })).toBeInTheDocument();
  });

  it("CL9: la activa desaparece (404 al pedirla) → «Elige una mudanza» y se limpia lastMove", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    world.moveStatus = 404;
    mount();
    expect(await screen.findByRole("heading", { level: 2, name: "Elige una mudanza" })).toBeInTheDocument();
    await waitFor(() => expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull());
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("tolerancia a fallos por bloque (CL12)", () => {
  beforeEach(() => localStorage.setItem(LAST_MOVE_KEY, A));

  it("si falla el presupuesto: «No disponible» en ese bloque con «Reintentar»; el resto sigue intacto", async () => {
    world.budget = () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 });
    mount();
    const card = await screen.findByRole("region", { name: "Piso Madrid" });
    await waitFor(() => expect(within(card).getByText("No disponible")).toBeInTheDocument());
    expect(within(card).getByText("12 cajas")).toBeInTheDocument();
    expect(within(card).getByText("5 de 20 tareas")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    expect(card.querySelector("[role='alert']")).toBeNull(); // el fallo parcial no grita
  });

  it("«Reintentar» repite SOLO el bloque caído y lo recupera", async () => {
    let fail = true;
    world.budget = () => (fail ? HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 }) : budgetOk());
    mount();
    const retry = await screen.findByRole("button", { name: "Reintentar" });
    const before = { ...calls };
    fail = false;
    await userEvent.click(retry);
    await waitFor(() => expect(screen.getByText(/^de 600 € a 1\.?400 €$/)).toBeInTheDocument());
    expect(calls[`budget:${A}`]).toBe((before[`budget:${A}`] ?? 0) + 1);
    expect(calls[`plan:${A}`]).toBe(before[`plan:${A}`]);
    expect(calls[`move:${A}`]).toBe(before[`move:${A}`]);
    expect(screen.queryByRole("button", { name: "Reintentar" })).toBeNull();
  });

  it("un 5xx del presupuesto no esconde el CTA: se averigua si hay datos guardados con una 5.ª petición puntual", async () => {
    world.budget = () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 });
    mount();
    await screen.findByRole("link", { name: /Continuar:/ });
    expect(calls[`inputs:${A}`]).toBe(1);
  });

  it("los 404 esperados (sin presupuesto, sin checklist) son «Pendiente», no error: sin «Reintentar»", async () => {
    world.budget = noBudget;
    world.progress = noPlanner;
    mount();
    const card = await screen.findByRole("region", { name: "Piso Madrid" });
    await waitFor(() => expect(within(card).getAllByText("Pendiente")).toHaveLength(2));
    expect(within(card).queryByRole("button", { name: "Reintentar" })).toBeNull();
    expect(within(card).queryByText("No disponible")).toBeNull();
  });

  it("si falla la propia mudanza: aviso recuperable con «Reintentar» (sin CTA)", async () => {
    world.moveStatus = 503;
    mount();
    expect(await screen.findByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    expect(screen.queryByText(/Continuar:/)).toBeNull();
  });

  it("estado de carga accesible: aria-busy mientras llegan los bloques y sin saltos (los campos existen desde el principio)", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    server.use(http.get(`${API}/moves/:id/packing-plan`, async () => (await gate, planOk())));
    mount();
    const card = await screen.findByRole("region", { name: "Piso Madrid" });
    await waitFor(() => expect(within(card).getByText("12.40 m³")).toBeInTheDocument());
    expect(card).toHaveAttribute("aria-busy", "true");
    expect(within(card).getByText("Cargando…")).toBeInTheDocument();
    act(() => release());
    await waitFor(() => expect(card).toHaveAttribute("aria-busy", "false"));
  });
});

describe("textos y estados (CL6, CL10, A03, accesibilidad)", () => {
  beforeEach(() => localStorage.setItem(LAST_MOVE_KEY, A));

  it("CL6: fecha pasada → «Fecha pasada», nunca días negativos", async () => {
    world.move = detail({ move_date: "2020-01-01" });
    mount();
    const card = await screen.findByRole("region", { name: "Piso Madrid" });
    expect(await within(card).findByText("Fecha pasada")).toBeInTheDocument();
    expect(card.textContent).not.toMatch(/-\d+ días/);
  });

  it("sin fecha → «Sin fecha»", async () => {
    world.move = detail({ move_date: null });
    mount();
    const card = await screen.findByRole("region", { name: "Piso Madrid" });
    expect(await within(card).findByText("Sin fecha")).toBeInTheDocument();
  });

  it("CL10/A03: nombre largo truncado con elipsis y tooltip; HTML como texto", async () => {
    const hostile = `<img src=x onerror=alert(1)>${"x".repeat(60)}`;
    world.move = detail({ name: hostile });
    world.moves = [{ id: A, name: hostile, move_date: null }, { id: B, name: "Trastero", move_date: null }];
    const { container } = mount();
    const heading = await screen.findByRole("heading", { level: 2, name: hostile });
    expect(heading).toHaveClass("truncate");
    expect(heading).toHaveAttribute("title", hostile);
    expect(container.querySelector("img")).toBeNull();
  });

  it("% de checklist: role=progressbar con valores y texto visible (no solo la barra)", async () => {
    mount();
    const bar = await screen.findByRole("progressbar", { name: "Progreso del checklist" });
    expect(bar).toHaveAttribute("aria-valuenow", "25");
    expect(bar).toHaveAttribute("aria-valuemin", "0");
    expect(bar).toHaveAttribute("aria-valuemax", "100");
    expect(screen.getByText("25 %")).toBeInTheDocument();
  });

  it("estados con texto (no solo color) y un solo h1", async () => {
    world.budget = noBudget;
    mount();
    const card = await screen.findByRole("region", { name: "Piso Madrid" });
    await waitFor(() => expect(within(card).getByText("Pendiente")).toBeInTheDocument());
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("objetivos táctiles ≥ 44 px (CTA, Reintentar, enlaces de otras mudanzas)", async () => {
    mount();
    const cta = await screen.findByRole("link", { name: /Continuar:/ });
    expect(cta).toHaveClass("min-h-11");
    const others = await screen.findByRole("list", { name: "Otras mudanzas" });
    for (const link of within(others).getAllByRole("link")) expect(link).toHaveClass("min-h-11");
  });

  it("sin violaciones axe serious/critical (resumen completo y «Elige una mudanza»)", async () => {
    const { container, unmount } = mount();
    await screen.findByText("5 de 20 tareas");
    expect(await seriousViolations(container)).toEqual([]);
    unmount();
    localStorage.clear();
    const second = mount();
    await screen.findByRole("heading", { level: 2, name: "Elige una mudanza" });
    expect(await seriousViolations(second.container)).toEqual([]);
  });
});

describe("A01 / A07 (spec 12 §11)", () => {
  it("A01: ante 404 de la activa no se muestra ningún dato de ella ni se guarda nada en el navegador", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    world.moveStatus = 404;
    mount();
    await screen.findByRole("heading", { level: 2, name: "Elige una mudanza" });
    expect(screen.queryByText("12.40 m³")).toBeNull();
    expect(Object.keys(localStorage)).not.toContain("moveeasy.summary");
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain("12.40");
  });

  it("el resumen nunca se guarda en almacenamiento persistente", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    mount();
    await screen.findByText("5 de 20 tareas");
    expect(Object.keys(localStorage)).toEqual([LAST_MOVE_KEY]);
    expect(Object.keys(sessionStorage)).toEqual([]);
  });

  it("A07: al cerrar sesión se limpia lastMove y el resumen deja de pintarse", async () => {
    server.use(http.post(`${API}/auth/logout`, () => new HttpResponse(null, { status: 204 })));
    localStorage.setItem(LAST_MOVE_KEY, A);
    mount();
    await screen.findByText("5 de 20 tareas");
    await userEvent.click(screen.getByRole("button", { name: "Cerrar sesión" }));
    await waitFor(() => expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull());
  });
});

describe("Inicio: perfil y enlaces retirados (RN-14, AC-02 fase B)", () => {
  it("AC-02: ni Inicio ni la cabecera enlazan a /analyze ni a /packing, en ningún estado", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    mount();
    await screen.findByRole("region", { name: "Piso Madrid" });
    expect(screen.queryByRole("link", { name: /analizar habitación/i })).toBeNull();
    expect(screen.queryByRole("link", { name: /cajas y materiales/i })).toBeNull();
    for (const link of screen.getAllByRole("link")) {
      expect(link.getAttribute("href")).not.toMatch(/^\/(analyze|packing)/);
    }
  });

  it("RN-14: si falla el perfil, aviso con «Reintentar» (el resumen de la mudanza no depende de él)", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    let me = 0;
    server.use(
      http.get(`${API}/users/me`, () => (++me === 1 ? HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 }) : HttpResponse.json(PROFILE))),
    );
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent(/no está disponible/i);
    expect(await screen.findByRole("region", { name: "Piso Madrid" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /reintentar/i }));
    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
  });
});
