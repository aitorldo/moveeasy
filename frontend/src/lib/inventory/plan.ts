/** Plan de cajas (spec 06 §9, RN-16 a RN-21): etiquetas y filtros. Sin React. */

import type { EstimatedLine, OutsideItem, PlanBox, RoomPlan } from "@/lib/api/types";

export type BoxSizeKey = "pequena" | "mediana" | "grande";
export const BOX_SIZES: readonly BoxSizeKey[] = ["pequena", "mediana", "grande"];
export const SIZE_LABELS: Record<BoxSizeKey, string> = { pequena: "Pequeña", mediana: "Mediana", grande: "Grande" };
export const SIZE_PLURAL: Record<BoxSizeKey, string> = { pequena: "Pequeñas", mediana: "Medianas", grande: "Grandes" };

export const KIND_LABELS: Record<string, string> = {
  libros: "Libros",
  ropa: "Ropa",
  textil: "Textil y ropa de cama",
  varios: "Objetos varios",
  menaje: "Menaje",
  electronica: "Electrónica",
};
export const kindLabel = (kind: string): string => KIND_LABELS[kind] ?? kind;

export const OUTSIDE_REASONS: Record<string, string> = {
  exceeds_largest_box: "No cabe en la caja más grande",
  no_volume: "Sin volumen conocido: revisa el objeto para que cuente",
};
export const outsideReason = (reason: string): string => OUTSIDE_REASONS[reason] ?? "Queda fuera de las cajas";

export const sizeLabel = (size: string): string => SIZE_LABELS[size as BoxSizeKey] ?? size;

/** «Mediana n.º 2» a partir del id estable `{habitación}-{tamaño}-{n}`. */
export function boxLabel(box: Pick<PlanBox, "id" | "size">): string {
  const n = /-(\d+)$/.exec(box.id)?.[1];
  return n ? `${sizeLabel(box.size)} n.º ${n}` : sizeLabel(box.size);
}

/** Llenado con coma decimal: «82,0 %». La cadena de la API no se convierte a número. */
export const fillText = (percent: string): string => `${percent.replace(".", ",")} %`;

/** Texto de estado del llenado (no solo color ni barra). */
export function fillState(percent: string): string {
  const value = Number(percent);
  if (value >= 95) return "casi llena";
  if (value >= 60) return "bien llena";
  return "con espacio";
}

export interface PlanFilters {
  roomId: string; // "all" o el id de una habitación
  size: BoxSizeKey | "all";
  fragileOnly: boolean;
}
export const NO_PLAN_FILTERS: PlanFilters = { roomId: "all", size: "all", fragileOnly: false };

export interface VisibleRoom {
  room: RoomPlan;
  boxes: PlanBox[];
  /** Los de «fuera de cajas» y el contenido estimado solo salen sin filtros de caja. */
  showOutside: boolean;
}

/** Aplica los filtros de visualización (el plan y sus totales siguen siendo los de la mudanza entera). */
export function visibleRooms(rooms: readonly RoomPlan[], filters: PlanFilters): VisibleRoom[] {
  const boxFiltered = filters.size !== "all" || filters.fragileOnly;
  return rooms
    .filter((r) => filters.roomId === "all" || r.room_id === filters.roomId)
    .map((room) => ({
      room,
      boxes: room.boxes.filter((b) => (filters.size === "all" || b.size === filters.size) && (!filters.fragileOnly || b.fragile)),
      showOutside: !boxFiltered,
    }))
    .filter((v) => v.boxes.length > 0 || (v.showOutside && (v.room.outside_boxes.length > 0 || v.room.estimated_content.length > 0)));
}

/** ¿El inventario supera la estimación en algún tipo de contenido? */
export const exceeding = (lines: readonly EstimatedLine[]): EstimatedLine[] => lines.filter((l) => l.inventory_exceeds_estimate);

export const outsideTotal = (rooms: readonly RoomPlan[]): number => rooms.reduce((n, r) => n + r.outside_boxes.length, 0);

export const hasProvisional = (box: Pick<PlanBox, "has_provisional">): boolean => box.has_provisional;

export type OutsideRow = OutsideItem;

/** Nombre de cada material de embalaje, para mostrar. */
export const MATERIAL_LABELS: Record<string, string> = {
  cinta_adhesiva: "Cinta adhesiva",
  rotulador: "Rotuladores",
  etiqueta: "Etiquetas",
  plastico_burbuja: "Plástico de burbuja",
  papel_embalar: "Papel de embalar",
  film_estirable: "Film estirable",
  manta_proteccion: "Mantas de protección",
  cantonera: "Cantoneras",
};
