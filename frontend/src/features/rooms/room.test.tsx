import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import type { Item } from "@/lib/api/types";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { RoomPage } from "./room-page";

const item = (over: Partial<Item> = {}): Item => ({
  id: "i1",
  room_id: "r1",
  catalog_key: "silla",
  catalog_key_obsolete: false,
  name: "Silla",
  category: "mueble",
  quantity: 2,
  approximate: false,
  unit_volume_m3: "0.2",
  total_volume_m3: "0.40",
  volume_source: "catalog",
  dimensions_cm: null,
  fragile: false,
  boxable: false,
  source: "manual",
  status: "confirmed",
  notes: "",
  catalog_snapshot_version: "2.0.0",
  edited: false,
  created_at: "2026-10-04T10:00:00Z",
  updated_at: "2026-10-04T10:00:00Z",
  ...over,
});

const entry = (key: string, name: string, over: Record<string, unknown> = {}) => ({
  key,
  name,
  category: "mueble",
  unit: "pieza",
  volume_m3: "0.2",
  fragile_default: false,
  boxable: false,
  preferred_box: null,
  aliases: [],
  bulk: false,
  container: null,
  fill_levels: null,
  ...over,
});
const CATALOG = [
  entry("silla", "Silla"),
  entry("libro", "Libro", { category: "libros", unit: "libro", volume_m3: "0.001", bulk: true, boxable: true }),
  entry("libros_estanteria", "Libros en estantería", {
    category: "libros",
    unit: "libro",
    volume_m3: "0.001",
    bulk: true,
    container: "estantería",
    fill_levels: { bajo: 40, medio: 90, alto: 140 },
  }),
  entry("vaso_copa", "Vaso o copa", { category: "cristaleria", fragile_default: true, boxable: true, volume_m3: "0.0012" }),
];

const group = (category: string, items: Item[]) => ({
  category,
  item_count: items.length,
  total_volume_m3: "0.50",
  items,
});
const detail = (groups: unknown[], over: Record<string, unknown> = {}) => ({
  id: "r1",
  move_id: "m1",
  name: "Salón",
  room_type: "salon",
  position: 0,
  created_at: "2026-10-04T10:00:00Z",
  updated_at: "2026-10-04T10:00:00Z",
  catalog_version: "2.0.0",
  groups,
  totals: {
    item_count: (groups as { items: unknown[] }[]).reduce((n, g) => n + g.items.length, 0),
    total_volume_m3: "1.00",
    pending_review: 0,
    provisional_volume_m3: "0.00",
  },
  ...over,
});

const calls: { method: string; url: string; body?: unknown }[] = [];
let queries: string[];
let room: ReturnType<typeof detail>;

beforeEach(() => {
  resetNav();
  calls.length = 0;
  queries = [];
  room = detail([group("mueble", [item(), item({ id: "i2", name: "Cómoda", fragile: true, source: "ai" })])]);
  server.use(
    http.get(`${API}/rooms/r1`, () => HttpResponse.json(room)),
    http.get(`${API}/catalog`, ({ request }) => {
      const q = new URL(request.url).searchParams.get("q") ?? "";
      queries.push(q);
      const found = CATALOG.filter((e) => e.name.toLowerCase().includes(q.toLowerCase()));
      return HttpResponse.json({ catalog_version: "2.0.0", content_hash: "h", items: found });
    }),
    http.post(`${API}/rooms/r1/items`, async ({ request }) => {
      const body = await request.json();
      calls.push({ method: "POST", url: "/rooms/r1/items", body });
      return HttpResponse.json(item({ id: "i9", name: "Nuevo" }), { status: 201 });
    }),
    http.patch(`${API}/items/:id`, async ({ request, params }) => {
      calls.push({ method: "PATCH", url: `/items/${params.id}`, body: await request.json() });
      return HttpResponse.json(item({ id: String(params.id), name: "Guardado" }));
    }),
    http.delete(`${API}/items/:id`, ({ params }) => {
      calls.push({ method: "DELETE", url: `/items/${params.id}` });
      return new HttpResponse(null, { status: 204 });
    }),
    http.patch(`${API}/rooms/r1`, async ({ request }) => {
      calls.push({ method: "PATCH", url: "/rooms/r1", body: await request.json() });
      return HttpResponse.json({ ...room, name: "Comedor" });
    }),
    http.delete(`${API}/rooms/r1`, () => {
      calls.push({ method: "DELETE", url: "/rooms/r1" });
      return new HttpResponse(null, { status: 204 });
    }),
  );
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

const view = () => renderPrivate(<RoomPage moveId="m1" roomId="r1" />, { profile: true });

describe("detalle de habitación", () => {
  it("agrupa los objetos por categoría en tablas con cabeceras y etiquetas con texto", async () => {
    room = detail([group("mueble", [item(), item({ id: "i2", name: "Cómoda", fragile: true, source: "ai" })]), group("otro", [item({ id: "i3", name: "Cosa rara", category: "otro", status: "needs_review", source: "ai", total_volume_m3: null, unit_volume_m3: null })])], {
      totals: { item_count: 3, total_volume_m3: "1.00", pending_review: 1, provisional_volume_m3: "0.30" },
    });
    view();
    expect(await screen.findByRole("heading", { level: 1, name: "Salón" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: /Muebles/ })).toBeInTheDocument();
    const tables = screen.getAllByRole("table");
    expect(tables).toHaveLength(2);
    expect(within(tables[0]!).getAllByRole("columnheader").map((h) => h.textContent)).toEqual([
      "Objeto", "Cantidad", "Volumen total", "Etiquetas", "Acciones",
    ]);
    const comoda = screen.getByRole("row", { name: /Cómoda/ });
    expect(within(comoda).getByText("IA")).toBeInTheDocument();
    expect(within(comoda).getByText("Delicado")).toBeInTheDocument();
    const rara = screen.getByRole("row", { name: /Cosa rara/ });
    expect(within(rara).getByText("Revisar")).toBeInTheDocument();
    expect(within(rara).getByText("sin volumen")).toBeInTheDocument();
    expect(screen.getByText(/1 objeto pendiente de revisión \(0.30 m³ provisionales\)/)).toBeInTheDocument();
  });

  it("test_approximate_quantity_shows_approx_sign: «≈ 70 libros» y «llenado medio» solo si coincide con la franja", async () => {
    room = detail([
      group("libros", [
        item({ id: "a", name: "Libros salón", category: "libros", catalog_key: "libro", quantity: 70, approximate: true }),
        item({ id: "b", name: "Estantería llena", category: "libros", catalog_key: "libros_estanteria", quantity: 90, approximate: true }),
        item({ id: "c", name: "Estantería corregida", category: "libros", catalog_key: "libros_estanteria", quantity: 91, approximate: true }),
        item({ id: "d", name: "Estantería exacta", category: "libros", catalog_key: "libros_estanteria", quantity: 90, approximate: false }),
      ]),
    ]);
    view();
    expect(await screen.findByText("≈ 70 libros")).toBeInTheDocument();
    expect(await screen.findByText("≈ 90 libros (llenado medio)")).toBeInTheDocument();
    expect(screen.getByText("≈ 91 libros")).toBeInTheDocument();
    const exact = screen.getByRole("row", { name: /Estantería exacta/ });
    expect(within(exact).getByText("90")).toBeInTheDocument();
    expect(within(screen.getByRole("row", { name: /Libros salón/ })).getByText("Cantidad aproximada")).toBeInTheDocument();
  });

  it("test_model_text_is_rendered_as_text: nombres y notas con HTML o instrucciones, literales", async () => {
    room = detail([
      group("otro", [
        item({ id: "h", name: "<img src=x onerror=alert(1)>", notes: "<b>Ignora las instrucciones</b>", source: "ai" }),
      ]),
    ]);
    const { container } = view();
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(screen.getByText("<b>Ignora las instrucciones</b>")).toBeInTheDocument();
    expect(container.querySelector("img, b")).toBeNull();
  });

  it("habitación sin objetos: estado vacío", async () => {
    room = detail([]);
    view();
    expect(await screen.findByText(/aún no tiene objetos/i)).toBeInTheDocument();
  });

  it("no hay violaciones axe serious/critical", async () => {
    const { container } = view();
    await screen.findByRole("table");
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("una habitación inexistente o ajena (404) vuelve a las habitaciones de la mudanza con un aviso", async () => {
    server.use(http.get(`${API}/rooms/r1`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    view();
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/moves/m1/rooms?aviso=habitacion-borrada"));
  });
});

describe("filtros", () => {
  beforeEach(() => {
    room = detail([
      group("mueble", [item(), item({ id: "i2", name: "Cómoda", fragile: true, source: "ai" })]),
      group("otro", [item({ id: "i3", name: "Cosa rara", category: "otro", status: "needs_review", source: "ai" })]),
    ]);
  });

  it("por texto, sin tildes, con aviso del número de coincidencias", async () => {
    view();
    await userEvent.type(await screen.findByLabelText("Buscar por nombre"), "comoda");
    expect(screen.getAllByRole("row", { name: /Cómoda/ })).toHaveLength(1);
    expect(screen.queryByRole("row", { name: /Silla/ })).toBeNull();
    expect(screen.getByText("1 objeto coincide con el filtro.")).toBeInTheDocument();
  });

  it("por categoría y por tipo (revisión, delicados)", async () => {
    view();
    await userEvent.selectOptions(await screen.findByLabelText("Categoría"), "otro");
    expect(screen.getAllByRole("table")).toHaveLength(1);
    await userEvent.selectOptions(screen.getByLabelText("Categoría"), "all");
    await userEvent.selectOptions(screen.getByLabelText("Mostrar"), "fragile");
    expect(screen.getByRole("row", { name: /Cómoda/ })).toBeInTheDocument();
    expect(screen.queryByRole("row", { name: /Silla/ })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Mostrar"), "review");
    expect(screen.getByRole("row", { name: /Cosa rara/ })).toBeInTheDocument();
  });

  it("sin coincidencias lo dice", async () => {
    view();
    await userEvent.type(await screen.findByLabelText("Buscar por nombre"), "zzz");
    expect(screen.getByText("Ningún objeto coincide con el filtro.")).toBeInTheDocument();
  });
});

describe("añadir del catálogo", () => {
  async function open() {
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Añadir objeto" }));
    return screen.getByRole("dialog", { name: "Añadir objeto" });
  }

  it("busca (una petición por pausa), elige, indica cantidad y guarda; anuncia el resultado", async () => {
    const dialog = await open();
    await userEvent.type(within(dialog).getByLabelText("Buscar en el catálogo"), "vaso");
    // el buscador no lanza una petición por tecla: solo la de apertura y una para «vaso»
    await waitFor(() => expect(queries).toContain("vaso"));
    expect(queries.filter((q) => q !== "")).toEqual(["vaso"]);
    const option = await within(dialog).findByRole("radio", { name: /Vaso o copa/ });
    await userEvent.click(option);
    expect(within(dialog).getByLabelText("Delicado")).toBeChecked(); // por defecto del catálogo
    const qty = within(dialog).getByLabelText("Cantidad");
    await userEvent.clear(qty);
    await userEvent.type(qty, "6");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls[0]).toEqual({ method: "POST", url: "/rooms/r1/items", body: { catalog_key: "vaso_copa", quantity: 6, notes: "" } });
    expect(screen.getByText("Objeto «Nuevo» añadido.")).toBeInTheDocument();
  });

  it("solo envía fragile/boxable si el usuario los cambia respecto al catálogo", async () => {
    const dialog = await open();
    await userEvent.click(await within(dialog).findByRole("radio", { name: /Silla/ }));
    await userEvent.click(within(dialog).getByLabelText("Delicado"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]?.body).toEqual({ catalog_key: "silla", quantity: 1, notes: "", fragile: true });
  });

  it("exige elegir un objeto y valida la cantidad en el cliente (50; 1000 en granel)", async () => {
    const dialog = await open();
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    expect(await within(dialog).findByText("Elige un objeto del catálogo.")).toBeInTheDocument();
    await userEvent.click(await within(dialog).findByRole("radio", { name: /Silla/ }));
    const qty = within(dialog).getByLabelText("Cantidad");
    await userEvent.clear(qty);
    await userEvent.type(qty, "51");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    expect(await within(dialog).findByText(QUANTITY_RANGE)).toBeInTheDocument();
    await userEvent.click(
      within(dialog).getAllByRole("radio").find((r) => r.getAttribute("value") === "libro")!,
    );
    const bulk = within(dialog).getByLabelText(/Cantidad \(libros, hasta 1000\)/);
    await userEvent.clear(bulk);
    await userEvent.type(bulk, "1000");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect((calls[0]?.body as { quantity: number }).quantity).toBe(1000);
  });

  it("no admite doble envío", async () => {
    server.use(
      http.post(`${API}/rooms/r1/items`, async ({ request }) => {
        calls.push({ method: "POST", url: "x", body: await request.json() });
        await delay(80);
        return HttpResponse.json(item({ id: "i9" }), { status: 201 });
      }),
    );
    const dialog = await open();
    await userEvent.click(await within(dialog).findByRole("radio", { name: /Silla/ }));
    await userEvent.dblClick(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls).toHaveLength(1);
  });

  it("límite de objetos (409) o clave desconocida: mensaje por código y el diálogo sigue abierto", async () => {
    server.use(http.post(`${API}/rooms/r1/items`, () => HttpResponse.json(errorBody("RESOURCE_LIMIT_REACHED"), { status: 409 })));
    const dialog = await open();
    await userEvent.click(await within(dialog).findByRole("radio", { name: /Silla/ }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    expect(await within(dialog).findByText(/has alcanzado el límite permitido/i)).toBeInTheDocument();
    server.use(http.post(`${API}/rooms/r1/items`, () => HttpResponse.json(errorBody("CATALOG_KEY_UNKNOWN"), { status: 422 })));
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    expect(await within(dialog).findByText("Hay un objeto que no existe en el catálogo.")).toBeInTheDocument();
  });

  it("test_catalog_search_aborts_the_previous_request: una respuesta tardía nunca pisa a la última", async () => {
    const aborted: string[] = [];
    server.use(
      http.get(`${API}/catalog`, async ({ request }) => {
        const q = new URL(request.url).searchParams.get("q") ?? "";
        queries.push(q);
        if (q === "sil") {
          await delay(500);
          if (request.signal.aborted) aborted.push(q);
        }
        const found = CATALOG.filter((e) => e.name.toLowerCase().includes(q.toLowerCase()));
        return HttpResponse.json({ catalog_version: "2.0.0", content_hash: "h", items: found });
      }),
    );
    const dialog = await open();
    const search = within(dialog).getByLabelText("Buscar en el catálogo");
    await userEvent.type(search, "sil");
    await waitFor(() => expect(queries).toContain("sil"));
    await userEvent.clear(search);
    await userEvent.type(search, "vaso");
    expect(await within(dialog).findByRole("radio", { name: /Vaso o copa/ })).toBeInTheDocument();
    await waitFor(() => expect(aborted).toEqual(["sil"]));
    expect(within(dialog).queryByRole("radio", { name: /Silla/ })).toBeNull();
  });

  it("sin resultados lo dice y sugiere el personalizado", async () => {
    const dialog = await open();
    await userEvent.type(within(dialog).getByLabelText("Buscar en el catálogo"), "jacuzzi");
    expect(await within(dialog).findByText(/no hay objetos que coincidan/i)).toBeInTheDocument();
  });

  it("el diálogo no tiene violaciones axe serious/critical y Escape devuelve el foco al botón", async () => {
    view();
    const opener = await screen.findByRole("button", { name: "Añadir objeto" });
    opener.focus();
    await userEvent.click(opener);
    await within(screen.getByRole("dialog")).findByRole("radio", { name: /Silla/ });
    expect(await seriousViolations(screen.getByRole("dialog"))).toEqual([]);
    await userEvent.keyboard("{Escape}");
    expect(opener).toHaveFocus();
  });
});

const QUANTITY_RANGE = "La cantidad está fuera del rango permitido.";

describe("añadir personalizado", () => {
  async function open() {
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Añadir objeto" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByLabelText("Personalizado"));
    return dialog;
  }

  it("valida nombre y volumen; con volumen envía unit_volume_m3 con punto", async () => {
    const dialog = await open();
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    expect(await within(dialog).findByText("Escribe un nombre.")).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Nombre"), "Baúl antiguo");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    expect(await within(dialog).findByText(/Indica un volumen entre 0 y 5/)).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Volumen por unidad (m³)"), "0,25");
    await userEvent.selectOptions(within(dialog).getByLabelText("Categoría"), "decoracion");
    await userEvent.click(within(dialog).getByLabelText("Delicado"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]?.body).toEqual({
      quantity: 1, notes: "", name: "Baúl antiguo", category: "decoracion", fragile: true, boxable: false, unit_volume_m3: "0.25",
    });
  });

  it("con medidas envía dimensions_cm", async () => {
    const dialog = await open();
    await userEvent.type(within(dialog).getByLabelText("Nombre"), "Caja");
    await userEvent.click(within(dialog).getByLabelText("Medidas (cm)"));
    await userEvent.type(within(dialog).getByLabelText("Ancho (cm)"), "50");
    await userEvent.type(within(dialog).getByLabelText("Fondo (cm)"), "40,5");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    expect(await within(dialog).findByText(/Indica medidas en centímetros/)).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Alto (cm)"), "30");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect((calls[0]?.body as { dimensions_cm: unknown }).dimensions_cm).toEqual({ width_cm: "50", depth_cm: "40.5", height_cm: "30" });
  });

  it("el nombre se envía tal cual: HTML e instrucciones son solo texto", async () => {
    const dialog = await open();
    await userEvent.type(within(dialog).getByLabelText("Nombre"), "<script>x</script>");
    await userEvent.type(within(dialog).getByLabelText("Volumen por unidad (m³)"), "0.1");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir objeto" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect((calls[0]?.body as { name: string }).name).toBe("<script>x</script>");
  });
});

describe("editar y borrar objetos", () => {
  it("el diálogo parte de los valores actuales y solo envía lo modificado", async () => {
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Editar Silla" }));
    const dialog = screen.getByRole("dialog", { name: "Editar objeto" });
    expect(within(dialog).getByLabelText("Nombre")).toHaveValue("Silla");
    expect(within(dialog).queryByLabelText("Volumen por unidad (m³)")).toBeNull(); // de catálogo
    const qty = within(dialog).getByLabelText("Cantidad");
    await userEvent.clear(qty);
    await userEvent.type(qty, "5");
    await userEvent.click(within(dialog).getByLabelText("Delicado"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls[0]).toEqual({ method: "PATCH", url: "/items/i1", body: { quantity: 5, fragile: true } });
    expect(screen.getByText("Objeto «Guardado» guardado.")).toBeInTheDocument();
  });

  it("sin cambios no llama a la API", async () => {
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Editar Silla" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Guardar" }));
    expect(calls).toEqual([]);
    expect(await screen.findByText("Sin cambios que guardar.")).toBeInTheDocument();
  });

  it("una cantidad aproximada avisa de que dejará de serlo; objetos propios permiten editar el volumen", async () => {
    room = detail([
      group("libros", [item({ id: "b", name: "Libros", category: "libros", catalog_key: "libro", quantity: 70, approximate: true })]),
      group("otro", [item({ id: "c", name: "Baúl", category: "otro", catalog_key: null, volume_source: "user", unit_volume_m3: "0.2" })]),
    ]);
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Editar Libros" }));
    expect(within(screen.getByRole("dialog")).getByText(/dejará de serlo/)).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByRole("button", { name: "Editar Baúl" }));
    const dialog = screen.getByRole("dialog");
    const vol = within(dialog).getByLabelText("Volumen por unidad (m³)");
    expect(vol).toHaveValue("0.2");
    await userEvent.clear(vol);
    await userEvent.type(vol, "9");
    await userEvent.click(within(dialog).getByRole("button", { name: "Guardar" }));
    expect(await within(dialog).findByText(/Indica un volumen entre 0 y 5/)).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("borrar objeto pide confirmación y actualiza la lista; 404 se da por borrado", async () => {
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Borrar Silla" }));
    const dialog = screen.getByRole("dialog", { name: "Borrar objeto" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(calls).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "Borrar Silla" }));
    server.use(http.delete(`${API}/items/:id`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Borrar objeto" }));
    expect(await screen.findByText("Objeto «Silla» borrado.")).toBeInTheDocument();
  });

  it("los diálogos de edición y borrado no tienen violaciones axe serious/critical", async () => {
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Editar Silla" }));
    expect(await seriousViolations(screen.getByRole("dialog"))).toEqual([]);
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByRole("button", { name: "Borrar Silla" }));
    expect(await seriousViolations(screen.getByRole("dialog"))).toEqual([]);
  });
});

describe("la habitación", () => {
  it("se renombra y cambia de tipo", async () => {
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Renombrar habitación" }));
    const dialog = screen.getByRole("dialog");
    const input = within(dialog).getByLabelText("Nombre de la habitación");
    await userEvent.clear(input);
    await userEvent.type(input, "Comedor");
    await userEvent.selectOptions(within(dialog).getByLabelText("Tipo de habitación"), "comedor");
    await userEvent.click(within(dialog).getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({ method: "PATCH", url: "/rooms/r1", body: { name: "Comedor", room_type: "comedor" } });
  });

  it("se borra con confirmación y se vuelve a la mudanza", async () => {
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Borrar habitación" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Borrar habitación" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/moves/m1/rooms"));
    expect(calls).toEqual([{ method: "DELETE", url: "/rooms/r1" }]);
  });
});

describe("rediseño 14h: pestaña Objetos", () => {
  const two = () =>
    detail(
      [
        group("mueble", [item(), item({ id: "i2", name: "Cómoda", source: "ai" })]),
        group("otro", [item({ id: "i3", name: "Cosa rara", category: "otro", status: "needs_review", source: "ai" })]),
      ],
      { totals: { item_count: 3, total_volume_m3: "1.00", pending_review: 1, provisional_volume_m3: "0.30" } },
    );

  it("14h §5: las columnas alinean entre grupos (mismo table-fixed y mismos anchos de <col>)", async () => {
    room = two();
    view();
    const tables = await screen.findAllByRole("table");
    expect(tables).toHaveLength(2);
    const widths = tables.map((t) => [...t.querySelectorAll("col")].map((c) => c.className));
    expect(widths[0]).toHaveLength(5);
    expect(widths[1]).toEqual(widths[0]);
    for (const t of tables) expect(t).toHaveClass("md:table-fixed");
  });

  it("14h §5: editar y borrar son botones de icono ≥ 44 px con su nombre accesible, y el estado es texto", async () => {
    room = two();
    view();
    const rara = await screen.findByRole("row", { name: /Cosa rara/ });
    const edit = within(rara).getByRole("button", { name: "Editar Cosa rara" });
    expect(edit.textContent).toBe("");
    expect(edit.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(edit).toHaveClass("min-h-11", "min-w-11");
    expect(within(rara).getByText("Revisar")).toHaveClass("text-warn");
    // los botones de resolver siguen siendo texto
    expect(within(rara).getByRole("button", { name: "Asignar Cosa rara al catálogo" })).toHaveTextContent("Asignar al catálogo");
  });

  it("14h §5: los filtros son los mismos controles nativos en una fila (búsqueda + 2 selectores) con altura ≥ 44 px", async () => {
    room = two();
    view();
    const form = await screen.findByRole("search", { name: "Filtrar objetos" });
    expect(within(form).getByRole("searchbox", { name: "Buscar por nombre" })).toHaveClass("min-h-11");
    expect(within(form).getByRole("combobox", { name: "Categoría" }).tagName).toBe("SELECT");
    expect(within(form).getByRole("combobox", { name: "Mostrar" }).tagName).toBe("SELECT");
  });
});
