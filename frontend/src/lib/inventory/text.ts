import type { RoomType } from "@/lib/api/types";

/** Textos y validaciones del inventario (spec 06). Sin React. */

export const MAX_NAME = 80; // mudanza, habitación y objeto (backend: 1-80)
export const MAX_NOTES = 200;

export type NameProblem = "EMPTY" | "TOO_LONG" | "CONTROL";
export const NAME_MESSAGES: Record<NameProblem, string> = {
  EMPTY: "Escribe un nombre.",
  TOO_LONG: `El nombre no puede superar los ${MAX_NAME} caracteres.`,
  CONTROL: "El nombre contiene caracteres no permitidos.",
};

/** El servidor es la autoridad; esto solo evita un viaje inútil. El texto se envía tal cual. */
export function validateName(raw: string): NameProblem | null {
  const name = raw.trim();
  if (name === "") return "EMPTY";
  if ([...name].length > MAX_NAME) return "TOO_LONG";
  if (/\p{Cc}/u.test(name)) return "CONTROL";
  return null;
}

/** "1 objeto" / "3 objetos". */
export function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** Volumen para mostrar. La API manda decimales como cadena: no se convierte a número. */
export const volumeLabel = (value: string): string => `${value} m³`;

const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** "2026-12-01" → "1 de diciembre de 2026" (sin pasar por la zona horaria del navegador). */
export function formatMoveDate(iso: string | null | undefined): string | null {
  if (!iso || !DATE.test(iso)) return null;
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  return new Intl.DateTimeFormat("es-ES", { dateStyle: "long", timeZone: "UTC" }).format(new Date(Date.UTC(y, m - 1, d)));
}

/** Fecha opcional de un `<input type="date">`: vacía = sin fecha (null). */
export function dateOrNull(value: string): string | null {
  return DATE.test(value) ? value : null;
}

/** Nombre de cada tipo de habitación, para mostrar. */
export const ROOM_LABELS: Record<RoomType, string> = {
  salon: "Salón",
  dormitorio: "Dormitorio",
  cocina: "Cocina",
  bano: "Baño",
  comedor: "Comedor",
  despacho: "Despacho",
  infantil: "Habitación infantil",
  trastero: "Trastero",
  terraza: "Terraza",
  otro: "Otra habitación",
};
