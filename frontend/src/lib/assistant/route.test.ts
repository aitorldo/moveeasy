import { describe, expect, it } from "vitest";

import { FIELD_HELP_IDS } from "./field-help.generated";
import { knownFieldId, screenFromPath } from "./route";

const MOVE = "6f0c2a8e-5f4b-4a53-9b43-2d8f6f7a1111";
const ROOM = "11111111-2222-4333-8444-555555555555";

describe("screenFromPath", () => {
  it.each([
    ["/", "/"],
    ["/login", "/login"],
    ["/register", "/register"],
    ["/account", "/account"],
    ["/analyze", "/analyze"],
    ["/packing", "/"], // ruta retirada (spec 12, fase B): ya no tiene ayuda propia
    ["/moves", "/moves"],
    ["/moves/", "/moves"],
  ])("la ruta estática %s es la plantilla %s sin move_id", (path, route) => {
    expect(screenFromPath(path)).toEqual({ route, moveId: null });
  });

  it("convierte las rutas con ids en plantillas y separa el move_id", () => {
    expect(screenFromPath(`/moves/${MOVE}`)).toEqual({ route: "/moves/[id]", moveId: MOVE });
    expect(screenFromPath(`/moves/${MOVE}/rooms/${ROOM}`)).toEqual({
      route: "/moves/[id]/rooms/[roomId]",
      moveId: MOVE,
    });
    expect(screenFromPath(`/moves/${MOVE}/packing`)).toEqual({ route: "/moves/[id]/packing", moveId: MOVE });
    expect(screenFromPath(`/moves/${MOVE}/planner`)).toEqual({ route: "/moves/[id]/planner", moveId: MOVE });
    expect(screenFromPath(`/moves/${MOVE}/budget`)).toEqual({ route: "/moves/[id]/budget", moveId: MOVE });
  });

  it("nunca envía el id real dentro de la ruta", () => {
    expect(screenFromPath(`/moves/${MOVE}/rooms/${ROOM}`).route).not.toContain(MOVE);
    expect(screenFromPath(`/moves/${MOVE}/rooms/${ROOM}`).route).not.toContain(ROOM);
  });

  it.each([
    "/diagnostics",
    "/no-existe",
    "/moves/no-es-uuid",
    `/moves/${MOVE}/otra`,
    `/moves/${MOVE}/rooms`,
    `/moves/${MOVE}/rooms/${ROOM}/extra`,
    "/moves/[id]", // una plantilla escrita a mano en la URL no es una ruta
    "/login/../account",
  ])("una pantalla sin ayuda (%s) cae en `/` y sin move_id", (path) => {
    expect(screenFromPath(path)).toEqual({ route: "/", moveId: null });
  });

  it("ignora la query y el fragmento", () => {
    expect(screenFromPath("/moves?x=1#y")).toEqual({ route: "/moves", moveId: null });
  });

  it("toda ruta que produce está en el catálogo del servidor", () => {
    const paths = ["/", "/login", "/moves", `/moves/${MOVE}`, `/moves/${MOVE}/packing`, `/moves/${MOVE}/rooms/${ROOM}`];
    for (const path of paths) expect(FIELD_HELP_IDS).toHaveProperty([screenFromPath(path).route]);
  });
});

describe("knownFieldId", () => {
  it("solo devuelve ids que la ruta conoce", () => {
    expect(knownFieldId("/moves", "move_date")).toBe("move_date");
    expect(knownFieldId("/moves", "login_email")).toBeNull();
    expect(knownFieldId("/moves", null)).toBeNull();
    expect(knownFieldId("/ruta-rara", "move_date")).toBeNull();
  });
});
