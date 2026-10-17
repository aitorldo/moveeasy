import { act, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { MoveProfile } from "@/lib/api/types";
import { AppProvider } from "@/features/auth/session-context";
import { createApp } from "@/lib/app";
import { onMovesChanged } from "@/lib/navigation/moves-changed";
import { API, apps, errorBody, loggedIn, nav, resetNav } from "@/test/helpers";
import { emptyProfile, server } from "@/test/server";
import { MoveFlowProvider, useMoveFlow } from "./move-flow-provider";

const M = "11111111-1111-4111-8111-111111111111";

const move = (rooms: { item_count: number; id?: string; name?: string }[], move_date: string | null = "2026-12-01") => ({
  id: M, name: "Piso", move_date, rooms, total_volume_m3: "1.00", pending_review: 0,
});

interface World { move: () => Response; inputs: () => Response; planner: () => Response }
let world: World;
let calls: string[];

beforeEach(() => {
  resetNav();
  loggedIn();
  calls = [];
  world = {
    move: () => HttpResponse.json(move([{ item_count: 2 }])),
    inputs: () => HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 }),
    planner: () => HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 }),
  };
  server.use(
    http.get(`${API}/moves/${M}`, () => (calls.push("move"), world.move())),
    http.get(`${API}/moves/${M}/budget/inputs`, () => (calls.push("inputs"), world.inputs())),
    http.get(`${API}/moves/${M}/planner`, () => (calls.push("planner"), world.planner())),
  );
});
afterEach(() => apps.splice(0).forEach((a) => a.session.dispose()));

function Probe() {
  const flow = useMoveFlow();
  return (
    <div>
      <button onClick={flow.ensure}>asegurar</button>
      <p data-testid="status">{flow.status}</p>
      <p data-testid="data">{flow.data ? JSON.stringify(flow.data) : "none"}</p>
      <p data-testid="rooms">{flow.rooms ? flow.rooms.map((r) => `${r.id}=${r.name}`).join("|") : "none"}</p>
      <button onClick={flow.reload}>recargar</button>
    </div>
  );
}

function mount() {
  const app = createApp();
  apps.push(app);
  return render(
    <AppProvider app={app}>
      <MoveFlowProvider moveId={M}>
        <Probe />
      </MoveFlowProvider>
    </AppProvider>,
  );
}
const data = () => JSON.parse(screen.getByTestId("data").textContent ?? "null");

describe("MoveFlowProvider: un único punto de carga (CL8)", () => {
  it("CL8: reconstruye el estado desde la API (mudanza, presupuesto y planificador) con una petición de cada", async () => {
    world.inputs = () => HttpResponse.json({ origin_floor: 1 });
    world.planner = () => HttpResponse.json({ move_id: M, move_date: "2026-12-01" });
    mount();
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    // El perfil resuelto (spec 13) aporta la fecha y si los datos están completos
    expect(data()).toEqual({ moveDate: "2099-12-01", rooms: [{ itemCount: 2 }], hasBudgetInputs: true, hasPlanner: true, hasDetails: true });
    expect(calls.sort()).toEqual(["inputs", "move", "planner"]);
  });

  it("los 404 esperados de presupuesto y planificador significan «aún no», no error", async () => {
    mount();
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    expect(data()).toMatchObject({ hasBudgetInputs: false, hasPlanner: false });
  });

  it("al cambiar de ruta se vuelve a pedir (estado fresco al cambiar de paso)", async () => {
    const view = mount();
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    world.move = () => HttpResponse.json(move([{ item_count: 2 }, { item_count: 5 }]));
    nav.pathname = `/moves/${M}/packing`;
    view.rerender(
      <AppProvider app={apps[0]!}>
        <MoveFlowProvider moveId={M}>
          <Probe />
        </MoveFlowProvider>
      </AppProvider>,
    );
    await waitFor(() => expect(data().rooms).toHaveLength(2));
  });
});

describe("MoveFlowProvider: errores (R5.9, CL9, CL12, A01)", () => {
  it("CL9/A01: 404 de la mudanza → notFound, sin datos, y avisa a la cabecera para limpiar lastMove", async () => {
    world.move = () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 });
    world.inputs = () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 });
    world.planner = () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 });
    const changed = vi.fn();
    const off = onMovesChanged(changed);
    mount();
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("notFound"));
    expect(screen.getByTestId("data")).toHaveTextContent("none");
    expect(changed).toHaveBeenCalled();
    off();
  });

  it("CL12: un fallo de red en la primera carga → error recuperable, sin datos inventados", async () => {
    world.move = () => HttpResponse.error();
    mount();
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("error"));
    expect(screen.getByTestId("data")).toHaveTextContent("none");
  });

  it("CL12: un fallo de red al recargar CONSERVA el último estado y permite reintentar", async () => {
    mount();
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    const before = data();
    world.planner = () => HttpResponse.error();
    act(() => screen.getByRole("button", { name: "recargar" }).click());
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("error"));
    expect(data()).toEqual(before); // el stepper no cambia de estado
    world.planner = () => HttpResponse.json({ move_id: M, move_date: "2026-12-01" });
    act(() => screen.getByRole("button", { name: "recargar" }).click());
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    expect(data().hasPlanner).toBe(true);
  });

  it("un 5xx del presupuesto no se confunde con «sin presupuesto»: es error", async () => {
    world.inputs = () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 });
    mount();
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("error"));
  });
});


// --- Spec 12 fase F (R5.13, R5.14): un único punto de carga, global y perezoso fuera de una mudanza ----

const OTHER = "22222222-2222-4222-8222-222222222222";

function mountWith(props: { moveId: string | null; eager?: boolean }) {
  const app = createApp();
  apps.push(app);
  const tree = (p: typeof props) => (
    <AppProvider app={app}>
      <MoveFlowProvider moveId={p.moveId} eager={p.eager}>
        <Probe />
      </MoveFlowProvider>
    </AppProvider>
  );
  const view = render(tree(props));
  return { ...view, update: (p: typeof props) => view.rerender(tree(p)) };
}

describe("MoveFlowProvider global y perezoso (R5.14)", () => {
  it("sin mudanza (null): estado «idle» y ninguna petición", async () => {
    mountWith({ moveId: null });
    await new Promise((r) => setTimeout(r, 40));
    expect(screen.getByTestId("status")).toHaveTextContent("idle");
    expect(screen.getByTestId("data")).toHaveTextContent("none");
    expect(calls).toEqual([]);
  });

  it("perezoso (eager=false): no pide nada hasta que alguien lo pide con ensure() (p. ej. al abrir el desplegable)", async () => {
    mountWith({ moveId: M, eager: false });
    await new Promise((r) => setTimeout(r, 40));
    expect(calls).toEqual([]);
    expect(screen.getByTestId("status")).toHaveTextContent("idle");
    act(() => screen.getByRole("button", { name: "asegurar" }).click());
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    expect([...calls].sort()).toEqual(["inputs", "move", "planner"]);
  });

  it("ensure() repetido no vuelve a pedir lo ya cargado", async () => {
    mountWith({ moveId: M, eager: false });
    act(() => screen.getByRole("button", { name: "asegurar" }).click());
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    act(() => screen.getByRole("button", { name: "asegurar" }).click());
    await new Promise((r) => setTimeout(r, 40));
    expect(calls).toHaveLength(3);
  });

  it("A01: al cambiar de mudanza no se enseñan los datos de la anterior (ni un instante)", async () => {
    server.use(
      http.get(`${API}/moves/${OTHER}`, () => HttpResponse.json({ id: OTHER, name: "Otra", move_date: null, rooms: [], total_volume_m3: "0", pending_review: 0 })),
      http.get(`${API}/moves/${OTHER}/budget/inputs`, () => HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 })),
      http.get(`${API}/moves/${OTHER}/planner`, () => HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 })),
    );
    const view = mountWith({ moveId: M });
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    expect(data().rooms).toHaveLength(1);
    view.update({ moveId: OTHER });
    expect(screen.getByTestId("data")).toHaveTextContent("none"); // en el mismo render: nada de la otra
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    expect(data().rooms).toEqual([]);
  });

  it("A07: al perder la sesión se descartan los datos", async () => {
    const view = mountWith({ moveId: M });
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    act(() => apps[0]!.session.endSession());
    await waitFor(() => expect(screen.getByTestId("data")).toHaveTextContent("none"));
    view.unmount();
  });
});


describe("MoveFlowProvider expone las habitaciones de la misma carga (spec 12 R8.1: conmutador sin N+1)", () => {
  it("rooms = id y nombre de las habitaciones que devuelve GET /moves/{id}; ninguna petición más", async () => {
    world.move = () => HttpResponse.json(move([{ item_count: 2, id: "r-1", name: "Salón" }, { item_count: 0, id: "r-2", name: "Cocina" }]));
    mount();
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    expect(screen.getByTestId("rooms")).toHaveTextContent("r-1=Salón|r-2=Cocina");
    expect([...calls].sort()).toEqual(["inputs", "move", "planner"]);
  });

  it("A01: al cambiar de mudanza no se enseñan las habitaciones de la anterior", async () => {
    world.move = () => HttpResponse.json(move([{ item_count: 1, id: "r-1", name: "Salón" }]));
    server.use(
      http.get(`${API}/moves/${OTHER}`, () => HttpResponse.json({ id: OTHER, name: "Otra", move_date: null, rooms: [], total_volume_m3: "0", pending_review: 0 })),
      http.get(`${API}/moves/${OTHER}/budget/inputs`, () => HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 })),
      http.get(`${API}/moves/${OTHER}/planner`, () => HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 })),
    );
    const view = mountWith({ moveId: M });
    await waitFor(() => expect(screen.getByTestId("rooms")).toHaveTextContent("r-1=Salón"));
    view.update({ moveId: OTHER });
    expect(screen.getByTestId("rooms")).toHaveTextContent("none");
  });

  it("sin carga (idle) no hay habitaciones", async () => {
    mountWith({ moveId: null });
    expect(screen.getByTestId("rooms")).toHaveTextContent("none");
  });
});

describe("MoveFlowProvider: perfil de la mudanza (spec 13 §7.5, una sola petición)", () => {
  const PROFILE: MoveProfile = { ...emptyProfile(M), move_date: "2027-01-10", chosen_scenario: "diy", effective_moving_mode: "self" };
  let profileCalls: number;

  beforeEach(() => {
    profileCalls = 0;
    server.use(http.get(`${API}/moves/${M}/profile`, () => (profileCalls++, HttpResponse.json(PROFILE))));
  });

  function ProfileProbe() {
    const flow = useMoveFlow();
    return (
      <div>
        <p data-testid="profile">{flow.profile ? `${flow.profile.chosen_scenario}|${flow.profile.move_date}` : "none"}</p>
        <p data-testid="profile-status">{flow.profileStatus}</p>
        <button onClick={flow.reloadProfile}>recargar perfil</button>
        <button onClick={() => flow.setProfile({ ...PROFILE, chosen_scenario: null })}>quitar</button>
      </div>
    );
  }
  const tree = () => (
    <AppProvider app={apps[0]!}>
      <MoveFlowProvider moveId={M}>
        <ProfileProbe />
      </MoveFlowProvider>
    </AppProvider>
  );
  function mountProfile(path = `/moves/${M}/budget`) {
    nav.pathname = path;
    apps.push(createApp());
    return render(tree());
  }

  it("lo carga con una petición y lo ofrece a las pantallas", async () => {
    mountProfile();
    await waitFor(() => expect(screen.getByTestId("profile")).toHaveTextContent("diy|2027-01-10"));
    expect(screen.getByTestId("profile-status")).toHaveTextContent("ready");
    expect(profileCalls).toBe(1);
  });

  it("navegar entre pasos NO repite la petición del perfil (la mudanza, el presupuesto y el planificador sí se revalidan)", async () => {
    const view = mountProfile(`/moves/${M}/rooms`);
    await waitFor(() => expect(screen.getByTestId("profile")).toHaveTextContent("diy"));
    const before = calls.length;
    for (const step of ["packing", "budget", "planner", "details"]) {
      nav.pathname = `/moves/${M}/${step}`;
      view.rerender(tree());
    }
    await waitFor(() => expect(calls.length).toBeGreaterThan(before));
    expect(profileCalls).toBe(1);
  });

  it("guardar sustituye el perfil sin otra petición; reloadProfile sí la repite", async () => {
    mountProfile();
    await waitFor(() => expect(screen.getByTestId("profile")).toHaveTextContent("diy"));
    await act(async () => screen.getByText("quitar").click());
    expect(screen.getByTestId("profile")).toHaveTextContent("null|2027-01-10");
    expect(profileCalls).toBe(1);
    await act(async () => screen.getByText("recargar perfil").click());
    await waitFor(() => expect(profileCalls).toBe(2));
  });

  it("un fallo del perfil no tumba el flujo y conserva el último perfil (CL12)", async () => {
    mountProfile();
    await waitFor(() => expect(screen.getByTestId("profile")).toHaveTextContent("diy"));
    server.use(http.get(`${API}/moves/${M}/profile`, () => HttpResponse.json(errorBody("INTERNAL_ERROR"), { status: 500 })));
    await act(async () => screen.getByText("recargar perfil").click());
    await waitFor(() => expect(screen.getByTestId("profile-status")).toHaveTextContent("error"));
    expect(screen.getByTestId("profile")).toHaveTextContent("diy|2027-01-10");
  });

  it("A01: con la mudanza inexistente o ajena (404) no hay perfil que enseñar", async () => {
    world.move = () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 });
    server.use(http.get(`${API}/moves/${M}/profile`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    mountProfile();
    await waitFor(() => expect(screen.getByTestId("profile-status")).toHaveTextContent("error"));
    expect(screen.getByTestId("profile")).toHaveTextContent("none");
  });
});

// --- Spec 14d §2.3: caché compartida a nivel de shell ----------------------------------------------------------

function SeedProbe() {
  const flow = useMoveFlow();
  return (
    <div>
      <button onClick={() => flow.seed(M, { moveDate: null, rooms: [{ itemCount: 9 }], hasBudgetInputs: true, hasPlanner: true })}>sembrar</button>
      <button onClick={() => flow.seed(M + "x", { moveDate: null, rooms: [], hasBudgetInputs: true, hasPlanner: true })}>sembrar ajena</button>
      <p data-testid="status">{flow.status}</p>
      <p data-testid="data">{flow.data ? JSON.stringify(flow.data) : "none"}</p>
      <p data-testid="move">{flow.move ? `${flow.moveId}:${flow.move.name}` : "none"}</p>
    </div>
  );
}

function mountRoutes(refreshOnRoute: boolean) {
  const app = createApp();
  apps.push(app);
  const tree = () => (
    <AppProvider app={app}>
      <MoveFlowProvider moveId={M} eager refreshOnRoute={refreshOnRoute}>
        <SeedProbe />
      </MoveFlowProvider>
    </AppProvider>
  );
  const view = render(tree());
  return { go: (path: string) => ((nav.pathname = path), view.rerender(tree())) };
}

describe("MoveFlowProvider: caché y refresco por ruta (spec 14d §2.3)", () => {
  it("dentro de una mudanza (refreshOnRoute) vuelve a pedir el estado en cada cambio de ruta, como siempre", async () => {
    nav.pathname = `/moves/${M}/rooms`;
    const { go } = mountRoutes(true);
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    expect(calls).toHaveLength(3);
    go(`/moves/${M}/packing`);
    await waitFor(() => expect(calls).toHaveLength(6));
  });

  it("fuera de una mudanza (Inicio): carga una vez y ir a otra ruta y volver NO repite las peticiones de estado", async () => {
    nav.pathname = "/";
    const { go } = mountRoutes(false);
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready")); // eager: sin abrir nada
    expect([...calls].sort()).toEqual(["inputs", "move", "planner"]);
    go("/account");
    go("/");
    go("/moves");
    await new Promise((r) => setTimeout(r, 60));
    expect(calls).toHaveLength(3);
  });

  it("expone el detalle de la mudanza de la misma carga (Inicio lo reutiliza)", async () => {
    nav.pathname = "/";
    mountRoutes(false);
    await waitFor(() => expect(screen.getByTestId("move")).toHaveTextContent(`${M}:Piso`));
  });

  it("seed() sustituye el estado de los pasos sin pedir nada; con otra mudanza no hace nada", async () => {
    nav.pathname = "/";
    mountRoutes(false);
    await waitFor(() => expect(screen.getByTestId("status")).toHaveTextContent("ready"));
    act(() => screen.getByRole("button", { name: "sembrar ajena" }).click());
    expect(data().hasPlanner).toBe(false);
    act(() => screen.getByRole("button", { name: "sembrar" }).click());
    expect(data()).toMatchObject({ hasBudgetInputs: true, hasPlanner: true, rooms: [{ itemCount: 9 }] });
    expect(calls).toHaveLength(3);
  });
});
