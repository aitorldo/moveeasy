import { describe, expect, it } from "vitest";

import { ROOM_TYPES } from "@/lib/api/types";
import { roomArtClass, roomRenderFor, ROOM_ART_CLASS } from "./room-image";

describe("roomRenderFor (spec 14h §3.5)", () => {
  it.each([
    ["salon", "room-living"],
    ["dormitorio", "bedroom"],
    ["cocina", "kitchen-tools"],
    ["despacho", "office"],
    ["comedor", "dining"],
  ])("%s → %s", (type, render) => {
    expect(roomRenderFor(type)).toBe(render);
  });

  it("el resto de tipos reales del repo usa box-stack", () => {
    for (const type of ROOM_TYPES.filter((t) => !["salon", "dormitorio", "cocina", "despacho", "comedor"].includes(t))) {
      expect(roomRenderFor(type)).toBe("box-stack");
    }
  });

  it("un tipo desconocido, vacío o heredado de Object usa box-stack", () => {
    expect(roomRenderFor("jardin")).toBe("box-stack");
    expect(roomRenderFor("")).toBe("box-stack");
    expect(roomRenderFor("constructor")).toBe("box-stack");
    expect(roomRenderFor("__proto__")).toBe("box-stack");
  });

  it("todo tipo real tiene una clase de ilustración", () => {
    for (const type of ROOM_TYPES) expect(roomArtClass(type)).toBe(ROOM_ART_CLASS[roomRenderFor(type)]);
  });
});
