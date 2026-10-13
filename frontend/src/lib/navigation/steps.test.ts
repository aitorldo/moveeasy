import { describe, expect, it } from "vitest";

import {
  detailsPath,
  deriveStepStates,
  isBudgetComplete,
  nextStep,
  previousStep,
  recommendedStep,
  STEP_ORDER,
  stepPath,
  type FlowData,
  type StepKey,
  type StepState,
  withProfile,
} from "./steps";

const M = "11111111-1111-4111-8111-111111111111";

const EMPTY: FlowData = { moveDate: null, rooms: [], hasBudgetInputs: false, hasPlanner: false };
const WITH_ROOMS: FlowData = { ...EMPTY, rooms: [{ itemCount: 0 }, { itemCount: 0 }] };
const WITH_ITEMS: FlowData = { ...EMPTY, rooms: [{ itemCount: 0 }, { itemCount: 4 }], moveDate: "2026-12-01" };
const ALL_DONE: FlowData = { ...WITH_ITEMS, hasBudgetInputs: true, hasPlanner: true, hasDetails: true };

const by = (data: FlowData, current: StepKey | null = null) =>
  Object.fromEntries(deriveStepStates(data, current).map((s) => [s.step, s])) as Record<StepKey, StepState>;

describe("deriveStepStates: orden y etiquetas (D4, AC-08)", () => {
  it("AC-08 (spec 13): siempre los 5 pasos en el orden Datos de la mudanza → Habitaciones → Cajas → Presupuesto → Planificador", () => {
    const states = deriveStepStates(EMPTY, null);
    expect(states.map((s) => s.step)).toEqual(["details", "rooms", "packing", "budget", "planner"]);
    expect(states.map((s) => s.label)).toEqual(["Datos de la mudanza", "Habitaciones", "Cajas y materiales", "Presupuesto", "Planificador"]);
    expect(STEP_ORDER).toEqual(["details", "rooms", "packing", "budget", "planner"]);
  });
});

describe("Datos de la mudanza como primer paso (spec 13)", () => {
  const profile = (over: Partial<{ move_date: string | null; o: string | null; d: string | null }> = {}) => {
    const v = { move_date: "2026-12-01", o: "28079", d: "08019", ...over };
    return { move_date: v.move_date, origin: { municipality: v.o }, destination: { municipality: v.d } };
  };

  it("completado = fecha, origen y destino indicados; sin aviso (es el primero)", () => {
    expect(by(withProfile(EMPTY, profile())).details).toMatchObject({ completed: true, warning: null, status: "completed" });
    for (const missing of [{ move_date: null }, { o: null }, { d: null }]) {
      expect(by(withProfile(EMPTY, profile(missing))).details).toMatchObject({ completed: false, warning: null, status: "pending" });
    }
  });

  it("con el perfil sin cargar no está completado ni se recomienda", () => {
    expect(by(EMPTY).details.completed).toBe(false);
    expect(withProfile(EMPTY, null)).toBe(EMPTY);
    expect(recommendedStep(EMPTY)).toBe("rooms");
  });

  it("la fecha del perfil (incluye la de un planificador antiguo) sustituye a la de la mudanza", () => {
    expect(withProfile({ ...EMPTY, moveDate: null }, profile()).moveDate).toBe("2026-12-01");
    expect(withProfile({ ...EMPTY, moveDate: "2026-11-01" }, profile({ move_date: null })).moveDate).toBe("2026-11-01");
  });

  it("recomendado: mudanza nueva con perfil cargado e incompleto → Datos de la mudanza; completo → el siguiente", () => {
    expect(recommendedStep(withProfile(EMPTY, profile({ move_date: null })))).toBe("details");
    expect(recommendedStep(withProfile(EMPTY, profile()))).toBe("rooms");
    expect(recommendedStep(withProfile(WITH_ITEMS, profile({ d: null })))).toBe("details");
  });
});

describe("deriveStepStates: tabla 6.2 (AC-08, AC-09, CL3, CL4, CL5)", () => {
  it("CL3: mudanza vacía — nada completado, sin aviso en Habitaciones", () => {
    const s = by(EMPTY);
    expect(s.rooms).toMatchObject({ completed: false, warning: null, status: "pending" });
    expect(s.packing.completed).toBe(false);
  });

  it("CL4/AC-09: habitaciones sin objetos — Cajas avisa «Añade objetos para calcular cajas» con enlace al paso 1, sin bloquear", () => {
    const s = by(WITH_ROOMS);
    expect(s.rooms.completed).toBe(false);
    expect(s.packing.completed).toBe(false);
    expect(s.packing.warning).toEqual({
      reason: "objetos en las habitaciones",
      message: "Añade objetos para calcular cajas",
      fixStep: "rooms",
    });
    expect(s.packing.status).toBe("warning");
  });

  it("con ≥ 1 habitación con ≥ 1 objeto: Habitaciones y Cajas completados, sin avisos", () => {
    const s = by(WITH_ITEMS);
    expect(s.rooms).toMatchObject({ completed: true, warning: null, status: "completed" });
    expect(s.packing).toMatchObject({ completed: true, warning: null, status: "completed" });
  });

  it("Presupuesto sin objetos: aviso «Calcula cajas y volumen primero» (aviso, no bloqueo)", () => {
    const s = by(EMPTY);
    expect(s.budget.warning).toEqual({
      reason: "cajas y volumen",
      message: "Calcula cajas y volumen primero",
      fixStep: "packing",
    });
    expect(s.budget.completed).toBe(false);
  });

  it("Presupuesto con objetos pero sin datos guardados: pendiente y sin aviso", () => {
    expect(by(WITH_ITEMS).budget).toMatchObject({ completed: false, warning: null, status: "pending" });
  });

  it("Presupuesto con datos guardados y objetos: completado", () => {
    expect(by({ ...WITH_ITEMS, hasBudgetInputs: true }).budget).toMatchObject({ completed: true, status: "completed" });
  });

  it("Presupuesto con datos guardados pero SIN objetos: no completado y avisa (el resultado no es calculable)", () => {
    const s = by({ ...EMPTY, rooms: [{ itemCount: 0 }], hasBudgetInputs: true });
    expect(s.budget.completed).toBe(false);
    expect(s.budget.warning?.message).toBe("Calcula cajas y volumen primero");
  });

  it("CL5: sin fecha y sin planificador — Planificador pide la fecha, el resto no se ve afectado", () => {
    const s = by(WITH_ITEMS);
    expect(s.planner.warning).toBeNull(); // WITH_ITEMS tiene fecha
    const noDate = by({ ...WITH_ITEMS, moveDate: null });
    expect(noDate.planner.warning).toEqual({ reason: "fecha de mudanza", message: "Indica la fecha de mudanza", fixStep: null });
    expect(noDate.planner.completed).toBe(false);
    expect(noDate.packing.completed).toBe(true);
  });

  it("Planificador generado: completado aunque la mudanza no tenga fecha en el detalle", () => {
    const s = by({ ...WITH_ITEMS, moveDate: null, hasPlanner: true });
    expect(s.planner).toMatchObject({ completed: true, warning: null, status: "completed" });
  });

  it("todo completado", () => {
    expect(deriveStepStates(ALL_DONE, null).every((s) => s.completed && s.warning === null)).toBe(true);
  });
});

describe("deriveStepStates: paso actual (§6.1)", () => {
  it("«En curso» es el de la ruta actual aunque esté completado, y conserva su aviso", () => {
    const s = by(WITH_ROOMS, "packing");
    expect(s.packing.current).toBe(true);
    expect(s.packing.status).toBe("current");
    expect(s.packing.warning?.message).toBe("Añade objetos para calcular cajas");
    expect(by(ALL_DONE, "rooms").rooms.status).toBe("current");
  });

  it("solo hay un paso en curso; sin ruta de paso (null) no hay ninguno", () => {
    expect(deriveStepStates(ALL_DONE, "budget").filter((s) => s.current)).toHaveLength(1);
    expect(deriveStepStates(ALL_DONE, null).some((s) => s.current)).toBe(false);
  });
});

describe("isBudgetComplete: regla aislada (spec 12 §6.2, pregunta abierta 2)", () => {
  it("inputs guardados Y objetos con los que calcular", () => {
    expect(isBudgetComplete({ ...WITH_ITEMS, hasBudgetInputs: true })).toBe(true);
    expect(isBudgetComplete({ ...WITH_ITEMS, hasBudgetInputs: false })).toBe(false);
    expect(isBudgetComplete({ ...WITH_ROOMS, hasBudgetInputs: true })).toBe(false);
  });
});

describe("recommendedStep: §6.4 (AC-04)", () => {
  it.each([
    ["mudanza vacía → Habitaciones (CL3)", EMPTY, "rooms"],
    ["habitaciones sin objetos → Habitaciones (CL4)", WITH_ROOMS, "rooms"],
    ["con objetos → Presupuesto (Cajas ya completado, se calcula al vuelo)", WITH_ITEMS, "budget"],
    ["con presupuesto guardado → Planificador", { ...WITH_ITEMS, hasBudgetInputs: true }, "planner"],
    ["planificador pero sin presupuesto → Presupuesto", { ...WITH_ITEMS, hasPlanner: true }, "budget"],
    ["todo completado → el 4 (Planificador)", ALL_DONE, "planner"],
  ] as const)("%s", (_name, data, expected) => {
    expect(recommendedStep(data)).toBe(expected);
  });
});

describe("previousStep / nextStep: R6.1, AC-11", () => {
  it("el primero (Datos de la mudanza) no tiene Anterior y el último no tiene Siguiente", () => {
    expect(previousStep("details")).toBeNull();
    expect(nextStep("details")).toEqual({ step: "rooms", label: "Habitaciones" });
    expect(previousStep("rooms")).toEqual({ step: "details", label: "Datos de la mudanza" });
    expect(nextStep("planner")).toBeNull();
  });

  it("recorre el orden en ambos sentidos con su etiqueta", () => {
    expect(nextStep("rooms")).toEqual({ step: "packing", label: "Cajas y materiales" });
    expect(nextStep("packing")).toEqual({ step: "budget", label: "Presupuesto" });
    expect(nextStep("budget")).toEqual({ step: "planner", label: "Planificador" });
    expect(previousStep("planner")).toEqual({ step: "budget", label: "Presupuesto" });
    expect(previousStep("packing")).toEqual({ step: "rooms", label: "Habitaciones" });
  });
});

describe("stepPath: solo rutas internas", () => {
  it("compone la ruta con un UUID y un paso de la lista cerrada", () => {
    expect(stepPath(M, "rooms")).toBe(`/moves/${M}/rooms`);
    expect(stepPath(M, "planner")).toBe(`/moves/${M}/planner`);
  });

  it("A01/open redirect: un id que no es UUID no genera ruta", () => {
    expect(stepPath("../../evil", "rooms")).toBeNull();
    expect(stepPath("//evil.com", "budget")).toBeNull();
  });
});

describe("detailsPath: ruta del primer paso (spec 13)", () => {
  const id = "11111111-1111-4111-8111-111111111111";
  it("ruta de la mudanza, con el paso al que volver en `next`", () => {
    expect(detailsPath(id)).toBe(`/moves/${id}/details`);
    expect(detailsPath(id, "budget")).toBe(`/moves/${id}/details?next=%2Fmoves%2F${id}%2Fbudget`);
  });
  it("sin UUID no construye ninguna ruta", () => {
    expect(detailsPath("../x")).toBeNull();
  });
  it("es la ruta del paso `details`", () => {
    expect(detailsPath(id)).toBe(stepPath(id, "details"));
  });
});
