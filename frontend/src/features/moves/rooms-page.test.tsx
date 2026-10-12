import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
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
