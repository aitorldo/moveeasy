import { describe, expect, it } from "vitest";

import type { MoveProfile, Planner } from "@/lib/api/types";
import {
  buildPatch,
  changedSharedFields,
  elevatorText,
  floorText,
  formFromProfile,
  isProfileEmpty,
  modeText,
  placeSummary,
  plannerBody,
  validateDetails,
} from "./profile";

// Spec 13 §7: lógica pura. AC (§12): 1 = datos una sola vez y editables; 2 = escenario y modo
// derivado; 3 = aviso de datos cambiados.

const MADRID = { ine_code: "28079", name: "Madrid", province_name: "Madrid", autonomous_community: "Comunidad de Madrid" };
const BCN = { ine_code: "08019", name: "Barcelona", province_name: "Barcelona", autonomous_community: "Cataluña" };

const profile = (over: Partial<MoveProfile> = {}): MoveProfile => ({
  move_id: "m",
  move_date: null,
  origin: { municipality: null, floor: null, elevator: null },
  destination: { municipality: null, floor: null, elevator: null },
  chosen_scenario: null,
  moving_mode: null,
  effective_moving_mode: null,
  municipality_changed: null,
  updated_at: null,
  ...over,
});

const full = profile({
  move_date: "2027-01-10",
  origin: { municipality: MADRID, floor: 3, elevator: "yes" },
  destination: { municipality: BCN, floor: 0, elevator: "no" },
  municipality_changed: true,
});

describe("buildPatch (AC-1)", () => {
  it("sin cambios no hay nada que guardar", () => {
    expect(buildPatch(formFromProfile(full), formFromProfile(full), false)).toBeNull();
  });

  it("solo envía lo que cambió y null borra", () => {
    const original = formFromProfile(full);
    const form = { ...original, moveDate: "", origin: { ...original.origin, floor: "7", elevator: "" as const } };
    expect(buildPatch(form, original, false)).toEqual({ move_date: null, origin: { floor: 7, elevator: null } });
  });

  it("cambiar de municipio envía su código INE; quitarlo, null", () => {
    const original = formFromProfile(full);
    const other = { ...original, destination: { ...original.destination, municipality: null } };
    expect(buildPatch(other, original, false)).toEqual({ destination: { municipality: null } });
    const moved = { ...original, origin: { ...original.origin, municipality: BCN } };
    expect(buildPatch(moved, original, false)).toEqual({ origin: { municipality: "08019" } });
  });

  it("con escenario elegido el modo no se envía (se deriva de él)", () => {
    const original = formFromProfile(full);
    expect(buildPatch({ ...original, mode: "self" }, original, true)).toBeNull();
    expect(buildPatch({ ...original, mode: "self" }, original, false)).toEqual({ moving_mode: "self" });
  });

  it("un modo `mixed` heredado del planificador no cuenta como elección del formulario", () => {
    expect(formFromProfile(profile({ moving_mode: "mixed" })).mode).toBe("");
  });
});

describe("validateDetails (AC-1)", () => {
  const original = formFromProfile(profile());
  it("fecha pasada o lejana", () => {
    expect(validateDetails({ ...original, moveDate: "2020-01-01" }, original, "2026-10-13").moveDate).toMatch(/anterior a hoy/);
    expect(validateDetails({ ...original, moveDate: "2030-01-01" }, original, "2026-10-13").moveDate).toMatch(/dos años/);
    expect(validateDetails({ ...original, moveDate: "2027-01-01" }, original, "2026-10-13")).toEqual({});
  });
  it("una fecha antigua ya guardada no bloquea cambiar otros datos", () => {
    const old = formFromProfile(profile({ move_date: "2020-01-01" }));
    expect(validateDetails({ ...old, origin: { ...old.origin, floor: "2" } }, old, "2026-10-13")).toEqual({});
  });
  it("plantas: entero entre 0 y 30 o vacío", () => {
    const bad = (floor: string) => validateDetails({ ...original, origin: { ...original.origin, floor } }, original).originFloor;
    expect(bad("")).toBeUndefined();
    expect(bad("0")).toBeUndefined();
    expect(bad("30")).toBeUndefined();
    for (const value of ["31", "-1", "2.5", "abc"]) expect(bad(value)).toBeDefined();
  });
});

describe("textos", () => {
  it("resumen del lugar", () => {
    expect(placeSummary(full.origin)).toBe("Madrid (Madrid) · planta 3 · con ascensor");
    expect(placeSummary(full.destination)).toBe("Barcelona (Barcelona) · planta baja · sin ascensor");
    expect(placeSummary(profile().origin)).toBe("Sin indicar");
    expect(floorText(null)).toBe("Sin indicar");
    expect(elevatorText("unknown")).toBe("ascensor: no lo sé");
  });
  it("modo derivado", () => {
    expect(modeText(profile({ effective_moving_mode: "self" }))).toBe("Por tu cuenta");
    expect(modeText(profile({ effective_moving_mode: "mixed" }))).toMatch(/Combinando/);
    expect(modeText(profile())).toBe("Sin indicar");
  });
  it("primera vez = perfil sin ningún dato", () => {
    expect(isProfileEmpty(profile())).toBe(true);
    expect(isProfileEmpty(profile({ chosen_scenario: "diy" }))).toBe(false);
    expect(isProfileEmpty(full)).toBe(false);
  });
});

describe("changedSharedFields: datos cambiados sin estado nuevo (AC-3)", () => {
  const planner = (over: Partial<Planner["profile"]> = {}, move_date = "2027-01-10"): Pick<Planner, "move_date" | "profile"> => ({
    move_date,
    profile: {
      moving_mode: "company", housing_origin: "unknown", elevator_origin: "yes", elevator_destination: "no",
      change_municipality: true, has_pets: false, has_school_children: false, needs_storage: false, ...over,
    },
  });
  const same = profile({ ...full, effective_moving_mode: "company" });

  it("iguales: nada cambió", () => {
    expect(changedSharedFields(same, planner())).toEqual([]);
  });
  it("detecta fecha, ascensores, municipios y modo", () => {
    expect(changedSharedFields({ ...same, move_date: "2027-02-01" }, planner())).toEqual(["date"]);
    expect(changedSharedFields({ ...same, origin: { ...same.origin, elevator: "no" } }, planner())).toEqual(["elevators"]);
    expect(changedSharedFields({ ...same, municipality_changed: false }, planner())).toEqual(["municipalities"]);
    expect(changedSharedFields({ ...same, effective_moving_mode: "self" }, planner())).toEqual(["mode"]);
  });
  it("lo que el perfil no sabe (o es «no lo sé») no cuenta como cambio", () => {
    const blank = profile();
    expect(changedSharedFields(blank, planner())).toEqual([]);
    expect(changedSharedFields({ ...same, origin: { ...same.origin, elevator: "unknown" } }, planner())).toEqual([]);
  });
});

describe("plannerBody (AC-2)", () => {
  const own = { housing_origin: "rented", has_pets: true, has_school_children: false, needs_storage: false } as const;
  it("el modo y el cambio de municipio salen del perfil; las preguntas propias se conservan", () => {
    const body = plannerBody(profile({ ...full, effective_moving_mode: "self", chosen_scenario: "diy" }), own, { moving_mode: "company", change_municipality: false, elevator_origin: "unknown", elevator_destination: "unknown" }, 3);
    expect(body).toEqual({
      move_date: "2027-01-10",
      profile: {
        ...own, moving_mode: "self", elevator_origin: "yes", elevator_destination: "no", change_municipality: true,
      },
      expected_version: 3,
    });
  });
  it("sin dato en el perfil vale lo que respondió el usuario", () => {
    const body = plannerBody(profile({ move_date: "2027-01-10" }), own, {
      moving_mode: "mixed", change_municipality: true, elevator_origin: "no", elevator_destination: "yes",
    });
    expect(body.profile).toMatchObject({
      moving_mode: "mixed", change_municipality: true, elevator_origin: "no", elevator_destination: "yes",
    });
    expect("expected_version" in body).toBe(false);
  });
});
