import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { PackingPlanPage } from "./packing-plan-page";

const content = (name: string, over: Record<string, unknown> = {}) => ({
  item_id: "00000000-0000-0000-0000-0000000000a1", name, quantity: 6, volume_m3: "0.0072", estimated: false, provisional: false, fragile: false, ...over,
});
const box = (id: string, room: string, size: string, over: Record<string, unknown> = {}) => ({
  id, room_id: room, size, fragile: false, fill_percent: "82.0", used_volume_m3: "0.0425", capacity_m3: "0.0519",
  has_provisional: false, fragile_items: [], contents: [content("Libro")], ...over,
});
const KITCHEN = "00000000-0000-0000-0000-00000000c001";
const STUDY = "00000000-0000-0000-0000-00000000d002";

const PLAN = {
  content_level: "normal",
  rules_version: "1.1.0",
  catalog_version: "2.0.0",
  boxes_to_buy: { pequena: 3, mediana: 5, grande: 1 },
  boxes_planned: { pequena: 2, mediana: 4, grande: 1 },
  fragile_boxes: 2,
  materials: [{ material: "cinta_adhesiva", quantity: 1, unit: "rollo" }, { material: "papel_embalar", quantity: 2, unit: "kg" }],
  furniture_volume_m3: "1.50",
  boxed_volume_m3: "0.60",
  total_volume_m3: "2.10",
  provisional: { count: 2, volume_m3: "0.05" },
  rooms: [
    {
      room_id: KITCHEN, name: "Cocina <b>grande</b>", room_type: "cocina", boxes_by_size: { pequena: 0, mediana: 2, grande: 0 },
      fragile_boxes: 1, content_volume_m3: "0.40", furniture_volume_m3: "1.00", provisional: { count: 1, volume_m3: "0.02" },
      boxes: [
        box(`${KITCHEN}-mediana-1`, KITCHEN, "mediana", {
          fragile: true, fill_percent: "97.0", has_provisional: true,
          fragile_items: [{ item_id: "00000000-0000-0000-0000-0000000000b1", name: "Copas <i>de cristal</i>" }],
          contents: [content("Copas <i>de cristal</i>", { fragile: true }), content("menaje", { item_id: null, estimated: true, quantity: 1, volume_m3: "0.01" }), content("Rara", { provisional: true })],
        }),
        box(`${KITCHEN}-mediana-2`, KITCHEN, "mediana", { fill_percent: "30.0" }),
      ],
      outside_boxes: [
        { item_id: "i-out", name: "Impresora XL", quantity: 1, unit_volume_m3: "0.09", reason: "exceeds_largest_box", provisional: false },
        { item_id: "i-nov", name: "Cosa rara", quantity: 2, unit_volume_m3: null, reason: "no_volume", provisional: true },
      ],
      estimated_content: [
        { kind: "menaje", status: "deducted", note: "contenido estimado restante tras descontar tu inventario", estimated_volume_m3: "0.40", inventoried_volume_m3: "0.50", remaining_volume_m3: "0.00", inventory_exceeds_estimate: true, box_size: "mediana", fragile: true },
        { kind: "varios", status: "estimated", note: "contenido estimado (no inventariado)", estimated_volume_m3: "0.10", inventoried_volume_m3: "0.00", remaining_volume_m3: "0.10", inventory_exceeds_estimate: false, box_size: "mediana", fragile: false },
      ],
    },
    {
      room_id: STUDY, name: "Despacho", room_type: "despacho", boxes_by_size: { pequena: 2, mediana: 0, grande: 1 },
      fragile_boxes: 1, content_volume_m3: "0.20", furniture_volume_m3: "0.50", provisional: { count: 0, volume_m3: "0.00" },
      boxes: [
        box(`${STUDY}-pequena-1`, STUDY, "pequena"),
        box(`${STUDY}-pequena-2`, STUDY, "pequena", { fragile: true }),
        box(`${STUDY}-grande-1`, STUDY, "grande", { fill_percent: "60.0" }),
      ],
      outside_boxes: [],
      estimated_content: [],
    },
  ],
  omitted_rooms: [{ room_id: "00000000-0000-0000-0000-00000000e003", name: "Trastero vacío" }],
  warnings: ["ESTIMATED_ITEMS_INCLUDED"],
};

let levels: string[];
beforeEach(() => {
  resetNav();
  levels = [];
  server.use(
    http.get(`${API}/moves/m1/packing-plan`, ({ request }) => {
      levels.push(new URL(request.url).searchParams.get("content_level") ?? "");
      return HttpResponse.json(PLAN);
    }),
  );
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

const view = () => renderPrivate(<PackingPlanPage moveId="m1" />);

/** Tarjeta de caja (listitem) cuyo texto coincide con el patrón. */
const boxCard = (list: HTMLElement, text: RegExp) => within(list).getAllByRole("listitem").find((li) => text.test(li.textContent ?? ""))!;

describe("resumen del plan", () => {
  it("cajas necesarias y a comprar, delicadas, volúmenes y materiales", async () => {
    view();
    expect(await screen.findByRole("heading", { level: 1, name: "Plan de cajas" })).toBeInTheDocument();
    const summary = screen.getByRole("region", { name: "Resumen" });
    const sizes = within(summary).getByRole("table", { name: "Cajas" });
    expect(within(within(sizes).getByRole("row", { name: /Medianas/ })).getAllByRole("cell").map((c) => c.textContent)).toEqual(["4", "5"]);
    // 14i: «Cajas delicadas» pasa de una línea «Cajas delicadas: 2» a una tarjeta con etiqueta y cifra
    expect(within(summary).getByText("Cajas delicadas").closest("li")).toHaveTextContent("Cajas delicadas2");
    expect(within(summary).getByText("2.10 m³")).toBeInTheDocument();
    // 14i: los materiales dejan la tabla del resumen y pasan a su propia tarjeta (lista con la misma cantidad y unidad)
    const materials = screen.getByRole("region", { name: "Materiales de embalaje" });
    const paper = within(materials).getByText("Papel de embalar").closest("li")!;
    expect(paper).toHaveTextContent("2 kg");
    expect(screen.getByText(/Versión de reglas 1.1.0/)).toBeInTheDocument();
  });

  it("avisa de los provisionales, traduce los avisos y lista las habitaciones omitidas", async () => {
    view();
    expect(await screen.findByText(/2 objetos pendientes de revisión \(0.05 m³\) como provisionales/)).toBeInTheDocument();
    expect(screen.getByText("Aviso: El plan incluye objetos con volumen estimado.")).toBeInTheDocument();
    expect(screen.getByText(/Trastero vacío/)).toBeInTheDocument();
  });

  it("el nivel de contenido recalcula el plan con ese parámetro", async () => {
    view();
    const u = userEvent.setup();
    await u.selectOptions(await screen.findByLabelText("Nivel de contenido"), "abundante");
    await waitFor(() => expect(levels).toEqual(["normal", "abundante"]));
    expect(screen.getByText(/solo afecta al contenido estimado/i)).toBeInTheDocument();
  });
});

describe("etiquetas de cajas (spec 08)", () => {
  it("el plan ofrece descargar las etiquetas con sus habitaciones y el nivel de contenido que se está viendo", async () => {
    view();
    const u = userEvent.setup();
    const section = await screen.findByRole("region", { name: "Etiquetas de las cajas" });
    expect(within(section).getByRole("button", { name: "Descargar etiquetas (PDF)" })).toBeInTheDocument();
    expect(within(within(section).getByLabelText("Habitación de las etiquetas")).getAllByRole("option").map((o) => o.textContent)).toEqual(["Todas", "Cocina <b>grande</b>", "Despacho"]);

    const urls: string[] = [];
    URL.createObjectURL = () => "blob:x";
    URL.revokeObjectURL = () => {};
    server.use(http.get(`${API}/moves/m1/box-labels.pdf`, ({ request }) => { urls.push(request.url); return new HttpResponse(new Uint8Array([37]), { headers: { "content-type": "application/pdf" } }); }));
    await u.selectOptions(screen.getByLabelText("Nivel de contenido"), "abundante");
    await waitFor(() => expect(levels).toEqual(["normal", "abundante"]));
    await u.click(within(section).getByRole("button", { name: "Descargar etiquetas (PDF)" }));
    await waitFor(() => expect(urls).toHaveLength(1));
    expect(new URL(urls[0] as string).searchParams.get("content_level")).toBe("abundante");
  });

  it("sin cajas (plan vacío) no se ofrece la descarga", async () => {
    server.use(http.get(`${API}/moves/m1/packing-plan`, () => HttpResponse.json({ ...PLAN, rooms: [], warnings: ["EMPTY_PLAN"], provisional: { count: 0, volume_m3: "0.00" } })));
    view();
    await screen.findByText(/Aún no hay objetos para encajar/);
    expect(screen.queryByRole("button", { name: "Descargar etiquetas (PDF)" })).toBeNull();
  });
});

describe("cajas, llenado y detalle", () => {
  it("una lista de tarjetas por habitación con llenado en texto y barra, y entrega «Delicada» con texto", async () => {
    view();
    await screen.findByRole("heading", { name: /Cocina/ });
    // 14i: la tabla «Cajas de X» pasa a una lista de tarjetas con el mismo nombre; la fila es ahora un listitem
    const table = screen.getByRole("list", { name: "Cajas de Cocina <b>grande</b>" });
    const first = boxCard(table, /Mediana n\.º 1/);
    expect(within(first).getByText(/97,0 % · casi llena/)).toBeInTheDocument();
    expect(within(first).getByText("Delicada")).toBeInTheDocument();
    expect(within(first).getByText(/provisional/)).toBeInTheDocument();
    expect(within(first).getByRole("meter", { name: "Llenado de Mediana n.º 1" })).toHaveAttribute("value", "97");
    // «Delicada» solo aparece en la caja delicada (antes la columna decía «No»)
    expect(within(boxCard(table, /Mediana n\.º 2/)).queryByText("Delicada")).toBeNull();
  });

  it("test_model_text_is_rendered_as_text: nombres con HTML se muestran literales", async () => {
    const { container } = view();
    expect(await screen.findByRole("heading", { name: "Cocina <b>grande</b>" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Ver detalle de Mediana n\.º 1 de Cocina/ }));
    expect(within(screen.getByRole("dialog")).getAllByText("Copas <i>de cristal</i>").length).toBeGreaterThan(0);
    expect(container.querySelector("b, i")).toBeNull();
  });

  it("el detalle muestra contenido, delicados, estimado y provisional; Escape devuelve el foco", async () => {
    view();
    const u = userEvent.setup();
    const open = await screen.findByRole("button", { name: /Ver detalle de Mediana n\.º 1 de Cocina/ });
    open.focus();
    await u.click(open);
    const dialog = screen.getByRole("dialog", { name: /Caja Mediana n\.º 1 · Cocina/ });
    expect(dialog).toHaveTextContent(/Llenado: 97,0 % \(casi llena\)/);
    expect(within(dialog).getByText("Caja delicada: lleva solo objetos delicados.")).toBeInTheDocument();
    expect(within(dialog).getByRole("heading", { name: "Objetos delicados" })).toBeInTheDocument();
    expect(within(dialog).getByText(/incluye objetos pendientes de revisión/)).toBeInTheDocument();
    const rows = within(within(dialog).getByRole("table")).getAllByRole("row");
    expect(rows.map((r) => r.textContent)).toEqual(
      expect.arrayContaining([expect.stringContaining("Contenido estimado"), expect.stringContaining("Provisional")]),
    );
    expect(await seriousViolations(dialog)).toEqual([]);
    await u.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(open).toHaveFocus();
  });
});

describe("fuera de cajas y contenido estimado", () => {
  it("lista los objetos fuera de cajas con el motivo en texto", async () => {
    view();
    const section = await screen.findByRole("heading", { name: "Objetos fuera de cajas" });
    const list = section.parentElement as HTMLElement;
    expect(within(list).getByText("Impresora XL").closest("li")).toHaveTextContent("No cabe en la caja más grande");
    expect(within(list).getByText("Cosa rara").closest("li")).toHaveTextContent(/sin volumen conocido.*provisional/i);
  });

  it("el contenido estimado muestra el remanente y avisa si tu inventario lo supera", async () => {
    view();
    const details = (await screen.findByText("Contenido estimado de Cocina <b>grande</b>", { selector: "summary" })).closest("details") as HTMLElement;
    expect(within(details).getByRole("note")).toHaveTextContent("Tu inventario supera la estimación en: Menaje.");
    const menaje = within(details).getByRole("row", { name: /Menaje/ });
    expect(within(menaje).getAllByRole("cell").map((c) => c.textContent)).toEqual(["0.40 m³", "0.50 m³", "0.00 m³", expect.stringContaining("contenido estimado restante tras descontar tu inventario")]);
    expect(menaje).toHaveTextContent("tu inventario supera la estimación");
    expect(within(within(details).getByRole("row", { name: /Objetos varios/ })).getByText(/no inventariado/)).toBeInTheDocument();
  });
});

describe("filtros", () => {
  it("por habitación", async () => {
    view();
    const u = userEvent.setup();
    await u.selectOptions(await screen.findByLabelText("Habitación"), STUDY);
    expect(screen.queryByRole("heading", { name: /Cocina/ })).toBeNull();
    expect(screen.getByRole("heading", { name: "Despacho" })).toBeInTheDocument();
    expect(screen.getByText("3 cajas coinciden con el filtro.")).toBeInTheDocument();
  });
  it("por tamaño: solo cajas de ese tamaño y sin las secciones que no son cajas", async () => {
    view();
    const u = userEvent.setup();
    await u.selectOptions(await screen.findByLabelText("Tamaño"), "grande");
    expect(screen.getByRole("list", { name: "Cajas de Despacho" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Objetos fuera de cajas" })).toBeNull();
    expect(screen.getByText("1 caja coincide con el filtro.")).toBeInTheDocument();
  });
  it("solo delicadas", async () => {
    view();
    await userEvent.click(await screen.findByLabelText("Solo delicadas"));
    expect(screen.getByText(/Mediana n\.º 1/)).toBeInTheDocument();
    expect(screen.queryByText(/Mediana n\.º 2/)).toBeNull();
    expect(screen.getByText("2 cajas coinciden con el filtro.")).toBeInTheDocument();
  });
  it("sin coincidencias lo dice", async () => {
    view();
    const u = userEvent.setup();
    await u.selectOptions(await screen.findByLabelText("Habitación"), STUDY);
    await u.selectOptions(screen.getByLabelText("Tamaño"), "mediana");
    expect(screen.getByText("Ninguna caja coincide con el filtro.")).toBeInTheDocument();
  });
});

describe("estados", () => {
  it("plan vacío: mensaje con enlace a la mudanza", async () => {
    server.use(http.get(`${API}/moves/m1/packing-plan`, () => HttpResponse.json({ ...PLAN, rooms: [], omitted_rooms: [{ room_id: "x", name: "Salón" }], warnings: ["EMPTY_PLAN"], provisional: { count: 0, volume_m3: "0.00" } })));
    view();
    expect(await screen.findByText(/aún no hay objetos para encajar/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Añade objetos a las habitaciones" })).toHaveAttribute("href", "/moves/m1/rooms");
    expect(screen.getByText(/No hay nada que encajar todavía/)).toBeInTheDocument();
  });
  it("mudanza inexistente o ajena (404): «Mudanza no encontrada» con enlace a la lista (AC-06)", async () => {
    server.use(http.get(`${API}/moves/m1/packing-plan`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    view();
    // AC-06 / R5.9 / CL9: se queda en la ruta con «Mudanza no encontrada» y un enlace a elegir otra
    expect(await screen.findByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver mis mudanzas" })).toHaveAttribute("href", "/moves");
    expect(router.replace).not.toHaveBeenCalled();
  });
  it("límite de cajas (409) o error de servicio: mensaje por código y reintento", async () => {
    let fail = true;
    server.use(
      http.get(`${API}/moves/m1/packing-plan`, () =>
        fail ? HttpResponse.json(errorBody("RESOURCE_LIMIT_REACHED"), { status: 409 }) : HttpResponse.json(PLAN),
      ),
    );
    view();
    expect(await screen.findByText(/has alcanzado el límite permitido/i)).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("heading", { name: "Resumen" })).toBeInTheDocument();
  });
  it("no hay violaciones axe serious/critical", async () => {
    const { container } = view();
    await screen.findByRole("heading", { name: "Resumen" });
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("rediseño 14i: resumen, cajas en tarjetas y materiales", () => {
  it("14i §3.3: cuatro tarjetas (a comprar = suma, desglose por tamaño, delicadas y fuera de cajas)", async () => {
    view();
    const summary = await screen.findByRole("region", { name: "Resumen" });
    const cards = within(summary).getAllByRole("listitem");
    expect(cards).toHaveLength(4);
    expect(cards[0]).toHaveTextContent("A comprar (con margen)9"); // 3 + 5 + 1
    expect(cards[1]).toHaveTextContent("Grandes · Medianas · Pequeñas1 · 5 · 3");
    expect(cards[2]).toHaveTextContent("Cajas delicadas2");
    expect(cards[3]).toHaveTextContent("Objetos fuera de cajas2");
  });

  it("14i §3.3: sin objetos fuera de cajas se omite esa tarjeta", async () => {
    server.use(
      http.get(`${API}/moves/m1/packing-plan`, () =>
        HttpResponse.json({ ...PLAN, rooms: PLAN.rooms.map((r) => ({ ...r, outside_boxes: [] })) }),
      ),
    );
    view();
    const summary = await screen.findByRole("region", { name: "Resumen" });
    expect(within(summary).getAllByRole("listitem")).toHaveLength(3);
    expect(within(summary).queryByText("Objetos fuera de cajas")).toBeNull();
  });

  it("14i: el conmutador Resumen/Detallado oculta la tabla «Cajas» y el volumen, sin pedir nada nuevo", async () => {
    view();
    const u = userEvent.setup();
    const summary = await screen.findByRole("region", { name: "Resumen" });
    expect(within(summary).getByRole("table", { name: "Cajas" })).toBeInTheDocument(); // Detallado por defecto
    await u.click(screen.getByRole("radio", { name: "Resumen" }));
    expect(within(summary).queryByRole("table", { name: "Cajas" })).toBeNull();
    expect(within(summary).queryByText(/Volumen total/)).toBeNull();
    expect(within(summary).getAllByRole("listitem")).toHaveLength(4); // las tarjetas siguen
    await u.click(screen.getByRole("radio", { name: "Detallado" }));
    expect(within(summary).getByRole("table", { name: "Cajas" })).toBeInTheDocument();
    expect(levels).toEqual(["normal"]); // solo el nivel de contenido repite la petición
  });

  it("14i §3.5: tarjeta de caja con llenado en texto, barra nativa, contenido y un único botón de detalle con su nombre", async () => {
    view();
    const list = await screen.findByRole("list", { name: "Cajas de Cocina <b>grande</b>" });
    const first = boxCard(list, /Mediana n\.º 1/);
    expect(within(first).getByText("Llenado")).toBeInTheDocument();
    expect(within(first).getByText(/97,0 % · casi llena/)).toBeInTheDocument();
    expect(within(first).getByText("Delicada")).toBeInTheDocument();
    expect(within(first).getByText("3 líneas · provisional")).toBeInTheDocument();
    expect(within(first).getAllByRole("button")).toHaveLength(1);
    expect(within(first).getByRole("button", { name: /Ver detalle de Mediana n\.º 1 de Cocina/ })).toHaveClass("min-h-11");
    expect(first.querySelector("svg:not([aria-hidden='true'])")).toBeNull();
  });

  it("14i §3.6: materiales con ilustración decorativa (cinta) o icono de respaldo (papel de embalar)", async () => {
    const { container } = view();
    const materials = await screen.findByRole("region", { name: "Materiales de embalaje" });
    const tape = within(materials).getByText("Cinta adhesiva").closest("li")!;
    const img = tape.querySelector("img")!;
    expect(img).toHaveAttribute("src", "/images/renders/packing-tape.webp");
    expect(img).toHaveAttribute("alt", "");
    expect(img).toHaveAttribute("aria-hidden", "true");
    expect(within(materials).getByText("Papel de embalar").closest("li")!.querySelector("img")).toBeNull();
    expect(container.querySelectorAll("img")).toHaveLength(1); // solo renders decorativos por mapeo, nunca de datos del usuario
  });

  it("14i §3.4: «Solo delicadas» sigue siendo un checkbox y los selectores nativos con ≥ 44 px", async () => {
    view();
    const form = await screen.findByRole("search", { name: "Filtrar cajas" });
    expect(within(form).getByRole("checkbox", { name: "Solo delicadas" })).not.toBeChecked();
    for (const name of ["Habitación", "Tamaño"]) expect(within(form).getByRole("combobox", { name })).toHaveClass("min-h-11");
  });

  it("14i §3.7: sin objetos, ilustración decorativa y el enlace actual", async () => {
    server.use(http.get(`${API}/moves/m1/packing-plan`, () => HttpResponse.json({ ...PLAN, rooms: [], materials: [], omitted_rooms: [] })));
    const { container } = view();
    await screen.findByText(/aún no hay objetos para encajar/i);
    expect(container.querySelector("img")).toHaveAttribute("src", "/images/renders/empty-state.webp");
    expect(container.querySelector("img")).toHaveAttribute("alt", "");
  });
});
