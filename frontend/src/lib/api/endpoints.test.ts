import { describe, expect, it, vi } from "vitest";

import { createEndpoints } from "./endpoints";

function setup() {
  const request = vi.fn(async (_path: string, _options?: unknown) => ({}) as unknown);
  return { api: createEndpoints({ request } as never), request };
}

describe("endpoints tipados", () => {
  it("me / cuota", async () => {
    const { api, request } = setup();
    await api.me();
    expect(request).toHaveBeenCalledWith("/api/v1/users/me");
  });

  it("deleteAccount manda la contraseña por DELETE", async () => {
    const { api, request } = setup();
    await api.deleteAccount("mi-contraseña");
    expect(request).toHaveBeenCalledWith("/api/v1/users/me", { method: "DELETE", json: { password: "mi-contraseña" } });
  });

  it("analyzeRoom envía un FormData con `file` y `room_type`", async () => {
    const { api, request } = setup();
    const file = new File([new Uint8Array([1, 2, 3])], "salon.jpg", { type: "image/jpeg" });
    await api.analyzeRoom(file, "salon");
    const [path, options] = request.mock.calls[0] as unknown as [string, { method: string; form: FormData }];
    expect(path).toBe("/api/v1/rooms/analyze");
    expect(options.method).toBe("POST");
    expect(options.form.get("room_type")).toBe("salon");
    expect((options.form.get("file") as File).name).toBe("salon.jpg");
  });

  it("estimatePacking envía el JSON tal cual", async () => {
    const { api, request } = setup();
    const body = { content_level: "normal", rooms: [] } as const;
    await api.estimatePacking(body as never);
    expect(request).toHaveBeenCalledWith("/api/v1/packing/estimate", { method: "POST", json: body });
  });

  it("health sin autenticación", async () => {
    const { api, request } = setup();
    await api.healthLive();
    await api.healthReady();
    expect(request).toHaveBeenNthCalledWith(1, "/health/live", { auth: false });
    expect(request).toHaveBeenNthCalledWith(2, "/health/ready", { auth: false });
  });

  it("endpoints de mudanzas: rutas, métodos y cuerpos", async () => {
    const { api, request } = setup();
    await api.listMoves();
    await api.createMove({ name: "Madrid", move_date: null });
    await api.getMove("abc");
    await api.updateMove("abc", { name: "Nuevo" });
    await api.deleteMove("abc");
    await api.createRoom("abc", { name: "Salón", room_type: "salon" });
    expect(request.mock.calls.map((c) => [c[0], (c[1] as { method?: string } | undefined)?.method])).toEqual([
      ["/api/v1/moves", undefined],
      ["/api/v1/moves", "POST"],
      ["/api/v1/moves/abc", undefined],
      ["/api/v1/moves/abc", "PATCH"],
      ["/api/v1/moves/abc", "DELETE"],
      ["/api/v1/moves/abc/rooms", "POST"],
    ]);
  });

  it("los ids de la URL se codifican: no se puede salir de la ruta", async () => {
    const { api, request } = setup();
    await api.getMove("../users/me?x=1#");
    expect(request.mock.calls[0]?.[0]).toBe("/api/v1/moves/..%2Fusers%2Fme%3Fx%3D1%23");
  });
});
