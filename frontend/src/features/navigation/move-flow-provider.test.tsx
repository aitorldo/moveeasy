import { act, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppProvider } from "@/features/auth/session-context";
import { createApp } from "@/lib/app";
import { onMovesChanged } from "@/lib/navigation/moves-changed";
import { API, apps, errorBody, loggedIn, nav, resetNav } from "@/test/helpers";
import { server } from "@/test/server";
import { MoveFlowProvider, useMoveFlow } from "./move-flow-provider";

const M = "11111111-1111-4111-8111-111111111111";

const move = (rooms: { item_count: number }[], move_date: string | null = "2026-12-01") => ({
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
      <p data-testid="status">{flow.status}</p>
      <p data-testid="data">{flow.data ? JSON.stringify(flow.data) : "none"}</p>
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
    expect(data()).toEqual({ moveDate: "2026-12-01", rooms: [{ itemCount: 2 }], hasBudgetInputs: true, hasPlanner: true });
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
