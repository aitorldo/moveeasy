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
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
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
    expect(await screen.findByRole("table", { name: /comparación de los tres escenarios/i })).toBeInTheDocument();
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
    expect(await screen.findByRole("table", { name: /comparación/i })).toBeInTheDocument();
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
    await screen.findByRole("table", { name: /comparación/i });
    expect(calls.budgets).toBe(1);
  });

  it("borrar los datos pide confirmación, deja el formulario por defecto y NO borra los datos de la mudanza", async () => {
    const u = user();
    state.inputs = stored({ diy_helpers: 2 });
    view();
    await screen.findByRole("table", { name: /comparación/i });
    await u.click(screen.getByRole("button", { name: /borrar los datos del presupuesto/i }));
    expect(await screen.findByText(/los datos de la mudanza \(fecha, origen y destino\)/i)).toBeInTheDocument();
    await u.click(await screen.findByRole("button", { name: /^borrar$/i }));
    await waitFor(() => expect(calls.deletes).toBe(1));
    await waitFor(() => expect(screen.queryByRole("table")).not.toBeInTheDocument());
    expect(await screen.findByLabelText(/^ayudantes \(por tu cuenta\)/i)).toHaveValue("0");
    expect(screen.getByRole("region", { name: "Datos de la mudanza" })).toHaveTextContent("Madrid (Madrid)");
  });
});

describe("elegir un escenario (spec 13 §7.2; AC §12-2 y §12-4)", () => {
  const rowOf = (name: RegExp) => screen.getByRole("rowheader", { name });

  it("«Elegir este escenario» guarda la elección con PATCH, la marca como «Elegido» y no recalcula ni cambia importes", async () => {
    const u = user();
    state.inputs = stored();
    view();
    const table = await screen.findByRole("table", { name: /comparación/i });
    const amounts = () => within(table).getAllByRole("cell").map((c) => c.textContent);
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
    await screen.findByRole("table", { name: /comparación/i });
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
    await screen.findByRole("table", { name: /comparación/i });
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
    await screen.findByRole("table", { name: /comparación/i });
    server.use(http.patch(`${API}/moves/11111111-1111-4111-8111-111111111111/profile`, () => HttpResponse.json(errorBody(code), { status: 422 })));
    await u.click(screen.getByRole("button", { name: /Elegir este escenario: Por tu cuenta/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(text);
    expect(screen.queryByText("Elegido")).not.toBeInTheDocument();
  });

  it("sin violaciones graves de accesibilidad (axe) con un escenario elegido", async () => {
    state.inputs = stored();
    state.profile = profile({ chosen_scenario: "company_transport", effective_moving_mode: "company" });
    const { container } = view();
    await screen.findByRole("table", { name: /comparación/i });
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
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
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
    const table = await screen.findByRole("table", { name: /comparación de los tres escenarios/i });
    return { table, ...rendered };
  }

  it("tabla comparativa con caption, cabeceras con scope y valores en texto", async () => {
    const { table } = await result();
    expect(within(table).getAllByRole("columnheader").map((h) => h.getAttribute("scope"))).toEqual(["col", "col", "col"]);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    for (const row of rows) expect(within(row).getByRole("rowheader")).toHaveAttribute("scope", "row");
    expect(within(rows[0] as HTMLElement).getByRole("rowheader")).toHaveTextContent("Empresa con embalaje");
    expect(within(rows[0] as HTMLElement).getByText(/de 900 € a 1\.?200 €/)).toBeInTheDocument();
    expect(within(rows[0] as HTMLElement).getByText(/990 €/)).toBeInTheDocument();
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

  it("desglose desplegable por escenario con supuestos y lo que más pesa", async () => {
    const u = user();
    await result();
    const summary = screen.getByText(/desglose de «empresa con embalaje»/i);
    await u.click(summary);
    expect(await screen.findByRole("table", { name: /desglose del escenario empresa con embalaje/i })).toBeInTheDocument();
    expect(screen.getAllByText(/lo que más pesa/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/no incluye seguro adicional/i)).toBeInTheDocument();
  });

  it("el escenario por tu cuenta muestra solo la columna típica y avisa de que la furgoneta puede cambiar", async () => {
    const u = user();
    await result();
    await u.click(screen.getByText(/desglose de «por tu cuenta»/i));
    const diy = await screen.findByRole("table", { name: /desglose del escenario por tu cuenta/i });
    expect(within(diy).queryByRole("columnheader", { name: /rango/i })).not.toBeInTheDocument();
    expect(screen.getByText(/la furgoneta elegida puede cambiar según el caso/i)).toBeInTheDocument();
  });

  it("nota de redondeo cuando el servidor la marca", async () => {
    const u = user();
    await result();
    await u.click(screen.getByText(/desglose de «empresa solo transporte»/i));
    expect(await screen.findByText(/las cifras están redondeadas/i)).toBeInTheDocument();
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
