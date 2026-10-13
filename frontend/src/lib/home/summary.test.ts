import { describe, expect, it } from "vitest";

import type { Budget, MoveDetail, MoveProfile, PackingPlan, PlannerProgress } from "@/lib/api/types";
import { budgetRange, buildMoveSummary, totalBoxes, type Block, type SummaryRaw } from "./summary";

// Spec 12 §7, AC-14, CL3-CL6, CL10, CL12: view-model de la tarjeta de resumen de Inicio.

const M = "11111111-1111-4111-8111-111111111111";
const NOW = new Date("2026-10-12T10:00:00Z");

const ok = <T>(data: T): Block<T> => ({ status: "ok", data });
const missing: Block<never> = { status: "missing" };
const failed: Block<never> = { status: "error" };

const move = (over: Partial<MoveDetail> = {}) =>
  ({
    id: M,
    name: "Piso Madrid",
    move_date: "2026-12-01",
    total_volume_m3: "12.40",
    pending_review: 0,
    rooms: [{ item_count: 5 }, { item_count: 0 }],
    ...over,
  }) as unknown as MoveDetail;

const plan = (planned = { pequena: 4, mediana: 6, grande: 2 }, buy = { pequena: 5, mediana: 7, grande: 3 }) =>
  ({ boxes_planned: planned, boxes_to_buy: buy }) as unknown as PackingPlan;

const scenario = (id: string, min: number, max: number, available = true) => ({
  id,
  available,
  reason: available ? null : "SIN_DATOS",
  total: available ? { min, typical: Math.round((min + max) / 2), max } : null,
});
const budget = (...scenarios: ReturnType<typeof scenario>[]) => ({ scenarios }) as unknown as Budget;

const progress = (over: Partial<PlannerProgress> = {}) =>
  ({ total: 20, done: 5, skipped: 0, percent_done: 25, overdue: 0, ...over }) as unknown as PlannerProgress;

const full: SummaryRaw = {
  move: ok(move()),
  plan: ok(plan()),
  budget: ok(budget(scenario("a", 90_000, 140_000), scenario("b", 60_000, 100_000))),
  progress: ok(progress()),
  hasBudgetInputs: true,
  hasPlanner: true,
};

describe("totalBoxes / budgetRange (sin fórmulas propias: solo suman lo que calcula la API)", () => {
  it("suma las cajas previstas de los tres tamaños", () => {
    expect(totalBoxes(plan())).toBe(12);
    expect(totalBoxes(plan({ pequena: 0, mediana: 0, grande: 0 }))).toBe(0);
  });

  it("rango global: mínimo más bajo y máximo más alto de los escenarios DISPONIBLES", () => {
    expect(budgetRange(budget(scenario("a", 90_000, 140_000), scenario("b", 60_000, 100_000)))).toEqual({
      min: 60_000,
      max: 140_000,
    });
    expect(budgetRange(budget(scenario("a", 90_000, 140_000), scenario("b", 1, 2, false)))).toEqual({
      min: 90_000,
      max: 140_000,
    });
  });

  it("sin escenarios disponibles: null", () => {
    expect(budgetRange(budget(scenario("a", 0, 0, false)))).toBeNull();
    expect(budgetRange(budget())).toBeNull();
  });
});

describe("buildMoveSummary: mudanza completa (AC-14)", () => {
  const s = buildMoveSummary(full, NOW);

  it("nombre, fecha y días restantes", () => {
    expect(s.name).toBe("Piso Madrid");
    expect(s.date).toEqual({ text: "1 de diciembre de 2026", daysText: "Faltan 50 días", state: "ok" });
  });

  it("volumen, pendientes, cajas, presupuesto y checklist ya formateados", () => {
    expect(s.volume).toEqual({ state: "ok", text: "12.40 m³" });
    expect(s.pending).toEqual({ state: "ok", text: "Sin objetos pendientes de revisión" });
    expect(s.boxes).toEqual({ state: "ok", text: "12 cajas" });
    expect(s.budget.state).toBe("ok");
    expect(s.budget.text.replace(/\s/g, " ")).toMatch(/^de 600 € a 1\.?400 €$/); // es-ES: espacio duro y, en 4 cifras, sin separador de miles
    expect(s.checklist).toMatchObject({ state: "ok", percent: 25, text: "5 de 20 tareas" });
  });

  it("CTA «Continuar: {paso}» con el paso recomendado (todo completado → el 4)", () => {
    expect(s.cta).toEqual({ step: "planner", label: "Continuar: Planificador", href: `/moves/${M}/planner` });
  });
});

describe("buildMoveSummary: pendientes de revisión", () => {
  it("singular y plural", () => {
    expect(buildMoveSummary({ ...full, move: ok(move({ pending_review: 1 })) }, NOW).pending.text).toBe(
      "1 objeto pendiente de revisión",
    );
    expect(buildMoveSummary({ ...full, move: ok(move({ pending_review: 3 })) }, NOW).pending.text).toBe(
      "3 objetos pendientes de revisión",
    );
  });
});

describe("buildMoveSummary: fechas (CL5, CL6)", () => {
  const withDate = (date: string | null) => buildMoveSummary({ ...full, move: ok(move({ move_date: date })) }, NOW).date;

  it("CL5: sin fecha → «Sin fecha» y sin días", () => {
    expect(withDate(null)).toEqual({ text: "Sin fecha", daysText: null, state: "none" });
  });

  it("CL6: fecha pasada → «Fecha pasada», nunca días negativos", () => {
    const d = withDate("2026-10-01");
    expect(d.daysText).toBe("Fecha pasada");
    expect(d.state).toBe("past");
    expect(JSON.stringify(d)).not.toMatch(/-\d/);
  });

  it("hoy, mañana y días", () => {
    expect(withDate("2026-10-12").daysText).toBe("Es hoy");
    expect(withDate("2026-10-13").daysText).toBe("Es mañana");
    expect(withDate("2026-10-14").daysText).toBe("Faltan 2 días");
  });
});

describe("buildMoveSummary: bloques ausentes o caídos (CL12)", () => {
  it("mudanza vacía (sin habitaciones): cajas «Pendiente», CTA a Habitaciones (CL3)", () => {
    const s = buildMoveSummary(
      { ...full, move: ok(move({ rooms: [], total_volume_m3: "0.00" })), plan: ok(plan({ pequena: 0, mediana: 0, grande: 0 })), budget: missing, progress: missing, hasBudgetInputs: false, hasPlanner: false },
      NOW,
    );
    expect(s.boxes).toEqual({ state: "pending", text: "Pendiente" });
    expect(s.cta?.step).toBe("rooms");
    expect(s.cta?.label).toBe("Continuar: Habitaciones");
  });

  it("habitaciones sin objetos (CL4): cajas pendientes y CTA a Habitaciones", () => {
    const s = buildMoveSummary(
      { ...full, move: ok(move({ rooms: [{ item_count: 0 }] as never })), plan: ok(plan({ pequena: 0, mediana: 0, grande: 0 })), budget: missing, progress: missing, hasBudgetInputs: false, hasPlanner: false },
      NOW,
    );
    expect(s.boxes.state).toBe("pending");
    expect(s.cta?.step).toBe("rooms");
  });

  it("sin presupuesto guardado (404 esperado): «Pendiente», no error; CTA al Presupuesto", () => {
    const s = buildMoveSummary({ ...full, budget: missing, progress: missing, hasBudgetInputs: false, hasPlanner: false }, NOW);
    expect(s.budget).toEqual({ state: "pending", text: "Pendiente" });
    expect(s.cta?.step).toBe("budget");
  });

  it("sin checklist (404 esperado): «Pendiente»", () => {
    const s = buildMoveSummary({ ...full, progress: missing, hasPlanner: false }, NOW);
    expect(s.checklist).toEqual({ state: "pending", text: "Pendiente", percent: null });
  });

  it("CL12: si falla el presupuesto, ese bloque dice «No disponible» y el resto sigue intacto", () => {
    const s = buildMoveSummary({ ...full, budget: failed, hasBudgetInputs: null }, NOW);
    expect(s.budget).toEqual({ state: "unavailable", text: "No disponible" });
    expect(s.boxes.state).toBe("ok");
    expect(s.checklist.state).toBe("ok");
    expect(s.volume.state).toBe("ok");
  });

  it("presupuesto con escenarios no disponibles: «No disponible»", () => {
    const s = buildMoveSummary({ ...full, budget: ok(budget(scenario("a", 0, 0, false))) }, NOW);
    expect(s.budget.state).toBe("unavailable");
  });

  it("CL12: cada bloque caído se marca por separado", () => {
    const s = buildMoveSummary({ ...full, plan: failed, progress: failed, hasPlanner: null }, NOW);
    expect(s.boxes.state).toBe("unavailable");
    expect(s.checklist).toEqual({ state: "unavailable", text: "No disponible", percent: null });
    expect(s.budget.state).toBe("ok");
  });

  it("bloques cargando: estado «loading» sin texto engañoso", () => {
    const s = buildMoveSummary({ ...full, plan: { status: "loading" }, budget: { status: "loading" }, progress: { status: "loading" } }, NOW);
    expect([s.boxes.state, s.budget.state, s.checklist.state]).toEqual(["loading", "loading", "loading"]);
  });

  it("la propia mudanza cargando: la fecha dice «Cargando…», no «No disponible»", () => {
    const s = buildMoveSummary({ ...full, move: { status: "loading" } }, NOW);
    expect(s.date.text).toBe("Cargando…");
    expect(s.volume.state).toBe("loading");
  });

  it("la propia mudanza caída: sin nombre ni CTA (la pantalla ofrece «Reintentar»)", () => {
    const s = buildMoveSummary({ ...full, move: failed }, NOW);
    expect(s.name).toBeNull();
    expect(s.cta).toBeNull();
    expect(s.volume.state).toBe("unavailable");
  });

  it("A03/CL10: el nombre se devuelve tal cual (lo escapa React) y entero (lo trunca la UI)", () => {
    const hostile = `<img src=x onerror=alert(1)>${"x".repeat(80)}`;
    expect(buildMoveSummary({ ...full, move: ok(move({ name: hostile })) }, NOW).name).toBe(hostile);
  });
});

describe("CTA = recommendedStep de la fase D (AC-14)", () => {
  it.each([
    ["con objetos pero sin presupuesto → Presupuesto", { budget: missing, progress: missing, hasBudgetInputs: false, hasPlanner: false }, "budget"],
    ["con presupuesto guardado pero sin planificador → Planificador", { progress: missing, hasPlanner: false }, "planner"],
    ["presupuesto desconocido (null) se trata como no guardado", { budget: failed, hasBudgetInputs: null, progress: missing, hasPlanner: false }, "budget"],
  ] as const)("%s", (_name, over, step) => {
    expect(buildMoveSummary({ ...full, ...over }, NOW).cta?.step).toBe(step);
  });

  it("el enlace solo se construye con un UUID válido (open redirect)", () => {
    const s = buildMoveSummary({ ...full, move: ok(move({ id: "../../evil" })) }, NOW);
    expect(s.cta?.href).toBeNull();
  });
});

describe("Inicio y el escenario elegido (spec 13 §7.5)", () => {
  const plain = (text: string) => text.replace(/\u00a0/g, " ");
  const profile = (over: Partial<MoveProfile> = {}): MoveProfile =>
    ({
      move_id: M, move_date: "2026-12-01", origin: { municipality: {} }, destination: { municipality: {} }, chosen_scenario: null, moving_mode: null,
      effective_moving_mode: null, municipality_changed: null, updated_at: null, ...over,
    }) as unknown as MoveProfile;
  const raw = (p: MoveProfile | null, b = full.budget): SummaryRaw => ({ ...full, budget: b, ...(p ? { profile: ok(p) } : {}) });

  it("con elección: «Elegido: {escenario} · {rango de ESE escenario}»", () => {
    const withBudget = ok(budget(scenario("diy", 30_000, 55_000), scenario("company_full", 90_000, 120_000)));
    const summary = buildMoveSummary(raw(profile({ chosen_scenario: "diy" }), withBudget), NOW);
    expect(summary.budget.state).toBe("ok");
    expect(plain(summary.budget.text)).toBe("Elegido: Por tu cuenta · de 300 € a 550 €");
  });

  it("sin elección, o sin perfil, o con el escenario no disponible: el rango global de siempre", () => {
    const text = "de 600 € a 1400 €";
    expect(plain(buildMoveSummary(raw(profile()), NOW).budget.text)).toBe(text);
    expect(plain(buildMoveSummary(raw(null), NOW).budget.text)).toBe(text);
    expect(plain(buildMoveSummary({ ...full, profile: failed }, NOW).budget.text)).toBe(text);
    const gone = ok(budget(scenario("diy", 1, 2, false), scenario("company_full", 90_000, 140_000)));
    expect(plain(buildMoveSummary(raw(profile({ chosen_scenario: "diy" }), gone), NOW).budget.text)).toBe("de 900 € a 1400 €");
  });

  it("el CTA no cambia de lógica con un perfil completo (elegir escenario no lo mueve)", () => {
    const base = buildMoveSummary(full, NOW).cta;
    expect(buildMoveSummary(raw(profile({ chosen_scenario: "diy" })), NOW).cta).toEqual(base);
  });

  it("spec 13: con el perfil incompleto el primer paso sin completar es «Datos de la mudanza»", () => {
    const incomplete = profile({ move_date: null });
    expect(buildMoveSummary(raw(incomplete), NOW).cta).toMatchObject({ step: "details", label: "Continuar: Datos de la mudanza" });
    const noDestination = profile({ destination: { municipality: null } as MoveProfile["destination"] });
    expect(buildMoveSummary(raw(noDestination), NOW).cta?.step).toBe("details");
  });

  it("la fecha del perfil (incluye la de un planificador antiguo) manda sobre la de la mudanza", () => {
    const summary = buildMoveSummary({ ...raw(profile({ move_date: "2026-12-24" })), move: ok(move({ move_date: null })) }, NOW);
    expect(summary.date.state).toBe("ok");
    expect(summary.date.text).toContain("24");
  });
});
