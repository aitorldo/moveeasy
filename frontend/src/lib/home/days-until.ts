/**
 * Días hasta la mudanza (spec 12 §7, CL6). Se cuentan por DÍA NATURAL en Europe/Madrid, no con
 * diferencias de timestamps: el cambio de hora (23 h / 25 h) y el desfase con UTC no deben mover el
 * resultado. Funciones puras: la fecha de «hoy» llega por parámetro.
 */

const TIME_ZONE = "Europe/Madrid";
const ISO_DAY = /^(\d{4})-(\d{2})-(\d{2})$/;
const MS_PER_DAY = 86_400_000;

// `en-CA` formatea como AAAA-MM-DD
const madridFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: TIME_ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Día natural de Madrid (AAAA-MM-DD) de un instante. */
export function madridDay(now: Date): string {
  return madridFormat.format(now);
}

function dayNumber(iso: string): number | null {
  const match = ISO_DAY.exec(iso);
  if (!match) return null;
  const [y, m, d] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const utc = Date.UTC(y, m - 1, d);
  const check = new Date(utc);
  // Rechaza fechas imposibles (mes 13, día 40…) que Date normalizaría en silencio
  if (check.getUTCFullYear() !== y || check.getUTCMonth() !== m - 1 || check.getUTCDate() !== d) return null;
  return utc / MS_PER_DAY;
}

/**
 * Días naturales entre «hoy» (en Madrid) y la fecha: 0 = hoy, 1 = mañana, negativo = ya pasó
 * (la UI muestra «Fecha pasada», nunca el número). `null` si no hay fecha o no es válida.
 */
export function daysUntil(date: string | null | undefined, now: Date): number | null {
  if (!date) return null;
  const target = dayNumber(date);
  const today = dayNumber(madridDay(now));
  if (target === null || today === null) return null;
  return target - today;
}
