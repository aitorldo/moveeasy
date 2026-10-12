import { describe, expect, it } from "vitest";

import { daysUntil, madridDay } from "./days-until";

// Spec 12 §7 y CL6: los días restantes se cuentan por día NATURAL en Europe/Madrid, no con timestamps.

const at = (iso: string) => new Date(iso);

describe("madridDay", () => {
  it("devuelve el día natural de Madrid, no el de UTC", () => {
    expect(madridDay(at("2026-10-12T10:00:00Z"))).toBe("2026-10-12");
    // 22:30 UTC del 12 = 00:30 del 13 en Madrid (CEST, UTC+2)
    expect(madridDay(at("2026-10-12T22:30:00Z"))).toBe("2026-10-13");
    // invierno (CET, UTC+1): 23:30 UTC del 12 de diciembre = 00:30 del 13
    expect(madridDay(at("2026-12-12T23:30:00Z"))).toBe("2026-12-13");
  });
});

describe("daysUntil (CL6)", () => {
  const now = at("2026-10-12T10:00:00Z");

  it("fecha futura: días naturales que faltan", () => {
    expect(daysUntil("2026-10-22", now)).toBe(10);
    expect(daysUntil("2027-10-12", now)).toBe(365);
  });

  it("mañana = 1 y hoy = 0", () => {
    expect(daysUntil("2026-10-13", now)).toBe(1);
    expect(daysUntil("2026-10-12", now)).toBe(0);
  });

  it("fecha pasada: valor negativo (la UI lo muestra como «Fecha pasada», nunca como días negativos)", () => {
    expect(daysUntil("2026-10-11", now)).toBe(-1);
    expect(daysUntil("2025-01-01", now)).toBeLessThan(0);
  });

  it("cambio de día en Madrid: a las 00:30 locales ya es el día siguiente aunque en UTC siga siendo el anterior", () => {
    const lateUtc = at("2026-10-12T22:30:00Z"); // 13 de octubre en Madrid
    expect(daysUntil("2026-10-13", lateUtc)).toBe(0);
    expect(daysUntil("2026-10-12", lateUtc)).toBe(-1);
  });

  it("cambio de hora de primavera (29-mar-2026, 23 h de día): sigue contando días naturales", () => {
    expect(daysUntil("2026-03-30", at("2026-03-28T10:00:00Z"))).toBe(2);
    expect(daysUntil("2026-03-29", at("2026-03-28T10:00:00Z"))).toBe(1);
  });

  it("cambio de hora de otoño (25-oct-2026, 25 h de día)", () => {
    expect(daysUntil("2026-10-26", at("2026-10-24T10:00:00Z"))).toBe(2);
    expect(daysUntil("2026-10-25", at("2026-10-24T10:00:00Z"))).toBe(1);
  });

  it("sin fecha o con una cadena que no es fecha: null", () => {
    expect(daysUntil(null, now)).toBeNull();
    expect(daysUntil(undefined, now)).toBeNull();
    expect(daysUntil("", now)).toBeNull();
    expect(daysUntil("mañana", now)).toBeNull();
    expect(daysUntil("2026-13-40", now)).toBeNull();
  });
});
