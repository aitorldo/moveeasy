import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { MoveFlowProvider } from "@/features/navigation/move-flow-provider";
import { API, apps, errorBody, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { MoveEntry } from "./move-entry";

const M = "11111111-1111-4111-8111-111111111111";

function serve({
  rooms = [] as readonly { item_count: number }[],
  inputs = false,
  planner = false,
  moveDate = "2026-12-01" as string | null,
}) {
  server.use(
    http.get(`${API}/moves/${M}`, () =>
      HttpResponse.json({ id: M, name: "Piso", move_date: moveDate, rooms, total_volume_m3: "0", pending_review: 0 }),
    ),
    http.get(`${API}/moves/${M}/budget/inputs`, () =>
      inputs ? HttpResponse.json({}) : HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 }),
    ),
    http.get(`${API}/moves/${M}/planner`, () =>
      planner ? HttpResponse.json({ move_id: M }) : HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 }),
    ),
  );
}
const view = () =>
  renderPrivate(
    <MoveFlowProvider moveId={M}>
      <MoveEntry moveId={M} />
    </MoveFlowProvider>,
  );

beforeEach(() => resetNav());
afterEach(() => apps.splice(0).forEach((a) => a.session.dispose()));

describe("/moves/[id] redirige al paso recomendado (AC-04, §6.4)", () => {
  it.each([
    ["CL3: sin habitaciones", {}, "rooms"],
    ["CL4: habitaciones sin objetos", { rooms: [{ item_count: 0 }] }, "rooms"],
    ["con objetos", { rooms: [{ item_count: 3 }] }, "budget"],
    ["con presupuesto", { rooms: [{ item_count: 3 }], inputs: true }, "planner"],
    ["todo completado → paso 4", { rooms: [{ item_count: 3 }], inputs: true, planner: true }, "planner"],
  ] as const)("AC-04 %s → /%s", async (_name, world, step) => {
    serve(world);
    view();
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith(`/moves/${M}/${step}`));
    expect(router.replace).toHaveBeenCalledTimes(1);
  });

  it("mientras carga no redirige y lo anuncia", async () => {
    serve({});
    view();
    expect(screen.getByRole("status")).toHaveTextContent(/Cargando/);
    expect(router.replace).not.toHaveBeenCalled();
    await waitFor(() => expect(router.replace).toHaveBeenCalled());
  });

  it("AC-06/CL9: mudanza ajena o inexistente → «Mudanza no encontrada», sin redirigir", async () => {
    for (const path of ["", "/budget/inputs", "/planner"]) {
      server.use(http.get(`${API}/moves/${M}${path}`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    }
    view();
    expect(await screen.findByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeInTheDocument();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("CL12: fallo de red → mensaje recuperable con «Reintentar», sin redirigir", async () => {
    let fail = true;
    serve({ rooms: [{ item_count: 1 }] });
    server.use(http.get(`${API}/moves/${M}`, () => (fail ? HttpResponse.error() : HttpResponse.json({ id: M, name: "Piso", move_date: null, rooms: [{ item_count: 1 }], total_volume_m3: "0", pending_review: 0 }))));
    view();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(router.replace).not.toHaveBeenCalled();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith(`/moves/${M}/budget`));
  });
});
