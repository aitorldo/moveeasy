/** Spec 14d: navegación del shell autenticado (barra lateral, navegación inferior y estados de pasos). */
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { AppShell } from "@/components/app-shell";
import { AppProvider } from "@/features/auth/session-context";
import { NavigationGuardProvider } from "@/features/navigation/navigation-guard";
import { createApp } from "@/lib/app";
import { seriousViolations } from "@/test/axe";
import { apps, errorBody, loggedIn, nav, resetNav } from "@/test/helpers";
import { completeProfile, ORIGIN, server } from "@/test/server";

const A = "11111111-1111-4111-8111-111111111111";
const MOVES = [{ id: A, name: "Piso Madrid", move_date: "2026-12-01", created_at: "2026-09-01T10:00:00Z", updated_at: "2026-09-02T10:00:00Z" }];

interface World {
  rooms: { item_count: number }[];
  inputs: boolean;
  planner: boolean;
  moveStatus: number;
}
let world: World;

beforeEach(() => {
  resetNav();
  localStorage.clear();
  loggedIn();
  world = { rooms: [{ item_count: 3 }], inputs: true, planner: false, moveStatus: 200 };
  server.use(
    http.get(`${ORIGIN}/api/v1/moves`, () => HttpResponse.json(MOVES)),
    http.get(`${ORIGIN}/api/v1/moves/${A}`, () =>
      world.moveStatus === 200
        ? HttpResponse.json({ id: A, name: "Piso Madrid", move_date: "2026-12-01", rooms: world.rooms, total_volume_m3: "1", pending_review: 0 })
        : HttpResponse.json(errorBody("RATE_LIMITED"), { status: world.moveStatus }),
    ),
    http.get(`${ORIGIN}/api/v1/moves/${A}/profile`, () => HttpResponse.json({ ...completeProfile(A), move_date: "2026-12-01" })),
    http.get(`${ORIGIN}/api/v1/moves/${A}/budget/inputs`, () =>
      world.inputs ? HttpResponse.json({ origin_floor: 1 }) : HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 }),
    ),
    http.get(`${ORIGIN}/api/v1/moves/${A}/planner`, () =>
      world.planner ? HttpResponse.json({ move_id: A, move_date: "2026-12-01" }) : HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 }),
    ),
  );
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
  cleanup();
});

function mount(pathname: string) {
  nav.pathname = pathname;
  const app = createApp();
  apps.push(app);
  return render(
    <AppProvider app={app}>
      <NavigationGuardProvider>
        <AppShell>
          <h1>Contenido</h1>
        </AppShell>
      </NavigationGuardProvider>
    </AppProvider>,
  );
}

const side = () => screen.findByRole("navigation", { name: "Pasos en la barra lateral" });

describe("barra lateral: estados de los 5 pasos (spec 14d §2.3)", () => {
  it("en Inicio muestra Completado / En curso / Pendiente con la lógica existente, como texto, sin pedir abrir nada", async () => {
    mount("/");
    const steps = within(await side());
    await waitFor(() => expect(steps.getByRole("link", { name: /Datos de la mudanza/ })).toHaveTextContent("Completado"));
    expect(steps.getByRole("link", { name: /Habitaciones/ })).toHaveTextContent("Completado");
    expect(steps.getByRole("link", { name: /Cajas y materiales/ })).toHaveTextContent("Completado");
    // presupuesto: datos guardados y objetos → completado; el planificador no existe: es el recomendado (En curso)
    expect(steps.getByRole("link", { name: /Presupuesto/ })).toHaveTextContent("Completado");
    expect(steps.getByRole("link", { name: /Planificador/ })).toHaveTextContent("En curso");
    for (const link of steps.getAllByRole("link")) expect(link).not.toHaveAttribute("aria-current"); // Inicio no es un paso
  });

  it("el paso de la ruta abierta lleva aria-current='page' y es «En curso»", async () => {
    mount(`/moves/${A}/packing`);
    const steps = within(await side());
    await waitFor(() => expect(steps.getByRole("link", { name: /Cajas y materiales/ })).toHaveAttribute("aria-current", "page"));
    expect(steps.getByRole("link", { name: /Cajas y materiales/ })).toHaveTextContent("En curso");
    expect(steps.getAllByRole("link").filter((l) => l.hasAttribute("aria-current"))).toHaveLength(1);
  });

  it("D3: todos los pasos son enlaces a su ruta aunque falten datos (el estado es orientativo)", async () => {
    world.rooms = [];
    world.inputs = false;
    mount("/");
    const steps = within(await side());
    await waitFor(() => expect(steps.getByRole("link", { name: /Cajas y materiales/ })).toHaveTextContent("Falta: objetos"));
    expect(steps.getAllByRole("link").map((l) => l.getAttribute("href"))).toEqual(
      ["details", "rooms", "packing", "budget", "planner"].map((s) => `/moves/${A}/${s}`),
    );
  });

  it("degradación: con error o 429 la navegación sigue, sin insignias de estado y con un aviso discreto", async () => {
    world.moveStatus = 429;
    mount("/");
    const steps = within(await side());
    expect(await steps.findByRole("status")).toHaveTextContent("No se ha podido cargar el estado de los pasos");
    const links = steps.getAllByRole("link");
    expect(links).toHaveLength(5);
    for (const link of links) {
      expect(link).not.toHaveTextContent(/Completado|En curso|Pendiente|Falta/);
      expect(link.getAttribute("href")).toMatch(new RegExp(`^/moves/${A}/`));
    }
  });
});

describe("navegación del shell: un solo nav por ancho y accesos (spec 14d §2.1, §2.2, §4)", () => {
  it("barra lateral (hidden lg:block → visible solo ≥ 1024) y navegación inferior (lg:hidden): nombres distintos", async () => {
    mount("/");
    await side();
    const bottom = screen.getByRole("navigation", { name: "Secciones" });
    expect(bottom).toHaveClass("lg:hidden");
    expect(screen.getByRole("navigation", { name: "Pasos en la barra lateral" })).toHaveClass("hidden", "lg:block");
    expect(screen.getByRole("navigation", { name: "Atajos de la aplicación" })).toHaveClass("hidden", "lg:block");
    const names = screen.getAllByRole("navigation").map((n) => n.getAttribute("aria-label"));
    expect(new Set(names).size).toBe(names.length);
  });

  it("navegación inferior: Inicio y 4 pasos con etiqueta visible, aria-current y objetivo ≥ 44 px", async () => {
    mount(`/moves/${A}/budget`);
    await side();
    const bottom = within(screen.getByRole("navigation", { name: "Secciones" }));
    const links = bottom.getAllByRole("link");
    expect(links.map((l) => l.textContent)).toEqual(["Inicio", "Habitaciones", "Cajas", "Presupuesto", "Planificador"]);
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["/", `/moves/${A}/rooms`, `/moves/${A}/packing`, `/moves/${A}/budget`, `/moves/${A}/planner`]);
    expect(bottom.getByRole("link", { name: "Cajas y materiales" })).toHaveAttribute("href", `/moves/${A}/packing`); // nombre completo
    expect(links.filter((l) => l.getAttribute("aria-current") === "page").map((l) => l.textContent)).toEqual(["Presupuesto"]);
    for (const link of links) expect(link).toHaveClass("min-h-11");
  });

  it("«Datos de la mudanza» es alcanzable en móvil desde el selector (5 pestañas, no 6)", async () => {
    mount("/");
    const bottom = within(await screen.findByRole("navigation", { name: "Secciones" }));
    expect(bottom.queryByRole("link", { name: /Datos de la mudanza/ })).toBeNull();
    expect(screen.getAllByRole("link", { name: /Datos de la mudanza/ }).length).toBeGreaterThan(0); // en la barra lateral
  });

  it("Cuenta y Cerrar sesión siguen alcanzables (grupo «Principal») y el botón «Menú» en móvil", async () => {
    mount("/");
    await side();
    const group = screen.getByRole("navigation", { name: "Principal" });
    expect(within(group).getByRole("link", { name: "Cuenta" })).toHaveAttribute("href", "/account");
    expect(within(group).getByRole("button", { name: "Cerrar sesión" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Menú" })).toHaveClass("lg:hidden");
  });

  it("sin mudanzas la navegación inferior ofrece Inicio y Mis mudanzas, y no hay lista de pasos", async () => {
    server.use(http.get(`${ORIGIN}/api/v1/moves`, () => HttpResponse.json([])));
    mount("/");
    const bottom = within(await screen.findByRole("navigation", { name: "Secciones" }));
    await waitFor(() => expect(bottom.getAllByRole("link").map((l) => l.textContent)).toEqual(["Inicio", "Mis mudanzas"]));
    expect(screen.queryByRole("navigation", { name: "Pasos en la barra lateral" })).toBeNull();
  });

  it("un único <main> y sin violaciones axe serious/critical", async () => {
    const { container } = mount("/");
    await side();
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("contenedor de página (spec 14g)", () => {
  it("el contenido NO se remonta al pasar de una pantalla ancha (Datos) a una de lectura (Habitaciones): se conserva el foco al h1 (R10.5)", async () => {
    let mounts = 0;
    function Probe() {
      useEffect(() => {
        mounts++;
      }, []);
      return <h1>Contenido</h1>;
    }
    nav.pathname = `/moves/${A}/details`;
    const app = createApp();
    apps.push(app);
    const tree = () => (
      <AppProvider app={app}>
        <NavigationGuardProvider>
          <AppShell>
            <Probe />
          </AppShell>
        </NavigationGuardProvider>
      </AppProvider>
    );
    const view = render(tree());
    await screen.findByRole("navigation", { name: "Secciones" });
    const main = screen.getByRole("main");
    expect(main).toHaveClass("mx-auto", "max-w-[2560px]"); // el propio <main> es fluido
    const before = mounts;
    nav.pathname = `/moves/${A}/rooms`;
    view.rerender(tree());
    expect(screen.getByRole("main").querySelector("h1")).toBeInTheDocument();
    expect(mounts).toBe(before); // el mismo árbol: no hay remontaje
  });
});
