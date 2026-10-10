import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/errors";
import type { PlannerItem } from "@/lib/api/types";
import {
  addDays,
  appLinkHref,
  applyFilters,
  computeCounts,
  DEFAULT_PROFILE,
  DUE_DATE_MESSAGES,
  formatDate,
  MOVE_DATE_MESSAGES,
  NO_FILTERS,
  phaseProgress,
  plannerErrorMessage,
  progressText,
  regenerateText,
  splitItems,
  summaryText,
  todayIso,
  toggleAnnouncement,
  validateDueDate,
  validateMoveDate,
} from "./planner";

const item = (over: Partial<PlannerItem> = {}): PlannerItem => ({
  id: "i1", template_id: "t", title: "T", description: "D", phase: "1_month", due_date: "2026-11-01",
  status: "pending", priority: "normal", category: "logistica", is_custom: false, compressed: false,
  due_date_overridden: false, note: "", guide_topic: null, assistant_prompt: null, app_link: null,
  completed_at: null, sort_order: 10, urgency: "upcoming", ...over,
});

describe("fechas", () => {
  it("formatea en español sin desplazar el día por la zona horaria", () => {
    expect(formatDate("2026-12-15")).toBe("15 de diciembre de 2026");
    expect(formatDate("2026-01-01")).toBe("1 de enero de 2026");
    expect(formatDate("2026-12-31")).toBe("31 de diciembre de 2026");
  });

  it.each(["", "ayer", "2026-13-40", "2026-1-1", null, undefined])("una fecha inválida (%s) no se muestra", (v) => {
    expect(formatDate(v as string)).toBe("");
  });

  it("todayIso usa el calendario local y addDays cruza meses y años", () => {
    expect(todayIso(new Date(2026, 0, 5, 23, 59))).toBe("2026-01-05");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
    expect(addDays("2026-10-08", 730)).toBe("2028-10-07");
  });
});

describe("validación de la fecha de mudanza (el servidor es la autoridad)", () => {
  const today = "2026-10-08";
  it.each([
    ["", "EMPTY"], ["  ", "EMPTY"], ["mañana", "INVALID"], ["2026-02-30", "INVALID"],
    ["2026-10-07", "PAST"], ["2028-10-08", "TOO_FAR"],
  ] as const)("%s -> %s", (value, problem) => {
    expect(validateMoveDate(value, today)).toBe(problem);
    expect(MOVE_DATE_MESSAGES[problem]).toMatch(/\.$/);
  });

  it.each(["2026-10-08", "2026-10-09", "2028-10-07"])("%s es válida", (value) => {
    expect(validateMoveDate(value, today)).toBeNull();
  });
});

describe("validación de fechas límite", () => {
  it.each([
    ["", "EMPTY"], ["x", "INVALID"], ["2026-10-07", "PAST"], ["2027-02-14", "TOO_LATE"],
  ] as const)("%s -> %s", (value, problem) => {
    expect(validateDueDate(value, "2026-12-15", "2026-10-08")).toBe(problem);
    expect(DUE_DATE_MESSAGES[problem]).toBeTruthy();
  });
  it("admite desde hoy hasta 60 días después de la mudanza", () => {
    expect(validateDueDate("2026-10-08", "2026-12-15", "2026-10-08")).toBeNull();
    expect(validateDueDate("2027-02-13", "2026-12-15", "2026-10-08")).toBeNull();
  });
});

describe("progreso", () => {
  const items = [
    item({ id: "a", status: "done", urgency: null }),
    item({ id: "b", status: "skipped", urgency: null }),
    item({ id: "c", urgency: "overdue" }),
    item({ id: "d", phase: "after" }),
  ];

  it("cuenta como el servidor: hechas / (total − omitidas)", () => {
    const c = computeCounts(items);
    expect(c).toEqual({ total: 4, done: 1, skipped: 1, overdue: 1, percent: 33.3 });
    expect(progressText(c)).toBe("1 de 3 tareas completadas (33,3 %)");
  });

  it("con todas omitidas o sin tareas el porcentaje es 0", () => {
    expect(computeCounts([item({ status: "skipped", urgency: null })]).percent).toBe(0);
    expect(computeCounts([]).percent).toBe(0);
  });

  it("el 100 % se muestra sin decimales raros", () => {
    const c = computeCounts([item({ status: "done", urgency: null })]);
    expect(progressText(c)).toBe("1 de 1 tareas completadas (100 %)");
  });

  it("desglose por fase sin contar las omitidas", () => {
    const by = phaseProgress(items);
    expect(by.find((p) => p.phase === "1_month")).toEqual({ phase: "1_month", done: 1, total: 2 });
    expect(by.find((p) => p.phase === "after")).toEqual({ phase: "after", done: 0, total: 1 });
    expect(by.map((p) => p.phase)).toEqual(["2_months", "1_month", "1_week", "d_day", "after"]);
  });
});

describe("filtros y agrupación", () => {
  const items = [
    item({ id: "a", phase: "1_week", status: "done", urgency: null }),
    item({ id: "b", phase: "1_week", urgency: "overdue" }),
    item({ id: "c", phase: "after", urgency: "due_soon" }),
  ];
  it("combina fase, estado y urgencia", () => {
    expect(applyFilters(items, NO_FILTERS)).toHaveLength(3);
    expect(applyFilters(items, { ...NO_FILTERS, phase: "1_week" }).map((i) => i.id)).toEqual(["a", "b"]);
    expect(applyFilters(items, { phase: "1_week", status: "pending", urgency: "overdue" }).map((i) => i.id)).toEqual(["b"]);
    expect(applyFilters(items, { ...NO_FILTERS, urgency: "upcoming" })).toEqual([]);
  });

  it("destaca las vencidas y agrupa el resto por fase en orden", () => {
    const { overdue, phases } = splitItems(items);
    expect(overdue.map((i) => i.id)).toEqual(["b"]);
    expect(phases.map((g) => [g.phase, g.items.map((i) => i.id)])).toEqual([["1_week", ["a"]], ["after", ["c"]]]);
  });
});

describe("mensajes", () => {
  const counts = { total: 31, done: 12, skipped: 1, overdue: 0, percent: 40 };
  it("anuncia marcar, desmarcar y omitir con el recuento", () => {
    expect(toggleAnnouncement("done", counts)).toBe("Tarea completada. 12 de 30");
    expect(toggleAnnouncement("pending", counts)).toBe("Tarea marcada como pendiente. 12 de 30");
    expect(toggleAnnouncement("skipped", counts)).toBe("Tarea omitida. 12 de 30");
  });

  it("resume el efecto de un cambio con plurales y sin tocar lo del usuario", () => {
    expect(summaryText({ created: 3, updated: 0, removed: 2, kept: 9 })).toBe(
      "Se añadirán 3 tareas, se quitarán 2 tareas pendientes. Lo que ya has hecho, omitido, reprogramado o añadido tú no se toca.",
    );
    expect(summaryText({ created: 1, updated: 4, removed: 1, kept: 0 })).toMatch(/1 tarea, se quitarán 1 tarea pendiente, se actualizarán 4 fechas o textos/);
    expect(summaryText({ created: 0, updated: 0, removed: 0, kept: 5 })).toBe("No cambiará ninguna tarea.");
  });

  it("resume la regeneración", () => {
    expect(regenerateText({ created: 0, updated: 0, removed: 0, kept: 5 })).toBe("El checklist ya estaba al día.");
    expect(regenerateText({ created: 2, updated: 1, removed: 0, kept: 5 })).toBe("Checklist actualizado: 2 añadidas, 1 actualizadas, 0 quitadas.");
  });

  it("los errores usan el mensaje fijo del código y el 429 indica la espera", () => {
    expect(plannerErrorMessage(new ApiError(409, "VERSION_CONFLICT"))).toMatch(/ha cambiado en otra pestaña/);
    expect(plannerErrorMessage(new ApiError(409, "LIMIT_REACHED"))).toMatch(/máximo de tareas/);
    expect(plannerErrorMessage(new ApiError(422, "INVALID_MOVE_DATE"))).toMatch(/fecha de mudanza/);
    expect(plannerErrorMessage(new ApiError(429, "RATE_LIMITED", undefined, 1))).toMatch(/Espera 1 segundo y/);
    expect(plannerErrorMessage(new ApiError(429, "RATE_LIMITED", undefined, 9))).toMatch(/Espera 9 segundos y/);
    expect(plannerErrorMessage(new ApiError(429, "RATE_LIMITED"))).toMatch(/Espera un momento/);
    expect(plannerErrorMessage(new TypeError("x"))).toMatch(/No se puede conectar/);
  });

  it("el perfil por defecto solo lleva enums y booleanos", () => {
    for (const value of Object.values(DEFAULT_PROFILE)) expect(["string", "boolean"]).toContain(typeof value);
    expect(DEFAULT_PROFILE.moving_mode).toBe("unknown");
  });
});

describe("orden local", () => {
  it("fecha, prioridad, orden del catálogo e id, sin depender del orden de entrada", async () => {
    const { sortItems } = await import("./planner");
    const a = item({ id: "a", due_date: "2026-11-02", priority: "high", sort_order: 5 });
    const b = item({ id: "b", due_date: "2026-11-01", priority: "low", sort_order: 1 });
    const c = item({ id: "c", due_date: "2026-11-01", priority: "high", sort_order: 9 });
    const d = item({ id: "d", due_date: "2026-11-01", priority: "high", sort_order: 9 });
    expect(sortItems([a, b, d, c]).map((i) => i.id)).toEqual(["c", "d", "b", "a"]);
    expect(sortItems([c, d, b, a]).map((i) => i.id)).toEqual(["c", "d", "b", "a"]);
  });
});


describe("appLinkHref (spec 11, AC-15)", () => {
  it("cada app_link conocido tiene su pantalla dentro de la mudanza", () => {
    expect(appLinkHref("m1", "box_labels")).toBe("/moves/m1/packing");
    expect(appLinkHref("m1", "box_estimate")).toBe("/moves/m1/packing");
    expect(appLinkHref("m1", "budget")).toBe("/moves/m1/budget");
  });

  it("un valor desconocido o ausente no da enlace (ni falla)", () => {
    for (const link of [null, undefined, "", "futuro", "__proto__", "constructor", "toString"]) {
      expect(appLinkHref("m1", link)).toBeNull();
    }
  });

  it("el id de la mudanza se codifica", () => {
    expect(appLinkHref("a/b c", "budget")).toBe("/moves/a%2Fb%20c/budget");
  });
});
