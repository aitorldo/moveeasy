/** Pantalla del presupuesto (spec 11 §11; AC-02, AC-12, AC-13, AC-14; caso 17). */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse, delay } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Budget, BudgetInputs, Municipality, MoveProfile } from "@/lib/api/types";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderMovePage, resetNav, router } from "@/test/helpers";
import { emptyProfile, server } from "@/test/server";
import { BudgetPage } from "./budget-page";

const MADRID: Municipality = { ine_code: "28079", name: "Madrid", province_name: "Madrid", autonomous_community: "Comunidad de Madrid" };
const CORUNA: Municipality = { ine_code: "15030", name: "A Coruña", province_name: "A Coruña", autonomous_community: "Galicia" };
const BCN: Municipality = { ine_code: "08019", name: "Barcelona", province_name: "Barcelona", autonomous_community: "Cataluña" };
const ALL = [MADRID, CORUNA, BCN];

const norm = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

const stored = (over: Partial<BudgetInputs> = {}): BudgetInputs => ({
  origin_municipality: "28079", destination_municipality: "08019", origin: MADRID, destination: BCN,
  origin_floor: 3, destination_floor: 0, origin_elevator: "no", destination_elevator: "yes",
  distance_km_override: null, needs_disassembly_assembly: false, diy_helpers: 0, diy_helpers_paid: false,
  created_at: "2026-10-12T10:00:00Z", updated_at: "2026-10-12T10:00:00Z", ...over,
});

const budget = (over: Partial<Budget> = {}): Budget => ({
  tariff_version: 1, tariff_collected_from: "2026-09-01", tariff_collected_to: "2026-09-20", stale: false,
  context: {
    volume_m3: { min: "18.00", typical: "20.00", max: "22.00" }, quantities: { caja_pequena: 10 },
    fragile_boxes: 6, distance: { km_used: 630, source: "estimated", band: "b800" }, price_zone: "28",
  },
  scenarios: [
    {
      id: "company_full", available: true, reason: null, total: { min: 90000, typical: 99000, max: 120000 },
      breakdown: [
        { key: "base", label: "Transporte y mano de obra", typical: 50000, min: 45000, max: 60000 },
        { key: "packing", label: "Embalaje y materiales", typical: 24000, min: 20000, max: 30000 },
      ],
      assumptions: [{ key: "insurance", text: "No incluye seguro adicional de la mercancía." }],
      main_driver: "base", rounding_note: false,
    },
    {
      id: "company_transport", available: true, reason: null, total: { min: 70000, typical: 87000, max: 100000 },
      breakdown: [{ key: "base", label: "Transporte y mano de obra", typical: 50000, min: 45000, max: 60000 }],
      assumptions: [{ key: "furniture_protection", text: "La empresa aporta la protección de los muebles." }],
      main_driver: "base", rounding_note: true,
    },
    {
      id: "diy", available: true, reason: null, total: { min: 30000, typical: 41000, max: 55000 },
      breakdown: [{ key: "van", label: "Alquiler de furgoneta", typical: 21000, min: null, max: null }],
      assumptions: [{ key: "van", text: "Furgoneta elegida para el caso típico: van_medium." }],
      main_driver: "van", rounding_note: false,
    },
  ],
  warnings: ["DISTANCE_ESTIMATED", "TARIFF_SYNTHETIC"], unpriced_materials: ["etiqueta", "rotulador"],
  disclaimer: "Estimación orientativa y no vinculante. Los importes incluyen IVA.",
  geo_attribution: "Municipios: selección propia del TFM. El catálogo completo usará el Nomenclátor del CNIG/IGN (CC BY 4.0).",
  ...over,
});

/** Perfil de la mudanza (spec 13) con origen y destino: lo que lee la pantalla del presupuesto */
const profile = (over: Partial<MoveProfile> = {}): MoveProfile => ({
  ...emptyProfile("11111111-1111-4111-8111-111111111111"),
  origin: { municipality: MADRID, floor: 3, elevator: "no" },
  destination: { municipality: BCN, floor: 0, elevator: "yes" },
  municipality_changed: true,
  updated_at: "2026-10-12T10:00:00Z",
  ...over,
});

interface Calls { puts: unknown[]; patches: unknown[]; budgets: number; deletes: number; searches: string[] }
let calls: Calls;
let state: { inputs: BudgetInputs | null; budgetResponse: () => Response | Promise<Response>; rooms: number; profile: MoveProfile };

const goodBudget = () => HttpResponse.json(budget());

beforeEach(() => {
  resetNav();
  calls = { puts: [], patches: [], budgets: 0, deletes: 0, searches: [] };
  state = { inputs: null, budgetResponse: goodBudget, rooms: 2, profile: profile() };
  const base = `${API}/moves/11111111-1111-4111-8111-111111111111`;
  server.use(
    http.get(base, () =>
      HttpResponse.json({
        id: "11111111-1111-4111-8111-111111111111", name: "Mi mudanza", move_date: null, created_at: "x", updated_at: "x", total_volume_m3: "20", pending_review: 0,
        rooms: Array.from({ length: state.rooms }, (_, i) => ({ id: `r${i}`, name: `Hab ${i}` })),
      }),
    ),
    http.get(`${base}/profile`, () => HttpResponse.json(state.profile)),
    http.patch(`${base}/profile`, async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      calls.patches.push(body);
      if ("chosen_scenario" in body) {
        const id = body.chosen_scenario as MoveProfile["chosen_scenario"];
        const mode = id === "diy" ? "self" : id ? "company" : null;
        state.profile = { ...state.profile, chosen_scenario: id, effective_moving_mode: mode };
      }
      return HttpResponse.json(state.profile);
    }),
    http.get(`${base}/budget/inputs`, () =>
      state.inputs ? HttpResponse.json(state.inputs) : HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 }),
    ),
    http.put(`${base}/budget/inputs`, async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      calls.puts.push(body);
      state.inputs = stored({
        origin_municipality: String(body.origin_municipality), destination_municipality: String(body.destination_municipality),
        origin: ALL.find((m) => m.ine_code === body.origin_municipality) ?? null,
        destination: ALL.find((m) => m.ine_code === body.destination_municipality) ?? null,
        origin_floor: Number(body.origin_floor), updated_at: "2026-10-12T11:00:00Z",
      });
      return HttpResponse.json(state.inputs, { status: 201 });
    }),
    http.delete(`${base}/budget/inputs`, () => {
      calls.deletes++;
      state.inputs = null;
      return new HttpResponse(null, { status: 204 });
    }),
    http.get(`${base}/budget`, async () => {
      calls.budgets++;
      return state.budgetResponse();
    }),
    http.get(`${API}/geo/municipalities`, ({ request }) => {
      const q = new URL(request.url).searchParams.get("q") ?? "";
      calls.searches.push(q);
      return HttpResponse.json(ALL.filter((m) => norm(m.name).includes(norm(q))));
    }),
  );
});
afterEach(() => {
  vi.unstubAllEnvs();
  apps.splice(0).forEach((a) => a.session.dispose());
});

const user = () => userEvent.setup();
const view = () => renderMovePage(<BudgetPage moveId="11111111-1111-4111-8111-111111111111" />, "11111111-1111-4111-8111-111111111111");

describe("mudanza inexistente o ajena (AC-06, R5.9)", () => {
  it("404 de la mudanza: «Mudanza no encontrada» con enlace a la lista, sin redirigir", async () => {
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    view();
    expect(await screen.findByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver mis mudanzas" })).toHaveAttribute("href", "/moves");
    expect(router.replace).not.toHaveBeenCalled();
  });
});

describe("formulario y flujo", () => {
  it("sin datos guardados muestra el formulario (solo servicios y distancia), sin resultado y sin pedir el presupuesto", async () => {
    view();
    expect(await screen.findByRole("form", { name: /datos del presupuesto/i })).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: /comparación/i })).not.toBeInTheDocument();
    expect(calls.budgets).toBe(0);
    // Origen y destino ya no se preguntan aquí (spec 13 §7.2): solo se resumen, con «Editar datos»
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/planta de origen/i)).not.toBeInTheDocument();
    const card = screen.getByRole("region", { name: "Datos de la mudanza" });
    expect(card).toHaveTextContent("Madrid (Madrid) · planta 3 · sin ascensor");
    expect(card).toHaveTextContent("Barcelona (Barcelona) · planta baja · con ascensor");
    expect(within(card).getByRole("link", { name: "Editar datos" })).toHaveAttribute(
      "href",
      "/moves/11111111-1111-4111-8111-111111111111/details?next=%2Fmoves%2F11111111-1111-4111-8111-111111111111%2Fbudget",
    );
  });

  it("sin origen o destino no se calcula: estado vacío con enlace a «Datos de la mudanza»; los pasos no se bloquean", async () => {
    state.profile = profile({ destination: { municipality: null, floor: null, elevator: null } });
    state.inputs = stored(); // aunque hubiera entradas antiguas, falta el destino del perfil
    view();
    expect(await screen.findByRole("heading", { name: "Faltan datos para calcular" })).toBeInTheDocument();
    expect(screen.getByText(/Indica el origen y el destino de la mudanza/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir a Datos de la mudanza" })).toHaveAttribute("href", "/moves/11111111-1111-4111-8111-111111111111/details?next=%2Fmoves%2F11111111-1111-4111-8111-111111111111%2Fbudget");
    expect(screen.queryByRole("form", { name: /datos del presupuesto/i })).not.toBeInTheDocument();
    expect(calls.budgets).toBe(0);
  });

  it("valida km y ayudantes con mensajes accionables y no envía nada", async () => {
    const u = user();
    view();
    await u.type(await screen.findByLabelText(/corregir la distancia/i), "0");
    await u.clear(screen.getByLabelText(/^ayudantes \(por tu cuenta\)/i));
    await u.type(screen.getByLabelText(/^ayudantes \(por tu cuenta\)/i), "7");
    await u.click(screen.getByRole("button", { name: /guardar y calcular/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/revisa el formulario/i);
    expect(screen.getByLabelText(/corregir la distancia/i)).toHaveAccessibleDescription(/entre 1 y 3000/i);
    expect(calls.puts).toHaveLength(0);
  });

  it("guarda las entradas con los datos compartidos del perfil, calcula y muestra el resultado anunciado", async () => {
    const u = user();
    view();
    await u.type(await screen.findByLabelText(/corregir la distancia/i), "620");
    await u.click(screen.getByRole("button", { name: /guardar y calcular/i }));
    expect(await screen.findByRole("list", { name: /comparación de los tres escenarios/i })).toBeInTheDocument();
    expect(calls.puts).toEqual([
      expect.objectContaining({
        origin_municipality: "28079", destination_municipality: "08019", origin_floor: 3, destination_floor: 0,
        origin_elevator: "no", destination_elevator: "yes", distance_km_override: 620,
      }),
    ]);
    expect(calls.budgets).toBe(1);
    expect(screen.getAllByText(/presupuesto calculado/i).length).toBeGreaterThan(0);
  });

  it("con datos guardados rellena el formulario y calcula al entrar (siempre desde el plan actual)", async () => {
    state.inputs = stored({ diy_helpers: 2 });
    view();
    expect(await screen.findByRole("list", { name: /comparación/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/^ayudantes \(por tu cuenta\)/i)).toHaveValue("2");
    expect(calls.budgets).toBe(1);
  });

  it("el botón se bloquea mientras calcula (sin dobles envíos)", async () => {
    state.inputs = stored();
    state.budgetResponse = async () => {
      await delay(150);
      return goodBudget();
    };
    view();
    const button = await screen.findByRole("button", { name: /calculando/i });
    expect(button).toBeDisabled();
    await screen.findByRole("list", { name: /comparación/i });
    expect(calls.budgets).toBe(1);
  });

  it("borrar los datos pide confirmación, deja el formulario por defecto y NO borra los datos de la mudanza", async () => {
    const u = user();
    state.inputs = stored({ diy_helpers: 2 });
    view();
    await screen.findByRole("list", { name: /comparación/i });
    await u.click(screen.getByRole("button", { name: /borrar los datos del presupuesto/i }));
    expect(await screen.findByText(/los datos de la mudanza \(fecha, origen y destino\)/i)).toBeInTheDocument();
    await u.click(await screen.findByRole("button", { name: /^borrar$/i }));
    await waitFor(() => expect(calls.deletes).toBe(1));
    await waitFor(() => expect(screen.queryByRole("list", { name: /comparación/i })).not.toBeInTheDocument());
    expect(await screen.findByLabelText(/^ayudantes \(por tu cuenta\)/i)).toHaveValue("0");
    expect(screen.getByRole("region", { name: "Datos de la mudanza" })).toHaveTextContent("Madrid (Madrid)");
  });
});

describe("elegir un escenario (spec 13 §7.2; AC §12-2 y §12-4)", () => {
  // 14j: la fila de la tabla comparativa pasa a ser una tarjeta (li) con el nombre del escenario en un h3
  const rowOf = (name: RegExp) => screen.getByRole("heading", { level: 3, name }).closest("li") as HTMLElement;

  it("«Elegir este escenario» guarda la elección con PATCH, la marca como «Elegido» y no recalcula ni cambia importes", async () => {
    const u = user();
    state.inputs = stored();
    view();
    const table = await screen.findByRole("list", { name: /comparación/i });
    const amounts = () => within(table).getAllByText(/€/).map((c) => c.textContent);
    const before = amounts();
    expect(calls.budgets).toBe(1);
    await u.click(screen.getByRole("button", { name: /Elegir este escenario: Por tu cuenta/ }));
    await waitFor(() => expect(calls.patches).toEqual([{ chosen_scenario: "diy" }]));
    expect(await screen.findByText(/Escenario elegido\. Los importes no cambian\. Por tu cuenta\./)).toBeInTheDocument();
    expect(rowOf(/Por tu cuenta/)).toHaveTextContent("Elegido");
    expect(screen.getByRole("button", { name: /Quitar elección: Por tu cuenta/ })).toBeInTheDocument();
    expect(amounts()).toEqual(before); // ni un importe cambia
    expect(calls.budgets).toBe(1); // elegir no vuelve a calcular
    expect(calls.puts).toHaveLength(0);
  });

  it("cambiar de escenario y «Quitar elección»", async () => {
    const u = user();
    state.inputs = stored();
    state.profile = profile({ chosen_scenario: "diy", effective_moving_mode: "self" });
    view();
    await screen.findByRole("list", { name: /comparación/i });
    expect(rowOf(/Por tu cuenta/)).toHaveTextContent("Elegido");
    await u.click(screen.getByRole("button", { name: /Elegir este escenario: Empresa con embalaje/ }));
    await waitFor(() => expect(rowOf(/Empresa con embalaje/)).toHaveTextContent("Elegido"));
    expect(rowOf(/Por tu cuenta/)).not.toHaveTextContent("Elegido");
    await u.click(screen.getByRole("button", { name: /Quitar elección: Empresa con embalaje/ }));
    expect(await screen.findByText(/Elección quitada\. Los importes no cambian\./)).toBeInTheDocument();
    expect(calls.patches).toEqual([{ chosen_scenario: "company_full" }, { chosen_scenario: null }]);
    expect(screen.queryByText("Elegido")).not.toBeInTheDocument();
  });

  it("un escenario no disponible no se puede elegir", async () => {
    const base = budget();
    base.scenarios[2] = { id: "diy", available: false, reason: "DIY_NOT_REASONABLE", total: null, breakdown: [], assumptions: [], main_driver: null, rounding_note: false };
    state.budgetResponse = () => HttpResponse.json(base);
    state.inputs = stored();
    view();
    await screen.findByRole("list", { name: /comparación/i });
    expect(screen.queryByRole("button", { name: /Elegir este escenario: Por tu cuenta/ })).not.toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /Elegir este escenario/ })).toHaveLength(2);
  });

  it.each([
    ["INVALID_SCENARIO", /escenario elegido no es válido/i],
    ["RATE_LIMITED", /demasiados intentos/i],
  ])("error %s al guardar la elección: mensaje en español y nada marcado", async (code, text) => {
    const u = user();
    state.inputs = stored();
    view();
    await screen.findByRole("list", { name: /comparación/i });
    server.use(http.patch(`${API}/moves/11111111-1111-4111-8111-111111111111/profile`, () => HttpResponse.json(errorBody(code), { status: 422 })));
    await u.click(screen.getByRole("button", { name: /Elegir este escenario: Por tu cuenta/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(text);
    expect(screen.queryByText("Elegido")).not.toBeInTheDocument();
  });

  it("sin violaciones graves de accesibilidad (axe) con un escenario elegido", async () => {
    state.inputs = stored();
    state.profile = profile({ chosen_scenario: "company_transport", effective_moving_mode: "company" });
    const { container } = view();
    await screen.findByRole("list", { name: /comparación/i });
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("estados (caso 17)", () => {
  it("sin inventario: mensaje accionable con enlace para añadir habitaciones", async () => {
    state.inputs = stored();
    state.budgetResponse = () => HttpResponse.json(errorBody("NO_INVENTORY"), { status: 409 });
    view();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/aún no hay inventario/i);
    expect(within(alert).getByRole("link", { name: /añadir o analizar habitaciones/i })).toHaveAttribute("href", "/moves/11111111-1111-4111-8111-111111111111/rooms");
    expect(screen.queryByRole("list", { name: /comparación/i })).not.toBeInTheDocument();
  });

  it("mudanza no soportada: mensaje que remite a pedir presupuestos a empresas", async () => {
    state.inputs = stored();
    state.budgetResponse = () => HttpResponse.json({ error: { code: "ESTIMATE_NOT_SUPPORTED", message: "x", details: { reason: "OUTSIDE_PENINSULA" } } }, { status: 422 });
    view();
    expect(await screen.findByRole("alert")).toHaveTextContent(/pide presupuestos a empresas de mudanzas/i);
  });

  it("presupuesto no disponible (sin tarifario): mensaje claro", async () => {
    state.inputs = stored();
    state.budgetResponse = () => HttpResponse.json(errorBody("BUDGET_UNAVAILABLE"), { status: 503 });
    view();
    expect(await screen.findByRole("alert")).toHaveTextContent(/no está disponible/i);
  });

  it("429: cuenta atrás en el botón y mensaje de espera", async () => {
    state.inputs = stored();
    state.budgetResponse = () => HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429, headers: { "retry-after": "20" } });
    view();
    expect(await screen.findByRole("alert")).toHaveTextContent(/demasiados intentos/i);
    expect(screen.getByRole("button", { name: /espera 20 s/i })).toBeDisabled();
  });

  it("error de carga de las entradas: reintentar", async () => {
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111/budget/inputs`, () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 })));
    view();
    expect(await screen.findByRole("alert")).toHaveTextContent(/no está disponible/i);
    expect(screen.getByRole("button", { name: /reintentar/i })).toBeInTheDocument();
  });
});

describe("resultado (AC-04, AC-10, AC-12, AC-13)", () => {
  async function result() {
    state.inputs = stored();
    const rendered = view();
    const table = await screen.findByRole("list", { name: /comparación de los tres escenarios/i });
    return { table, ...rendered };
  }

  it("comparación de los tres escenarios como tarjetas (lista con nombre) con rango y total típico en texto", async () => {
    const { table } = await result();
    // 14j: la tabla comparativa (caption, cabeceras con scope) pasa a una lista de tarjetas con el mismo nombre accesible
    const cards = Array.from(table.children) as HTMLElement[];
    expect(cards).toHaveLength(3);
    expect(within(cards[0]!).getByRole("heading", { level: 3 })).toHaveTextContent("Empresa con embalaje");
    expect(within(cards[0]!).getByText(/de 900 € a 1\.?200 €/)).toBeInTheDocument();
    expect(within(cards[0]!).getByText("Rango estimado")).toBeInTheDocument();
    expect(within(cards[0]!).getByText(/Total típico/)).toHaveTextContent(/990 €/);
  });

  it("avisos con icono y texto, volumen con su origen, distancia aproximada y enlace al inventario", async () => {
    await result();
    expect(screen.getByText(/la distancia es aproximada/i)).toBeInTheDocument();
    expect(screen.getByText(/datos de prueba: los importes no son reales/i)).toBeInTheDocument();
    expect(screen.getByText(/20 m³/)).toBeInTheDocument();
    expect(screen.getByText(/a partir de tus 2 habitaciones/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /revisar el inventario/i })).toHaveAttribute("href", "/moves/11111111-1111-4111-8111-111111111111/rooms");
    expect(screen.getByText(/\(aproximada\)/)).toBeInTheDocument();
  });

  it("desglose por escenario (desplegable, abierto por defecto) con supuestos y lo que más pesa", async () => {
    const u = user();
    await result();
    const summary = screen.getByText(/desglose de «empresa con embalaje»/i);
    // 14j: el <details> sigue siendo un desplegable, pero abierto (antes cerrado) y con partidas en lista en vez de tabla
    const details = summary.closest("details") as HTMLDetailsElement;
    expect(details.open).toBe(true);
    expect(await screen.findByRole("list", { name: /desglose del escenario empresa con embalaje/i })).toBeInTheDocument();
    expect(screen.getAllByText(/lo que más pesa/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/no incluye seguro adicional/i)).toBeInTheDocument();
    await u.click(summary);
    expect(details.open).toBe(false);
  });

  it("el escenario por tu cuenta muestra solo el caso típico y avisa de que la furgoneta puede cambiar", async () => {
    await result();
    const diy = await screen.findByRole("list", { name: /desglose del escenario por tu cuenta/i });
    // 14j: sin la columna «Rango» (antes columnheader): ninguna partida lleva un rango «de X a Y»
    expect(within(diy).queryByText(/^de .* a /)).not.toBeInTheDocument();
    expect(within(diy).getAllByText(/Caso típico/).length).toBeGreaterThan(0);
    expect(screen.getByText(/la furgoneta elegida puede cambiar según el caso/i)).toBeInTheDocument();
  });

  it("nota de redondeo cuando el servidor la marca", async () => {
    await result();
    expect(await screen.findByText(/las cifras están redondeadas/i)).toBeInTheDocument(); // el desglose ya viene abierto (14j)
  });

  it("aviso legal, versión y fechas de los datos, materiales sin precio y atribución al IGN/CNIG", async () => {
    await result();
    expect(screen.getByText(/estimación orientativa y no vinculante/i)).toBeInTheDocument();
    expect(screen.getByText(/versión del tarifario: 1; datos recogidos entre el 1 de septiembre de 2026 y el 20 de septiembre de 2026/i)).toBeInTheDocument();
    expect(screen.getByText(/no incluye: etiquetas, rotuladores/i)).toBeInTheDocument();
    expect(screen.getByText(/selección propia del TFM.*CNIG\/IGN/i)).toBeInTheDocument();
  });

  it("tarifario antiguo: aviso visible", async () => {
    state.budgetResponse = () => HttpResponse.json(budget({ stale: true, warnings: ["TARIFF_STALE"] }));
    await result();
    expect(screen.getByText(/los precios de referencia son antiguos/i)).toBeInTheDocument();
  });

  it("escenario no disponible: motivo en texto y sin importes", async () => {
    const base = budget();
    base.scenarios[2] = { id: "diy", available: false, reason: "DIY_NOT_REASONABLE", total: null, breakdown: [], assumptions: [], main_driver: null, rounding_note: false };
    state.budgetResponse = () => HttpResponse.json(base);
    await result();
    expect(screen.getByText(/con este volumen no es razonable hacerlo por tu cuenta/i)).toBeInTheDocument();
    expect(screen.queryByText(/desglose de «por tu cuenta»/i)).not.toBeInTheDocument();
  });

  it("el foco pasa al título del resultado al calcular", async () => {
    await result();
    await waitFor(() => expect(screen.getByRole("heading", { name: /resultado del presupuesto/i })).toHaveFocus());
  });

  it("sin violaciones graves de accesibilidad (axe), con y sin resultado", async () => {
    const { container } = await result();
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("el formulario vacío tampoco tiene violaciones graves (axe)", async () => {
    const { container } = view();
    await screen.findByRole("form", { name: /datos del presupuesto/i });
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("el estado vacío (sin origen ni destino) tampoco tiene violaciones graves (axe)", async () => {
    state.profile = profile({ origin: { municipality: null, floor: null, elevator: null }, destination: { municipality: null, floor: null, elevator: null } });
    const { container } = view();
    await screen.findByRole("heading", { name: "Faltan datos para calcular" });
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("mapa de empresas cercanas en el presupuesto (spec 11b)", () => {
  it("con datos guardados ofrece el mapa del municipio y provincia de origen, sin cambiar el resultado", async () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "K");
    state.inputs = stored();
    const { container } = view();
    expect(await screen.findByRole("heading", { name: "Resultado del presupuesto" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Empresas cercanas" })).toBeInTheDocument();
    expect(container.querySelector("iframe")).toBeNull();
    expect(screen.getByRole("link", { name: /Abrir en Google Maps/ }).getAttribute("href")).toContain("en%20Madrid%2C%20Madrid");
    expect(calls.budgets).toBe(1);
  });

  it("sin datos guardados (sin municipio de origen) muestra el mensaje y no hay mapa", async () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "K");
    state.profile = profile({ origin: { municipality: null, floor: null, elevator: null } });
    const { container } = view();
    expect(await screen.findByText("Indica el municipio de origen para ver empresas cercanas")).toBeInTheDocument();
    expect(container.querySelector("iframe")).toBeNull();
  });
});

describe("rediseño 14j: tarjetas de origen y destino, formulario y escenarios", () => {
  it("14j §3.3: origen y destino en dos bloques de solo lectura con flecha decorativa y «Editar datos» (mismos textos)", async () => {
    state.inputs = stored();
    view();
    const card = await screen.findByRole("region", { name: "Datos de la mudanza" });
    expect(within(card).getByText("Origen")).toBeInTheDocument();
    expect(within(card).getByText("Destino")).toBeInTheDocument();
    expect(card).toHaveTextContent("Madrid (Madrid)");
    expect(card.querySelector("[aria-hidden='true'] svg")).not.toBeNull(); // flecha entre ambos, decorativa
    expect(within(card).getByRole("link", { name: "Editar datos" })).toHaveAttribute("href", expect.stringContaining("/details?next="));
  });

  it("14j §3.3: el formulario conserva sus campos (texto numérico) y «Borrar» va en la misma fila que calcular", async () => {
    state.inputs = stored();
    view();
    const form = await screen.findByRole("form", { name: /datos del presupuesto/i });
    expect(within(form).getByRole("heading", { level: 2, name: "Datos del presupuesto" })).toBeInTheDocument();
    for (const label of [/^ayudantes \(por tu cuenta\)/i, /corregir la distancia/i]) {
      const input = within(form).getByLabelText(label);
      expect(input).toHaveAttribute("inputmode", "numeric");
      expect(input).not.toHaveAttribute("type", "number");
    }
    expect(within(form).getByRole("checkbox", { name: "Necesito desmontar y montar muebles" })).toBeInTheDocument();
    expect(within(form).getByRole("checkbox", { name: "Los ayudantes son de pago" })).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: /guardar y calcular/i })).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: /borrar los datos del presupuesto/i })).toBeInTheDocument();
  });

  it("14j: sin datos guardados no hay botón de borrar", async () => {
    view();
    const form = await screen.findByRole("form", { name: /datos del presupuesto/i });
    expect(within(form).queryByRole("button", { name: /borrar los datos/i })).toBeNull();
  });

  it("14j §3.4: el elegido lleva borde de 2 px, la píldora «Elegido» (una sola vez) y «Quitar elección»", async () => {
    const u = user();
    state.inputs = stored();
    view();
    await screen.findByRole("list", { name: /comparación/i });
    await u.click(screen.getByRole("button", { name: /Elegir este escenario: Por tu cuenta/ }));
    await screen.findByText(/Escenario elegido\./);
    const card = screen.getByRole("heading", { level: 3, name: "Por tu cuenta" }).closest("li") as HTMLElement;
    expect(card).toHaveClass("border-2", "border-blue-800");
    expect(screen.getAllByText("Elegido")).toHaveLength(1);
    expect(within(card).getByRole("button", { name: /Quitar elección: Por tu cuenta/ })).toHaveTextContent("Quitar elección");
    expect(rowOfCard("Empresa con embalaje")).not.toHaveClass("border-2");
  });

  it("14j §3.4: cada tarjeta tiene su icono decorativo, el botón de elegir al final y el desglose sin tabla", async () => {
    state.inputs = stored();
    view();
    const list = await screen.findByRole("list", { name: /comparación/i });
    expect(within(list).queryByRole("table")).toBeNull();
    for (const card of Array.from(list.children) as HTMLElement[]) {
      expect(card.querySelector("h3 [aria-hidden='true'] svg")).not.toBeNull();
      expect(within(card).getByRole("button", { name: /Elegir este escenario/ })).toHaveClass("min-h-11");
    }
  });

  it("14j §3.4: un escenario no disponible atenúa la tarjeta, explica el motivo y no ofrece elegirlo", async () => {
    state.budgetResponse = () => {
      const base = budget();
      return HttpResponse.json({ ...base, scenarios: base.scenarios.map((sc) => (sc.id === "diy" ? { ...sc, available: false, reason: "volume_too_large", total: null, breakdown: [] } : sc)) });
    };
    state.inputs = stored();
    view();
    await screen.findByRole("list", { name: /comparación/i });
    const card = rowOfCard("Por tu cuenta");
    expect(card).toHaveClass("bg-slate-50");
    expect(within(card).getByText(/No disponible/)).toBeInTheDocument();
    expect(within(card).queryByRole("button")).toBeNull();
  });

  it("14j §3.2: el aviso legal sale en una caja informativa y el pie conserva versión y fechas", async () => {
    state.inputs = stored();
    view();
    await screen.findByRole("list", { name: /comparación/i });
    const banner = screen.getByText(/estimación orientativa y no vinculante/i).closest("p") as HTMLElement;
    expect(banner.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByText(/versión del tarifario: 1;/i)).toBeInTheDocument();
  });

  it("14j §4: faltan origen y destino → ilustración decorativa y enlace a Datos de la mudanza; sin tarjeta lateral inventada", async () => {
    state.profile = profile({ origin: { municipality: null, floor: null, elevator: null }, destination: { municipality: null, floor: null, elevator: null } });
    const { container } = view();
    await screen.findByRole("heading", { name: "Faltan datos para calcular" });
    const img = container.querySelector("img");
    expect(img).toHaveAttribute("src", "/images/renders/empty-state.webp");
    expect(img).toHaveAttribute("alt", "");
    expect(screen.queryByText(/Elige cómo te mudas/)).toBeNull();
  });
});

describe("datos de entrada plegables (petición del autor)", () => {
  it("con datos informados se pueden ocultar y mostrar; plegado enseña origen y destino en una línea", async () => {
    const u = user();
    state.inputs = stored();
    view();
    const hide = await screen.findByRole("button", { name: "Ocultar datos" });
    expect(hide).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("form", { name: /datos del presupuesto/i })).toBeInTheDocument();
    await u.click(hide);
    expect(screen.queryByRole("form", { name: /datos del presupuesto/i })).toBeNull();
    expect(screen.queryByRole("region", { name: "Datos de la mudanza" })).toBeNull();
    const show = screen.getByRole("button", { name: "Mostrar datos" });
    expect(show).toHaveAttribute("aria-expanded", "false");
    expect(show.closest("div")).toHaveTextContent(/Madrid \(Madrid\).*Barcelona/);
    await u.click(show);
    expect(await screen.findByRole("form", { name: /datos del presupuesto/i })).toBeInTheDocument();
  });

  it("al plegar y volver a abrir se conserva lo escrito en el formulario", async () => {
    const u = user();
    state.inputs = stored();
    view();
    await u.type(await screen.findByLabelText(/corregir la distancia/i), "620");
    await u.click(screen.getByRole("button", { name: "Ocultar datos" }));
    await u.click(screen.getByRole("button", { name: "Mostrar datos" }));
    expect(screen.getByLabelText(/corregir la distancia/i)).toHaveValue("620");
  }, 15000); // escribe carácter a carácter: con toda la suite en paralelo puede pasar de los 5 s por defecto

  it("si ya hay un escenario elegido, entra plegado", async () => {
    state.inputs = stored();
    state.profile = profile({ chosen_scenario: "diy", effective_moving_mode: "self" });
    view();
    expect(await screen.findByRole("button", { name: "Mostrar datos" })).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("form", { name: /datos del presupuesto/i })).toBeNull();
    await screen.findByRole("list", { name: /comparación/i }); // el resultado sigue visible
  });

  it("elegir un escenario pliega los datos; quitarlo no los vuelve a abrir solo", async () => {
    const u = user();
    state.inputs = stored();
    view();
    await screen.findByRole("list", { name: /comparación/i });
    expect(screen.getByRole("form", { name: /datos del presupuesto/i })).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: /Elegir este escenario: Por tu cuenta/ }));
    await screen.findByText(/Escenario elegido\./);
    expect(screen.queryByRole("form", { name: /datos del presupuesto/i })).toBeNull();
    expect(screen.getByRole("button", { name: "Mostrar datos" })).toBeInTheDocument();
  });

  it("sin datos guardados no hay botón de plegar", async () => {
    view();
    await screen.findByRole("form", { name: /datos del presupuesto/i });
    expect(screen.queryByRole("button", { name: /(ocultar|mostrar) datos/i })).toBeNull();
  });
});

const rowOfCard = (name: string) => screen.getByRole("heading", { level: 3, name }).closest("li") as HTMLElement;
