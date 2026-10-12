import { describe, expect, it } from "vitest";

import { DEFAULT_ROOM_TAB, parseRoomTab, ROOM_TABS, roomHref } from "./tab";

const M = "11111111-1111-4111-8111-111111111111";
const R = "55555555-5555-4555-8555-555555555555";

describe("parseRoomTab: pestaña activa en la URL (spec 12 R8.1/R8.2; decisión de la fase F)", () => {
  it("la lista cerrada es objects | analyze y la de por defecto es objects", () => {
    expect(ROOM_TABS).toEqual(["objects", "analyze"]);
    expect(DEFAULT_ROOM_TAB).toBe("objects");
  });

  it.each([
    ["objects", "objects"],
    ["analyze", "analyze"],
  ])("%s → %s", (raw, expected) => {
    expect(parseRoomTab(raw)).toBe(expected);
  });

  it.each([null, undefined, "", "OBJECTS", "Analyze", "otra", "objects ", "../x", "<script>", "analyze,objects", "__proto__", "constructor", "toString"])(
    "valor inválido %j → objects (nunca se usa tal cual)",
    (raw) => {
      expect(parseRoomTab(raw as string | null | undefined)).toBe("objects");
    },
  );

  it("un valor larguísimo cae en objects", () => {
    expect(parseRoomTab("a".repeat(10_000))).toBe("objects");
  });
});

describe("roomHref: enlace a una habitación conservando la pestaña", () => {
  it("construye la ruta solo con UUID y pestaña de la lista cerrada", () => {
    expect(roomHref(M, R, "objects")).toBe(`/moves/${M}/rooms/${R}`);
    expect(roomHref(M, R, "analyze")).toBe(`/moves/${M}/rooms/${R}?tab=analyze`);
  });

  it("A01/open redirect: un id que no es UUID no genera ruta", () => {
    expect(roomHref("../../evil", R, "analyze")).toBeNull();
    expect(roomHref(M, "//evil.com", "objects")).toBeNull();
  });
});
