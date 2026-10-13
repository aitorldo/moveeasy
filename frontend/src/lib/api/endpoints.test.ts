import { describe, expect, it, vi } from "vitest";

import { createEndpoints } from "./endpoints";

function setup() {
  const request = vi.fn(async (_path: string, _options?: unknown) => ({}) as unknown);
  const stream = vi.fn(async (_path: string, _options?: unknown) => new Response("ok"));
  const download = vi.fn(async (_path: string, _accept: string, _options?: unknown) => new Blob(["%PDF"]));
  return { api: createEndpoints({ request, stream, download } as never), request, stream, download };
}

describe("endpoints tipados", () => {
  it("perfil de la mudanza (spec 13): lee y cambia parcialmente", async () => {
    const { api, request } = setup();
    const signal = new AbortController().signal;
    await api.moveProfile("m/1", signal);
    expect(request).toHaveBeenCalledWith("/api/v1/moves/m%2F1/profile", { signal });
    await api.patchMoveProfile("m1", { chosen_scenario: null, origin: { floor: 2 } });
    expect(request).toHaveBeenLastCalledWith("/api/v1/moves/m1/profile", {
      method: "PATCH",
      json: { chosen_scenario: null, origin: { floor: 2 } },
    });
  });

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
    // Siempre nombre normalizado: el original del dispositivo puede llevar datos personales (spec 10)
    expect((options.form.get("file") as File).name).toBe("foto.jpg");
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

  it("catálogo: la búsqueda se codifica y sin texto no hay query", async () => {
    const { api, request } = setup();
    await api.catalog();
    await api.catalog("sofá & más?");
    expect(request.mock.calls.map((c) => c[0])).toEqual(["/api/v1/catalog", "/api/v1/catalog?q=sof%C3%A1%20%26%20m%C3%A1s%3F"]);
  });

  it("habitaciones y objetos: rutas y métodos", async () => {
    const { api, request } = setup();
    await api.getRoom("r");
    await api.updateRoom("r", { name: "X" });
    await api.deleteRoom("r");
    await api.addItem("r", { quantity: 1, notes: "", catalog_key: "silla" });
    await api.updateItem("i", { quantity: 2 });
    await api.deleteItem("i");
    expect(request.mock.calls.map((c) => [c[0], (c[1] as { method?: string } | undefined)?.method])).toEqual([
      ["/api/v1/rooms/r", undefined],
      ["/api/v1/rooms/r", "PATCH"],
      ["/api/v1/rooms/r", "DELETE"],
      ["/api/v1/rooms/r/items", "POST"],
      ["/api/v1/items/i", "PATCH"],
      ["/api/v1/items/i", "DELETE"],
    ]);
  });

  it("assistantChat usa el stream por POST y pasa la señal de cancelación", async () => {
    const { api, stream } = setup();
    const controller = new AbortController();
    const body = {
      messages: [{ role: "user", content: "hola" }],
      screen_context: { route: "/moves", field_id: null, move_id: null },
    };
    await api.assistantChat(body, controller.signal);
    expect(stream).toHaveBeenCalledWith("/api/v1/assistant/chat", {
      method: "POST",
      json: body,
      signal: controller.signal,
    });
  });

  it("assistantFeedback manda solo metadatos por POST", async () => {
    const { api, request } = setup();
    const body = { message_id: "6f0c2a8e-5f4b-4a53-9b43-2d8f6f7a1111", rating: "up", route: "/moves" };
    await api.assistantFeedback(body);
    expect(request).toHaveBeenCalledWith("/api/v1/assistant/feedback", { method: "POST", json: body });
  });
});

describe("etiquetas de cajas (spec 08)", () => {
  it("boxLabelsPdf pide el PDF con formato y nivel, sin room_id si no hay filtro", async () => {
    const { api, download } = setup();
    await api.boxLabelsPdf("m1", { layout: "sheet_a4", contentLevel: "normal" });
    expect(download).toHaveBeenCalledWith("/api/v1/moves/m1/box-labels.pdf?layout=sheet_a4&content_level=normal", "application/pdf", { signal: undefined });
  });

  it("boxLabelsPdf añade room_id y codifica los ids que vienen de la URL", async () => {
    const { api, download } = setup();
    await api.boxLabelsPdf("a/b?c", { layout: "single_a6", contentLevel: "abundante", roomId: "r 1&x=y" });
    const [path] = download.mock.calls[0] as unknown as [string];
    expect(path).toBe("/api/v1/moves/a%2Fb%3Fc/box-labels.pdf?layout=single_a6&content_level=abundante&room_id=r+1%26x%3Dy");
  });
});

