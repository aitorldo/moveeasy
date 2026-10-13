import { describe, expect, it } from "vitest";

import { buildBreadcrumbs, parseRoute } from "./breadcrumbs";

const M = "11111111-1111-4111-8111-111111111111";
const R = "55555555-5555-4555-8555-555555555555";

describe("parseRoute", () => {
  it.each([
    ["/", { moveId: null, step: null, roomId: null }],
    ["/account", { moveId: null, step: null, roomId: null }],
    ["/moves", { moveId: null, step: null, roomId: null }],
    [`/moves/${M}`, { moveId: M, step: null, roomId: null }],
    [`/moves/${M}/rooms`, { moveId: M, step: "rooms", roomId: null }],
    [`/moves/${M}/packing`, { moveId: M, step: "packing", roomId: null }],
    [`/moves/${M}/budget`, { moveId: M, step: "budget", roomId: null }],
    [`/moves/${M}/planner`, { moveId: M, step: "planner", roomId: null }],
    [`/moves/${M}/rooms/${R}`, { moveId: M, step: "rooms", roomId: R }],
    [`/moves/${M}/budget/`, { moveId: M, step: "budget", roomId: null }],
  ])("%s", (path, expected) => {
    expect(parseRoute(path)).toEqual(expected);
  });

  it("A01: un segmento que no es UUID no se toma como id de mudanza", () => {
    expect(parseRoute("/moves/..%2f..")).toEqual({ moveId: null, step: null, roomId: null });
    expect(parseRoute("/moves/abc/budget").moveId).toBeNull();
  });

  it("una ruta desconocida bajo una mudanza no inventa paso", () => {
    expect(parseRoute(`/moves/${M}/otra`)).toEqual({ moveId: M, step: null, roomId: null });
  });
});

describe("buildBreadcrumbs: R5.6 / R10.4", () => {
  const names = { moveName: "Piso Madrid", roomName: "Salón" };

  it("fuera de una mudanza no hay migas", () => {
    expect(buildBreadcrumbs(parseRoute("/account"), names)).toEqual({ items: [], short: null });
    expect(buildBreadcrumbs(parseRoute("/moves"), names)).toEqual({ items: [], short: null });
  });

  it("R5.6: ruta de mudanza → Mudanzas › {mudanza}; la última sin enlace", () => {
    const { items, short } = buildBreadcrumbs(parseRoute(`/moves/${M}`), names);
    expect(items).toEqual([
      { label: "Mudanzas", href: "/moves" },
      { label: "Piso Madrid", href: null },
    ]);
    expect(short).toEqual({ label: "Mudanzas", href: "/moves" });
  });

  it("R5.6: ruta de paso → Mudanzas › {mudanza} › {paso}", () => {
    const { items, short } = buildBreadcrumbs(parseRoute(`/moves/${M}/budget`), names);
    expect(items).toEqual([
      { label: "Mudanzas", href: "/moves" },
      { label: "Piso Madrid", href: `/moves/${M}` },
      { label: "Presupuesto", href: null },
    ]);
    expect(short).toEqual({ label: "Piso Madrid", href: `/moves/${M}` });
  });

  it.each([
    ["packing", "Cajas y materiales"],
    ["planner", "Planificador"],
    ["rooms", "Habitaciones"],
  ])("el paso %s se llama «%s»", (step, label) => {
    const { items } = buildBreadcrumbs(parseRoute(`/moves/${M}/${step}`), names);
    expect(items.at(-1)).toEqual({ label, href: null });
  });

  it("R5.6: ruta de habitación → Mudanzas › {mudanza} › Habitaciones › {habitación}", () => {
    const { items, short } = buildBreadcrumbs(parseRoute(`/moves/${M}/rooms/${R}`), names);
    expect(items.map((i) => i.label)).toEqual(["Mudanzas", "Piso Madrid", "Habitaciones", "Salón"]);
    expect(items.map((i) => i.href)).toEqual(["/moves", `/moves/${M}`, `/moves/${M}/rooms`, null]);
    expect(short).toEqual({ label: "Piso Madrid", href: `/moves/${M}` });
  });

  it("solo la última miga carece de enlace", () => {
    const { items } = buildBreadcrumbs(parseRoute(`/moves/${M}/rooms/${R}`), names);
    expect(items.slice(0, -1).every((i) => i.href !== null)).toBe(true);
    expect(items.at(-1)?.href).toBeNull();
  });

  it("nombres aún no cargados: etiquetas genéricas, nunca «undefined»", () => {
    const { items } = buildBreadcrumbs(parseRoute(`/moves/${M}/rooms/${R}`), { moveName: null, roomName: null });
    expect(items.map((i) => i.label)).toEqual(["Mudanzas", "Mudanza", "Habitaciones", "Habitación"]);
  });

  it("CL10: un nombre muy largo se conserva entero (la UI lo trunca con CSS y lo ofrece en el tooltip)", () => {
    const long = "M".repeat(200);
    const { items, short } = buildBreadcrumbs(parseRoute(`/moves/${M}/planner`), { moveName: long, roomName: null });
    expect(items[1]?.label).toBe(long);
    expect(short?.label).toBe(long);
  });

  it("A03: el texto se devuelve tal cual (sin HTML ni escapado propio): lo escapa React al pintarlo", () => {
    const evil = `<img src=x onerror=alert(1)>`;
    const { items } = buildBreadcrumbs(parseRoute(`/moves/${M}/packing`), { moveName: evil, roomName: null });
    expect(items[1]?.label).toBe(evil);
  });
});

describe("Datos de la mudanza (spec 13 D6): una pantalla de la mudanza, no un quinto paso", () => {
  it("parseRoute la reconoce sin inventar un paso", () => {
    expect(parseRoute(`/moves/${M}/details`)).toEqual({ moveId: M, step: null, roomId: null, details: true });
  });

  it("migas «Mudanzas › {mudanza} › Datos de la mudanza» y, en móvil, «‹ {mudanza}»", () => {
    const crumbs = buildBreadcrumbs(parseRoute(`/moves/${M}/details`), { moveName: "Piso", roomName: null });
    expect(crumbs.items).toEqual([
      { label: "Mudanzas", href: "/moves" },
      { label: "Piso", href: `/moves/${M}` },
      { label: "Datos de la mudanza", href: null },
    ]);
    expect(crumbs.short).toEqual({ label: "Piso", href: `/moves/${M}` });
  });
});
