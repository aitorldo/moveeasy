import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useUnsavedGuard } from "@/features/navigation/navigation-guard";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, nav, renderPrivate, resetNav, router } from "@/test/helpers";
import { completeProfile, server } from "@/test/server";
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
    http.get(`${API}/moves/${M}/profile`, () => HttpResponse.json({ ...completeProfile(M), move_date: world.moveDate })),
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
  it("AC-08: <nav aria-label='Pasos de la mudanza'> con lista ordenada de 5 pasos en el orden definido", async () => {
    view(`/moves/${M}/packing`);
    const nav = await steps();
    const list = nav.getByRole("list");
    expect(list.tagName).toBe("OL");
    const items = nav.getAllByRole("listitem");
    expect(items).toHaveLength(5);
    expect(items.map((i) => within(i).getByRole("link").getAttribute("href"))).toEqual([
      `/moves/${M}/details`,
      `/moves/${M}/rooms`,
      `/moves/${M}/packing`,
      `/moves/${M}/budget`,
      `/moves/${M}/planner`,
    ]);
    expect(items[0]).toHaveTextContent("Datos de la mudanza");
    expect(items[1]).toHaveTextContent("Habitaciones");
    expect(items[2]).toHaveTextContent("Cajas y materiales");
    expect(items[3]).toHaveTextContent("Presupuesto");
    expect(items[4]).toHaveTextContent("Planificador");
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
    const [details, rooms, packing, budget, planner] = nav.getAllByRole("listitem");
    expect(details).toHaveTextContent("Pendiente"); // sin fecha, los datos de la mudanza no están completos
    expect(rooms).toHaveTextContent("Completado");
    // 14m: el glifo «✔» pasa a un icono SVG decorativo (el estado sigue en texto: «Completado»)
    expect(rooms!.querySelector("[aria-hidden='true'] svg")).not.toBeNull();
    expect(packing).toHaveTextContent("En curso");
    expect(packing!.querySelector("[aria-hidden='true'] span.rounded-full:not(.border-2)")).not.toBeNull(); // punto relleno (antes «●»)
    expect(budget).toHaveTextContent("Pendiente");
    expect(budget!.querySelector("[aria-hidden='true'] span.border-2")).not.toBeNull(); // anillo (antes «○»)
    expect(planner).toHaveTextContent("Falta: fecha de mudanza");
    expect(planner!.querySelector("[aria-hidden='true'] svg")).not.toBeNull(); // icono de aviso (antes «⚠»)
  });

  it("D3: un aviso NO bloquea — todos los pasos siguen siendo enlaces", async () => {
    world.rooms = [];
    view(`/moves/${M}/rooms`);
    const nav = await steps();
    expect(nav.getAllByRole("link")).toHaveLength(5);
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

describe("Stepper móvil (§9, R10.6 adaptado; AC-19, AC-23)", () => {
  const toggle = async (name: RegExp) => screen.findByRole("button", { name });

  it("AC-19: muestra «Paso N de 5: {nombre}» y el acceso a la lista completa de pasos", async () => {
    view(`/moves/${M}/packing`);
    const button = await toggle(/Paso 3 de 5: Cajas y materiales/);
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveAttribute("aria-controls");
    const list = (await steps()).getByRole("list");
    expect(button.getAttribute("aria-controls")).toBe(list.id);
    expect(list.className).toMatch(/(^|\s)hidden(\s|$)/); // plegada en móvil...
    expect(list.className).toContain("md:grid"); // ...y siempre visible en escritorio
    expect(within(list).getAllByRole("listitem")).toHaveLength(5); // una sola lista para ambas variantes
  });

  it("el número de paso sigue al paso actual", async () => {
    view(`/moves/${M}/planner`);
    expect(await toggle(/Paso 5 de 5: Planificador/)).toBeInTheDocument();
  });

  it("el desplegable se abre con teclado, Escape lo cierra devolviendo el foco al botón", async () => {
    view(`/moves/${M}/budget`);
    const user = userEvent.setup();
    const button = await toggle(/Paso 4 de 5/);
    button.focus();
    await user.keyboard("{Enter}");
    expect(button).toHaveAttribute("aria-expanded", "true");
    const list = (await steps()).getByRole("list");
    expect(list.className).not.toMatch(/(^|\s)hidden(\s|$)/);
    await user.tab();
    expect(within(list).getAllByRole("link")[0]).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveFocus();
  });

  it("elegir un paso cierra el desplegable", async () => {
    view(`/moves/${M}/rooms`);
    const user = userEvent.setup();
    const button = await toggle(/Paso 2 de 5/);
    await user.click(button);
    await user.click((await steps()).getByRole("link", { name: /Presupuesto/ }));
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  it("cambiar de paso con cambios sin guardar también pide confirmación desde el desplegable (AC-12)", async () => {
    view(`/moves/${M}/rooms`, <Dirty />);
    const user = userEvent.setup();
    await user.click(await toggle(/Paso 2 de 5/));
    await user.click((await steps()).getByRole("link", { name: /Planificador/ }));
    expect(await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" })).toBeInTheDocument();
  });

  it("AC-23/R9.1: pasos y botón del desplegable con objetivo táctil ≥ 44 px (min-h-11)", async () => {
    view(`/moves/${M}/rooms`);
    const button = await toggle(/Paso 2 de 5/);
    expect(button).toHaveClass("min-h-11");
    for (const link of (await steps()).getAllByRole("link")) expect(link).toHaveClass("min-h-11");
  });

  it("CL10: nombres siempre truncables (truncate) y con el texto completo disponible", async () => {
    view(`/moves/${M}/rooms`);
    const button = await toggle(/Paso 2 de 5/);
    expect(within(button).getByText(/Paso 2 de 5: Habitaciones/)).toHaveClass("truncate");
  });
});

describe("Barra inferior fija en móvil (§9; AC-22, AC-23)", () => {
  it("Anterior/Siguiente van fijos abajo en móvil y en flujo normal en escritorio, con hueco para no tapar el contenido", async () => {
    view(`/moves/${M}/budget`, <p>cuerpo</p>);
    const bar = await screen.findByRole("navigation", { name: "Acciones del paso" });
    expect(bar.className).toContain("fixed");
    expect(bar.className).toContain("bottom-0");
    expect(bar.className).toContain("md:static");
    // hueco DEBAJO de las acciones en todos los tamaños: la barra fija (móvil) no tapa el contenido y,
    // en ≥ 768 px, el lanzador del asistente (fijo abajo a la derecha) no tapa «Siguiente»
    const spacer = document.querySelector("[data-step-actions-spacer]");
    expect(spacer?.className).toContain("--step-actions-h");
    expect(spacer?.className).toContain("md:h-16");
    expect(spacer?.className).not.toContain("md:hidden");
    expect(bar.compareDocumentPosition(spacer!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("AC-22: la barra publica su altura real en --step-actions-h (la usan el hueco y el asistente) y la retira al salir", async () => {
    const observed: Element[] = [];
    class FakeResizeObserver {
      constructor(public callback: () => void) {}
      observe(el: Element) {
        observed.push(el);
      }
      disconnect() {}
    }
    vi.stubGlobal("ResizeObserver", FakeResizeObserver);
    try {
      const { unmount } = view(`/moves/${M}/budget`);
      const bar = await screen.findByRole("navigation", { name: "Acciones del paso" });
      expect(observed).toContain(bar);
      expect(document.documentElement.style.getPropertyValue("--step-actions-h")).toMatch(/^\d+px$/);
      unmount();
      expect(document.documentElement.style.getPropertyValue("--step-actions-h")).toBe("");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("AC-23: los botones miden ≥ 44×44 px (min-h-11 y min-w-11)", async () => {
    view(`/moves/${M}/budget`);
    const bar = within(await screen.findByRole("navigation", { name: "Acciones del paso" }));
    for (const link of bar.getAllByRole("link")) expect(link).toHaveClass("min-h-11", "min-w-11");
  });

  it("A01: con la mudanza ajena (404) no hay barra ni hueco", async () => {
    world.notFound = true;
    view(`/moves/${M}/budget`);
    await waitFor(() => expect(screen.getByRole("heading", { name: "Contenido" })).toBeInTheDocument());
    await new Promise((r) => setTimeout(r, 50));
    expect(document.querySelector("[data-step-actions-spacer]")).toBeNull();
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

  it("AC-11: el primer paso (Datos de la mudanza) no tiene «Anterior»", async () => {
    view(`/moves/${M}/details`);
    const bar = await actions();
    expect(bar.queryByRole("link", { name: /Anterior/ })).toBeNull();
    expect(bar.getByRole("link", { name: "Siguiente: Habitaciones →" })).toHaveAttribute("href", `/moves/${M}/rooms`);
  });

  it("Habitaciones ya no es el primero: «Anterior» lleva a Datos de la mudanza", async () => {
    view(`/moves/${M}/rooms`);
    const bar = await actions();
    expect(bar.getByRole("link", { name: "← Anterior: Datos de la mudanza" })).toHaveAttribute("href", `/moves/${M}/details`);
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
});

describe("Accesibilidad (AC-26 parcial, AC-27)", () => {
  it("sin violaciones axe serious/critical con stepper, aviso y botones", async () => {
    world.rooms = [{ item_count: 0 }];
    const { container } = view(`/moves/${M}/packing`);
    await screen.findByRole("status", { name: /Aviso/i });
    expect(await seriousViolations(container)).toEqual([]);
  });
});
