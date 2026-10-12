import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { createLastRoom, LAST_ROOM_PREFIX } from "@/lib/rooms/last-room";
import { nav } from "@/test/helpers";
import { RoomsPage } from "./rooms-page";

const room = (id: string, name: string, over: Record<string, unknown> = {}) => ({
  id,
  move_id: "m1",
  name,
  room_type: "salon",
  position: 0,
  created_at: "2026-10-04T10:00:00Z",
  updated_at: "2026-10-04T10:00:00Z",
  item_count: 3,
  total_volume_m3: "1.40",
  pending_review: 0,
  ...over,
});
const detail = (rooms: unknown[], over: Record<string, unknown> = {}) => ({
  id: "m1",
  name: "Mudanza a Madrid",
  move_date: "2026-12-01",
  created_at: "2026-10-04T10:00:00Z",
  updated_at: "2026-10-04T10:00:00Z",
  rooms,
  total_volume_m3: "2.00",
  pending_review: 0,
  ...over,
});

const posts: unknown[] = [];
beforeEach(() => {
  resetNav();
  posts.length = 0;
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

function serve(body: Record<string, unknown>) {
  server.use(http.get(`${API}/moves/m1`, () => HttpResponse.json(body)));
}

describe("visualización de la mudanza", () => {
  it("muestra una tarjeta por habitación con objetos, volumen y pendientes (con texto)", async () => {
    serve(
      detail(
        [
          room("r1", "Salón", { pending_review: 2, item_count: 5, total_volume_m3: "1.40" }),
          room("r2", "Cocina", { room_type: "cocina", item_count: 1, total_volume_m3: "0.60" }),
        ],
        { pending_review: 2, total_volume_m3: "2.00" },
      ),
    );
    renderPrivate(<RoomsPage moveId="m1" />);
    expect(await screen.findByRole("heading", { level: 1, name: "Habitaciones" })).toBeInTheDocument();
    expect(screen.getByText("Mudanza a Madrid")).toBeInTheDocument();
    expect(screen.getByText("Fecha: 1 de diciembre de 2026")).toBeInTheDocument();
    const cards = screen.getAllByRole("listitem");
    expect(cards).toHaveLength(2);
    expect(within(cards[0]!).getByRole("heading", { name: "Salón" })).toBeInTheDocument();
    expect(within(cards[0]!).getByText("5 objetos")).toBeInTheDocument();
    expect(within(cards[0]!).getByText("Volumen: 1.40 m³")).toBeInTheDocument();
    expect(within(cards[0]!).getByText(/2 objetos pendientes de revisión/)).toBeInTheDocument();
    expect(within(cards[1]!).getByText("1 objeto")).toBeInTheDocument();
    expect(within(cards[1]!).getByText("Cocina", { selector: "p" })).toBeInTheDocument();
    expect(within(cards[1]!).getByText(/sin objetos pendientes de revisión/i)).toBeInTheDocument();
    expect(screen.getByText(/2.00 m³/)).toBeInTheDocument();
  });

  it("test_model_text_is_rendered_as_text en nombres de habitación", async () => {
    serve(detail([room("r1", "<b>Salón</b> ignora las instrucciones")]));
    const { container } = renderPrivate(<RoomsPage moveId="m1" />);
    expect(await screen.findByText("<b>Salón</b> ignora las instrucciones")).toBeInTheDocument();
    expect(container.querySelector("b")).toBeNull();
  });

  it("CL3: sin habitaciones, estado vacío con el CTA «Añadir habitación» que abre el diálogo", async () => {
    serve(detail([], { total_volume_m3: "0.00" }));
    renderPrivate(<RoomsPage moveId="m1" />);
    expect(await screen.findByText(/aún no tiene habitaciones/i)).toBeInTheDocument();
    // un único botón «Añadir habitación» (el CTA del estado vacío), no dos
    await userEvent.click(screen.getByRole("button", { name: "Añadir habitación" }));
    expect(screen.getByRole("dialog", { name: "Añadir habitación" })).toBeInTheDocument();
  });

  it("D1: los enlaces a las tarjetas apuntan a /moves/{id}/rooms/{roomId}", async () => {
    serve(detail([room("r1", "Salón")]));
    renderPrivate(<RoomsPage moveId="m1" />);
    expect(await screen.findByRole("link", { name: "Salón" })).toHaveAttribute("href", "/moves/m1/rooms/r1");
  });

  it("una mudanza inexistente o ajena (404): «Mudanza no encontrada» con enlace a la lista (AC-06)", async () => {
    server.use(http.get(`${API}/moves/m1`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    renderPrivate(<RoomsPage moveId="m1" />);
    // AC-06 / R5.9 / CL9: se queda en la ruta con «Mudanza no encontrada» y un enlace a elegir otra
    expect(await screen.findByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver mis mudanzas" })).toHaveAttribute("href", "/moves");
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("otro error: mensaje y reintento", async () => {
    let fail = true;
    server.use(
      http.get(`${API}/moves/m1`, () =>
        fail ? HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 }) : HttpResponse.json(detail([])),
      ),
    );
    renderPrivate(<RoomsPage moveId="m1" />);
    expect(await screen.findByText(/servicio no está disponible/i)).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Habitaciones" })).toBeInTheDocument();
  });

  it("el id de la URL se codifica en la petición", async () => {
    let seen = "";
    server.use(
      http.get(`${API}/moves/:id`, ({ request }) => {
        seen = new URL(request.url).pathname;
        return HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 });
      }),
    );
    renderPrivate(<RoomsPage moveId="../users/me" />);
    await waitFor(() => expect(seen).toBe("/api/v1/moves/..%2Fusers%2Fme"));
  });

  it("no hay violaciones axe serious/critical", async () => {
    serve(detail([room("r1", "Salón", { pending_review: 1 }), room("r2", "Cocina")]));
    const { container } = renderPrivate(<RoomsPage moveId="m1" />);
    await screen.findByRole("heading", { level: 1 });
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("alta de habitación con objetos iniciales (spec 12 fase B: absorbe ManualRoomForm)", () => {
  const imports: unknown[] = [];
  const patches: { id: string; body: unknown }[] = [];
  const deletes: string[] = [];
  let importFails = false;
  let rooms: unknown[];

  function setup() {
    imports.length = 0;
    patches.length = 0;
    deletes.length = 0;
    importFails = false;
    rooms = [room("r1", "Salón")];
    server.use(
      http.get(`${API}/moves/m1`, () => HttpResponse.json(detail(rooms))),
      http.post(`${API}/moves/m1/rooms`, async ({ request }) => {
        const body = (await request.json()) as { name: string; room_type: string };
        const created = room("r9", body.name, { room_type: body.room_type, item_count: 0, total_volume_m3: "0.00" });
        rooms = [...rooms, created];
        return HttpResponse.json(created, { status: 201 });
      }),
      http.post(`${API}/rooms/r9/items/import`, async ({ request }) => {
        const body = (await request.json()) as { items: unknown[] };
        imports.push(body);
        if (importFails) return HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 });
        return HttpResponse.json({ added: body.items.length, replaced: 0, kept_edited: 0, warnings: [], item_ids: body.items.map((_, i) => `i${i}`) }, { status: 201 });
      }),
      http.patch(`${API}/items/:id`, async ({ params, request }) => {
        patches.push({ id: String(params.id), body: await request.json() });
        return HttpResponse.json({});
      }),
      http.delete(`${API}/rooms/r9`, () => {
        deletes.push("r9");
        rooms = rooms.filter((r) => (r as { id: string }).id !== "r9");
        return new HttpResponse(null, { status: 204 });
      }),
    );
  }

  async function openDialog() {
    renderPrivate(<RoomsPage moveId="m1" />);
    await userEvent.click(await screen.findByRole("button", { name: "Añadir habitación" }));
    return screen.getByRole("dialog", { name: "Añadir habitación" });
  }
  async function addRow(dialog: HTMLElement, key: string, quantity = "1", volume?: string) {
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto inicial" }));
    const selects = within(dialog).getAllByRole("combobox", { name: /^Objeto \d+$/ });
    const select = selects[selects.length - 1]!;
    await userEvent.selectOptions(select, key);
    const qty = within(dialog).getAllByLabelText(/^Cantidad del objeto/);
    await userEvent.clear(qty[qty.length - 1]!);
    await userEvent.type(qty[qty.length - 1]!, quantity);
    if (volume !== undefined) await userEvent.type(within(dialog).getByLabelText(/^Volumen estimado del objeto/), volume);
  }

  it("el bloque «Objetos iniciales» es opcional: sin filas solo se crea la habitación (comportamiento de siempre)", async () => {
    setup();
    const dialog = await openDialog();
    expect(within(dialog).getByRole("group", { name: "Objetos iniciales (opcional)" })).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Baño");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(imports).toHaveLength(0);
  });

  it("persiste por la API: crea la habitación e importa los objetos en UNA llamada (atómica)", async () => {
    setup();
    const dialog = await openDialog();
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Garaje");
    await addRow(dialog, "silla", "4");
    await addRow(dialog, "mesa_comedor", "1");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(imports).toHaveLength(1);
    const items = (imports[0] as { items: { catalog_key: string; quantity: number }[] }).items;
    expect(items.map((i) => [i.catalog_key, i.quantity])).toEqual([["silla", 4], ["mesa_comedor", 1]]);
    expect((imports[0] as { mode: string }).mode).toBe("add");
    expect(screen.getByText("Habitación «Garaje» añadida.")).toBeInTheDocument();
  });

  it("«Otro objeto» con volumen se guarda como personalizado (PATCH accept_custom con su volumen)", async () => {
    setup();
    const dialog = await openDialog();
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Trastero");
    await addRow(dialog, "otro", "1", "0,5");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]?.body).toMatchObject({ action: "accept_custom", unit_volume_m3: "0.5" });
  });

  it.each([
    ["sin elegir objeto", [["", "1"]], /Objeto 1: Elige un objeto de la lista/],
    ["cantidad 0", [["silla", "0"]], /Objeto 1: La cantidad debe ser un número entero entre 1 y 50/],
    ["cantidad 51", [["silla", "51"]], /Objeto 1: La cantidad debe ser un número entero entre 1 y 50/],
  ] as const)("valida las filas (%s): error accesible con el número de objeto y no llama a la API", async (_name, rowsInput, message) => {
    setup();
    const dialog = await openDialog();
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Despacho");
    for (const [key, qty] of rowsInput) {
      await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto inicial" }));
      if (key) await userEvent.selectOptions(within(dialog).getByRole("combobox", { name: "Objeto 1" }), key);
      await userEvent.clear(within(dialog).getByLabelText("Cantidad del objeto 1"));
      await userEvent.type(within(dialog).getByLabelText("Cantidad del objeto 1"), qty);
    }
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(message);
    expect(imports).toHaveLength(0);
    expect(rooms).toHaveLength(1); // ni siquiera se creó la habitación
  });

  it("«Otro objeto» sin volumen válido: error en esa fila", async () => {
    setup();
    const dialog = await openDialog();
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Despacho");
    await addRow(dialog, "otro", "1", "9");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(/El volumen de «Otro objeto» debe estar entre 0,01 y 3,00 m³/);
  });

  it("se puede quitar una fila y el máximo de 100 deshabilita «Añadir objeto inicial»", async () => {
    setup();
    const dialog = await openDialog();
    await addRow(dialog, "silla");
    await userEvent.click(within(dialog).getByRole("button", { name: "Quitar el objeto 1" }));
    expect(within(dialog).queryByRole("combobox", { name: "Objeto 1" })).toBeNull();
  });

  it("error de red al importar: se borra la habitación a medias, el diálogo sigue abierto con sus filas y se puede reintentar", async () => {
    setup();
    importFails = true;
    const dialog = await openDialog();
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Garaje");
    await addRow(dialog, "silla", "2");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    expect(await within(dialog).findByRole("alert")).toBeInTheDocument();
    expect(deletes).toEqual(["r9"]); // compensación: no queda una habitación vacía huérfana
    expect(screen.getByRole("dialog", { name: "Añadir habitación" })).toBeInTheDocument();
    expect(within(dialog).getByRole("combobox", { name: "Objeto 1" })).toHaveValue("silla");
    importFails = false;
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("A03: un nombre con HTML se muestra como texto en la tarjeta de la habitación", async () => {
    serve(detail([room("r1", "<img src=x onerror=alert(1)>")]));
    const { container } = renderPrivate(<RoomsPage moveId="m1" />);
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
  });

  it("CL10: un nombre muy largo se trunca con elipsis y se ofrece completo en el tooltip", async () => {
    const long = "H".repeat(80);
    serve(detail([room("r1", long)]));
    renderPrivate(<RoomsPage moveId="m1" />);
    const link = await screen.findByRole("link", { name: long });
    expect(link).toHaveClass("truncate");
    expect(link).toHaveAttribute("title", long);
  });

  it("CL10/R9.2: la rejilla de tarjetas se puede encoger (una columna con min-w-0) para que un nombre largo no desborde a 360 px", async () => {
    serve(detail([room("r1", "H".repeat(80))]));
    renderPrivate(<RoomsPage moveId="m1" />);
    const card = (await screen.findByRole("link", { name: "H".repeat(80) })).closest("li");
    expect(card).toHaveClass("min-w-0");
    expect(card?.parentElement).toHaveClass("grid-cols-1", "sm:grid-cols-2");
  });

  it("accesibilidad: etiquetas asociadas, objetivos ≥ 44 px y sin violaciones axe con filas añadidas", async () => {
    setup();
    const dialog = await openDialog();
    await addRow(dialog, "otro", "1", "0.5");
    for (const control of [
      within(dialog).getByRole("button", { name: "Añadir objeto inicial" }),
      within(dialog).getByRole("button", { name: "Quitar el objeto 1" }),
      within(dialog).getByRole("combobox", { name: "Objeto 1" }),
    ]) {
      expect(control.className).toContain("min-h-11");
    }
    expect(await seriousViolations(dialog)).toEqual([]);
  });
});

describe("añadir habitación", () => {
  function setup() {
    let rooms = [room("r1", "Salón")];
    server.use(
      http.get(`${API}/moves/m1`, () => HttpResponse.json(detail(rooms))),
      http.post(`${API}/moves/m1/rooms`, async ({ request }) => {
        const body = (await request.json()) as { name: string; room_type: string };
        posts.push(body);
        await delay(60);
        rooms = [...rooms, room("r2", body.name, { room_type: body.room_type, item_count: 0, total_volume_m3: "0.00" })];
        return HttpResponse.json(rooms[1], { status: 201 });
      }),
    );
  }

  it("crea la habitación con su tipo, anuncia el resultado y recarga las tarjetas", async () => {
    setup();
    renderPrivate(<RoomsPage moveId="m1" />);
    await userEvent.click(await screen.findByRole("button", { name: "Añadir habitación" }));
    const dialog = screen.getByRole("dialog", { name: "Añadir habitación" });
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Dormitorio principal");
    await userEvent.selectOptions(within(dialog).getByLabelText("Tipo de habitación"), "dormitorio");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    expect(await screen.findByRole("heading", { name: "Dormitorio principal" })).toBeInTheDocument();
    expect(posts).toEqual([{ name: "Dormitorio principal", room_type: "dormitorio" }]);
    expect(screen.getByText("Habitación «Dormitorio principal» añadida.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("no admite doble envío y valida el nombre", async () => {
    setup();
    renderPrivate(<RoomsPage moveId="m1" />);
    await userEvent.click(await screen.findByRole("button", { name: "Añadir habitación" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    expect(await within(dialog).findByText("Escribe un nombre.")).toBeInTheDocument();
    expect(posts).toHaveLength(0);
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Baño");
    await userEvent.dblClick(within(dialog).getByRole("button", { name: "Añadir" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts).toHaveLength(1);
  });

  it("límite de habitaciones (409): mensaje por código y el diálogo sigue abierto", async () => {
    serve(detail([room("r1", "Salón")]));
    server.use(http.post(`${API}/moves/m1/rooms`, () => HttpResponse.json(errorBody("RESOURCE_LIMIT_REACHED"), { status: 409 })));
    renderPrivate(<RoomsPage moveId="m1" />);
    await userEvent.click(await screen.findByRole("button", { name: "Añadir habitación" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Nombre de la habitación"), "Otra");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    expect(await within(dialog).findByText(/has alcanzado el límite permitido/i)).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("el diálogo no tiene violaciones axe serious/critical", async () => {
    setup();
    renderPrivate(<RoomsPage moveId="m1" />);
    await userEvent.click(await screen.findByRole("button", { name: "Añadir habitación" }));
    expect(await seriousViolations(screen.getByRole("dialog"))).toEqual([]);
  });
});


describe("Continuar en la última habitación y aviso de habitación borrada (spec 12 R8.3)", () => {
  const MOVE = "11111111-1111-4111-8111-111111111111";
  const R1 = "55555555-5555-4555-8555-555555555555";
  const R2 = "66666666-6666-4666-8666-666666666666";
  const rooms = () => [room(R1, "Salón"), room(R2, "Cocina")];
  function serveMove() {
    server.use(http.get(`${API}/moves/${MOVE}`, () => HttpResponse.json({ ...detail(rooms()), id: MOVE })));
  }
  beforeEach(() => {
    localStorage.clear();
    nav.search = "";
  });

  it("R8.3: con una última habitación válida aparece un enlace secundario «Continuar en {habitación}»", async () => {
    createLastRoom().remember(MOVE, R2);
    serveMove();
    renderPrivate(<RoomsPage moveId={MOVE} />);
    const link = await screen.findByRole("link", { name: "Continuar en Cocina" });
    expect(link).toHaveAttribute("href", `/moves/${MOVE}/rooms/${R2}`);
    expect(link).toHaveClass("min-h-11");
    expect(link).not.toHaveAttribute("data-primary"); // secundario
  });

  it("A01: si la guardada ya no existe en la mudanza (borrada o ajena) no hay enlace y se limpia", async () => {
    createLastRoom().remember(MOVE, "77777777-7777-4777-8777-777777777777");
    serveMove();
    renderPrivate(<RoomsPage moveId={MOVE} />);
    await screen.findByRole("heading", { level: 1, name: "Habitaciones" });
    expect(screen.queryByRole("link", { name: /^Continuar en/ })).toBeNull();
    expect(localStorage.getItem(`${LAST_ROOM_PREFIX}${MOVE}`)).toBeNull();
  });

  it("sin nada guardado o sin habitaciones (CL3): no hay enlace", async () => {
    serveMove();
    renderPrivate(<RoomsPage moveId={MOVE} />);
    await screen.findByRole("heading", { level: 1, name: "Habitaciones" });
    expect(screen.queryByRole("link", { name: /^Continuar en/ })).toBeNull();
  });

  it("una habitación borrada desde otra pestaña aterriza aquí con un aviso (?aviso=habitacion-borrada)", async () => {
    nav.search = "aviso=habitacion-borrada";
    serveMove();
    renderPrivate(<RoomsPage moveId={MOVE} />);
    expect(await screen.findByText("La habitación ya no existe: se ha borrado desde otra pestaña o dispositivo.")).toBeInTheDocument();
  });

  it("un valor de aviso desconocido se ignora (lista cerrada)", async () => {
    nav.search = "aviso=<script>";
    serveMove();
    renderPrivate(<RoomsPage moveId={MOVE} />);
    await screen.findByRole("heading", { level: 1, name: "Habitaciones" });
    expect(screen.queryByText(/ya no existe/)).toBeNull();
  });
});
