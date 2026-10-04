import { describe, expect, it } from "vitest";

import type { PlanBox, RoomPlan } from "@/lib/api/types";
import {
  boxLabel,
  exceeding,
  fillState,
  fillText,
  kindLabel,
  NO_PLAN_FILTERS,
  outsideReason,
  outsideTotal,
  sizeLabel,
  visibleRooms,
} from "./plan";

const box = (id: string, size: string, over: Partial<PlanBox> = {}): PlanBox => ({
  id,
  room_id: "r1",
  size: size as PlanBox["size"],
  fragile: false,
  fill_percent: "50.0",
  used_volume_m3: "0.02",
  capacity_m3: "0.05",
  has_provisional: false,
  fragile_items: [],
  contents: [],
  ...over,
});
const room = (id: string, boxes: PlanBox[], over: Partial<RoomPlan> = {}): RoomPlan => ({
  room_id: id,
  name: id,
  room_type: "salon",
  boxes_by_size: { pequena: 0, mediana: 0, grande: 0 },
  fragile_boxes: 0,
  content_volume_m3: "0.00",
  furniture_volume_m3: "0.00",
  provisional: { count: 0, volume_m3: "0.00" },
  boxes,
  outside_boxes: [],
  estimated_content: [],
  ...over,
});

describe("etiquetas", () => {
  it("boxLabel usa el número del id estable", () => {
    expect(boxLabel({ id: "abc-def-mediana-2", size: "mediana" })).toBe("Mediana n.º 2");
    expect(boxLabel({ id: "sin-numero", size: "grande" })).toBe("Grande");
  });
  it("llenado con coma y estado en texto", () => {
    expect(fillText("82.0")).toBe("82,0 %");
    expect(fillState("97.5")).toBe("casi llena");
    expect(fillState("60.0")).toBe("bien llena");
    expect(fillState("12.0")).toBe("con espacio");
  });
  it("tipos de contenido, tamaños y motivos con valor por defecto", () => {
    expect(kindLabel("libros")).toBe("Libros");
    expect(kindLabel("nuevo")).toBe("nuevo");
    expect(sizeLabel("pequena")).toBe("Pequeña");
    expect(outsideReason("exceeds_largest_box")).toMatch(/no cabe/i);
    expect(outsideReason("no_volume")).toMatch(/sin volumen/i);
    expect(outsideReason("otra")).toBe("Queda fuera de las cajas");
  });
});

describe("filtros del plan", () => {
  const rooms = [
    room("r1", [box("r1-pequena-1", "pequena"), box("r1-mediana-1", "mediana", { fragile: true }), box("r1-mediana-2", "mediana")]),
    room("r2", [box("r2-grande-1", "grande")], { outside_boxes: [{ item_id: "i", name: "TV", quantity: 1, unit_volume_m3: "0.1", reason: "exceeds_largest_box", provisional: false }] }),
    room("r3", [], { outside_boxes: [{ item_id: "j", name: "Rara", quantity: 1, unit_volume_m3: null, reason: "no_volume", provisional: true }] }),
  ];
  it("sin filtros muestra todas las habitaciones (también las que solo tienen «fuera de cajas»)", () => {
    const v = visibleRooms(rooms, NO_PLAN_FILTERS);
    expect(v.map((x) => x.room.room_id)).toEqual(["r1", "r2", "r3"]);
    expect(v.every((x) => x.showOutside)).toBe(true);
  });
  it("por habitación", () => {
    expect(visibleRooms(rooms, { ...NO_PLAN_FILTERS, roomId: "r2" }).map((x) => x.room.room_id)).toEqual(["r2"]);
  });
  it("por tamaño: oculta las cajas de otro tamaño y las secciones que no son cajas", () => {
    const v = visibleRooms(rooms, { ...NO_PLAN_FILTERS, size: "mediana" });
    expect(v.map((x) => x.room.room_id)).toEqual(["r1"]);
    expect(v[0]?.boxes.map((b) => b.id)).toEqual(["r1-mediana-1", "r1-mediana-2"]);
    expect(v[0]?.showOutside).toBe(false);
  });
  it("solo delicadas", () => {
    const v = visibleRooms(rooms, { ...NO_PLAN_FILTERS, fragileOnly: true });
    expect(v.map((x) => x.boxes.map((b) => b.id))).toEqual([["r1-mediana-1"]]);
  });
  it("sin coincidencias, vacío", () => {
    expect(visibleRooms(rooms, { roomId: "r2", size: "pequena", fragileOnly: false })).toEqual([]);
  });
  it("cuenta los objetos fuera de cajas y las líneas donde el inventario supera la estimación", () => {
    expect(outsideTotal(rooms)).toBe(2);
    const line = { kind: "libros", status: "deducted", note: "", estimated_volume_m3: "0.10", inventoried_volume_m3: "0.20", remaining_volume_m3: "0.00", inventory_exceeds_estimate: true, box_size: "pequena", fragile: false } as const;
    expect(exceeding([line, { ...line, kind: "ropa", inventory_exceeds_estimate: false }]).map((l) => l.kind)).toEqual(["libros"]);
  });
});
