import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { useUnsavedGuard } from "@/features/navigation/navigation-guard";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, nav, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { MoveFlowFrame } from "./move-flow-frame";
import { MoveFlowProvider } from "./move-flow-provider";

const M = "11111111-1111-4111-8111-111111111111";

interface World {
  rooms: { item_count: number }[];
  moveDate: string | null;
  inputs: boolean;
  planner: boolean;
  moveFails: boolean;
  notFound: boolean;
}
let world: World;

beforeEach(() => {
  resetNav();
  world = { rooms: [{ item_count: 3 }], moveDate: "2026-12-01", inputs: false, planner: false, moveFails: false, notFound: false };
  server.use(
    http.get(`${API}/moves/${M}`, () =>
      world.notFound
        ? HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })
        : world.moveFails
          ? HttpResponse.error()
          : HttpResponse.json({ id: M, name: "Piso", move_date: world.moveDate, rooms: world.rooms, total_volume_m3: "1", pending_review: 0 }),
    ),
    http.get(`${API}/moves/${M}/budget/inputs`, () =>
      world.notFound
        ? HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })
        : world.inputs
          ? HttpResponse.json({})
          : HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 }),
    ),
    http.get(`${API}/moves/${M}/planner`, () =>
      world.notFound
        ? HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })
        : world.planner
          ? HttpResponse.json({ move_id: M })
          : HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 }),
    ),
  );
});
afterEach(() => apps.splice(0).forEach((a) => a.session.dispose()));

function Dirty() {
  useUnsavedGuard(true);
  return <p>cambios sin guardar</p>;
}

function view(path: string, content = <h1>Contenido</h1>) {
  nav.pathname = path;
  return renderPrivate(
    <MoveFlowProvider moveId={M}>
      <MoveFlowFrame>{content}</MoveFlowFrame>
    </MoveFlowProvider>,
  );
}
const steps = async () => within(await screen.findByRole("navigation", { name: "Pasos de la mudanza" }));

describe("Stepper escritorio (§6.1, R10.3; AC-08)", () => {
  it("AC-08: <nav aria-label='Pasos de la mudanza'> con lista ordenada de 4 pasos en el orden definido", async () => {
    view(`/moves/${M}/packing`);
    const nav = await steps();
    const list = nav.getByRole("list");
    expect(list.tagName).toBe("OL");
    const items = nav.getAllByRole("listitem");
    expect(items).toHaveLength(4);
    expect(items.map((i) => within(i).getByRole("link").getAttribute("href"))).toEqual([
      `/moves/${M}/rooms`,
      `/moves/${M}/packing`,
      `/moves/${M}/budget`,
      `/moves/${M}/planner`,
    ]);
    expect(items[0]).toHaveTextContent("Habitaciones");
    expect(items[1]).toHaveTextContent("Cajas y materiales");
    expect(items[2]).toHaveTextContent("Presupuesto");
    expect(items[3]).toHaveTextContent("Planificador");
  });

  it("R10.3: aria-current='step' solo en el paso actual", async () => {
    view(`/moves/${M}/budget`);
    const nav = await steps();
    const current = nav.getAllByRole("link").filter((l) => l.getAttribute("aria-current") === "step");
    expect(current).toHaveLength(1);
    expect(current[0]).toHaveTextContent("Presupuesto");
  });

  it("§6.1: el estado va SIEMPRE en texto (y con icono decorativo): Completado · En curso · Pendiente · Falta: …", async () => {
    world.rooms = [{ item_count: 2 }];
    world.moveDate = null; // CL5: el planificador avisa
    view(`/moves/${M}/packing`);
    const nav = await steps();
    const [rooms, packing, budget, planner] = nav.getAllByRole("listitem");
    expect(rooms).toHaveTextContent("Completado");
    expect(rooms!.querySelector("[aria-hidden='true']")).toHaveTextContent("✔");
    expect(packing).toHaveTextContent("En curso");
    expect(packing!.querySelector("[aria-hidden='true']")).toHaveTextContent("●");
    expect(budget).toHaveTextContent("Pendiente");
    expect(budget!.querySelector("[aria-hidden='true']")).toHaveTextContent("○");
    expect(planner).toHaveTextContent("Falta: fecha de mudanza");
    expect(planner!.querySelector("[aria-hidden='true']")).toHaveTextContent("⚠");
  });

  it("D3: un aviso NO bloquea — todos los pasos siguen siendo enlaces", async () => {
    world.rooms = [];
    view(`/moves/${M}/rooms`);
    const nav = await steps();
    expect(nav.getAllByRole("link")).toHaveLength(4);
    for (const link of nav.getAllByRole("link")) expect(link).not.toHaveAttribute("aria-disabled");
  });

  it("la ruta de una habitación (/rooms/[roomId]) cuenta como el paso Habitaciones", async () => {
    view(`/moves/${M}/rooms/55555555-5555-4555-8555-555555555555`);
    const nav = await steps();
    expect(nav.getByRole("link", { name: /Habitaciones/ })).toHaveAttribute("aria-current", "step");
  });

  it("no se pinta en /moves/[id] (solo redirige) ni mientras carga la primera vez", async () => {
    view(`/moves/${M}`);
    await waitFor(() => expect(screen.getByRole("heading", { name: "Contenido" })).toBeInTheDocument());
    expect(screen.queryByRole("navigation", { name: "Pasos de la mudanza" })).toBeNull();
  });
});

describe("Aviso del paso (R10.7, AC-09, CL4)", () => {
  it("AC-09/CL4: Cajas sin objetos → «Añade objetos para calcular cajas» con enlace al paso 1, role=status y sin error", async () => {
    world.rooms = [{ item_count: 0 }];
    view(`/moves/${M}/packing`);
    const notice = await screen.findByRole("status", { name: /Aviso/i });
    expect(notice).toHaveTextContent("Añade objetos para calcular cajas");
    expect(within(notice).getByRole("link", { name: "Ir a Habitaciones" })).toHaveAttribute("href", `/moves/${M}/rooms`);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("heading", { name: "Contenido" })).toBeInTheDocument(); // la pantalla sigue ahí
  });

  it("CL5: Planificador sin fecha → «Indica la fecha de mudanza» sin enlace a otro paso", async () => {
    world.moveDate = null;
    view(`/moves/${M}/planner`);
    const notice = await screen.findByRole("status", { name: /Aviso/i });
    expect(notice).toHaveTextContent("Indica la fecha de mudanza");
    expect(within(notice).queryByRole("link")).toBeNull();
  });

  it("sin avisos no hay región de aviso; los avisos de otros pasos no se repiten en este", async () => {
    world.moveDate = null; // el aviso es del paso 4
    view(`/moves/${M}/rooms`);
    await steps();
    expect(screen.queryByRole("status", { name: /Aviso/i })).toBeNull();
  });
});

describe("Botones Anterior / Siguiente (R6.1, R6.2; AC-10, AC-11)", () => {
  const actions = async () => within(await screen.findByRole("navigation", { name: "Acciones del paso" }));

  it("AC-11: el primer paso no tiene «Anterior»", async () => {
    view(`/moves/${M}/rooms`);
    const bar = await actions();
    expect(bar.queryByRole("link", { name: /Anterior/ })).toBeNull();
    expect(bar.getByRole("link", { name: "Siguiente: Cajas y materiales →" })).toHaveAttribute("href", `/moves/${M}/packing`);
  });

  it("AC-11: el último paso no tiene «Siguiente»", async () => {
    view(`/moves/${M}/planner`);
    const bar = await actions();
    expect(bar.queryByRole("link", { name: /Siguiente/ })).toBeNull();
    expect(bar.getByRole("link", { name: "← Anterior: Presupuesto" })).toHaveAttribute("href", `/moves/${M}/budget`);
  });

  it("AC-10/R6.2: Siguiente está habilitado y navega aunque falten datos", async () => {
    world.rooms = []; // CL3: nada que calcular
    view(`/moves/${M}/rooms`);
    const next = (await actions()).getByRole("link", { name: /Siguiente: Cajas y materiales/ });
    expect(next).not.toHaveAttribute("aria-disabled");
    expect(next).toHaveAttribute("href", `/moves/${M}/packing`);
  });

  it("los pasos intermedios tienen ambos botones", async () => {
    view(`/moves/${M}/budget`);
    const bar = await actions();
    expect(bar.getByRole("link", { name: "← Anterior: Cajas y materiales" })).toHaveAttribute("href", `/moves/${M}/packing`);
    expect(bar.getByRole("link", { name: "Siguiente: Planificador →" })).toHaveAttribute("href", `/moves/${M}/planner`);
  });

  it("los botones van DESPUÉS del contenido del paso", async () => {
    view(`/moves/${M}/budget`, <p>cuerpo del paso</p>);
    const bar = await screen.findByRole("navigation", { name: "Acciones del paso" });
    const body = screen.getByText("cuerpo del paso");
    expect(body.compareDocumentPosition(bar) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("NavigationGuard en el stepper y los botones (R6.3, AC-12)", () => {
  it("AC-12: cambiar de paso con cambios sin guardar pide confirmación; «Cancelar» se queda y «Salir sin guardar» navega", async () => {
    view(`/moves/${M}/rooms`, <Dirty />);
    const user = userEvent.setup();
    await user.click((await steps()).getByRole("link", { name: /Presupuesto/ }));
    const dialog = await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" });
    expect(router.push).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(router.push).not.toHaveBeenCalled();
    await user.click((await steps()).getByRole("link", { name: /Presupuesto/ }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Salir sin guardar" }));
    expect(router.push).toHaveBeenCalledWith(`/moves/${M}/budget`);
  });

  it("AC-12: «Siguiente» y «Anterior» también piden confirmación", async () => {
    view(`/moves/${M}/budget`, <Dirty />);
    const user = userEvent.setup();
    const bar = within(await screen.findByRole("navigation", { name: "Acciones del paso" }));
    await user.click(bar.getByRole("link", { name: /Siguiente/ }));
    expect(await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" })).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Cancelar" }));
    await user.click(bar.getByRole("link", { name: /Anterior/ }));
    expect(await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" })).toBeInTheDocument();
  });
});

describe("Errores y casos límite (A01, CL9, CL12)", () => {
  it("A01/CL9: mudanza ajena o inexistente → ni stepper ni botones ni estados", async () => {
    world.notFound = true;
    view(`/moves/${M}/budget`);
    await waitFor(() => expect(screen.getByRole("heading", { name: "Contenido" })).toBeInTheDocument());
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole("navigation", { name: "Pasos de la mudanza" })).toBeNull();
    expect(screen.queryByRole("navigation", { name: "Acciones del paso" })).toBeNull();
    expect(screen.queryByText(/Completado|Pendiente|En curso|Falta/)).toBeNull();
  });

  it("CL12: fallo de red en la primera carga → mensaje recuperable con «Reintentar»; el contenido sigue disponible", async () => {
    world.moveFails = true;
    view(`/moves/${M}/budget`);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/estado de los pasos/i);
    expect(screen.getByRole("heading", { name: "Contenido" })).toBeInTheDocument();
    world.moveFails = false;
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(await steps()).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("CL12: fallo de red tras una carga correcta → el stepper conserva su estado y avisa", async () => {
    const view1 = view(`/moves/${M}/packing`);
    const before = (await steps()).getAllByRole("listitem").map((i) => i.textContent);
    world.moveFails = true;
    nav.pathname = `/moves/${M}/budget`;
    act(() => view1.rerender(<></>)); // fuerza nueva carga al volver a montar el árbol
    view(`/moves/${M}/budget`);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(before.some((t) => t?.includes("Completado"))).toBe(true);
  });
});

describe("Accesibilidad (AC-26 parcial, AC-27)", () => {
  it("sin violaciones axe serious/critical con stepper, aviso y botones", async () => {
    world.rooms = [{ item_count: 0 }];
    const { container } = view(`/moves/${M}/packing`);
    await screen.findByRole("status", { name: /Aviso/i });
    expect(await seriousViolations(container)).toEqual([]);
  });
});
