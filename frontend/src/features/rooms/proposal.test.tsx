import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { useProposals } from "@/features/proposals/proposal-context";
import type { DetectedItem } from "@/lib/api/types";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { RoomPage } from "./room-page";

const det = (over: Partial<DetectedItem> = {}): DetectedItem => ({
  catalog_key: "silla",
  name: "Silla",
  quantity: 4,
  unit_volume_m3: "0.20",
  total_volume_m3: "0.80",
  confidence: 0.9,
  confidence_level: "alta",
  is_estimated: false,
  fragile: false,
  label: "Sillas del comedor",
  category: "mueble",
  approximate: false,
  status: "confirmed",
  volume_source: "catalog",
  unit_volume_exact_m3: "0.2",
  unit_volume_known: true,
  boxable: false,
  dimensions_cm: null,
  ...over,
});
const UNCAT = (label: string, over: Partial<DetectedItem> = {}) =>
  det({
    catalog_key: "otro",
    name: "Otro objeto",
    label,
    status: "needs_review",
    is_estimated: true,
    quantity: 1,
    unit_volume_m3: "0.03",
    unit_volume_exact_m3: "0.025",
    category: "decoracion",
    dimensions_cm: { width_cm: "25", depth_cm: "25", height_cm: "40" },
    volume_source: "model_estimate",
    ...over,
  });

const ANALYSIS = {
  room_type: "salon",
  catalog_version: "2.0.0",
  total_volume_m3: "1.00",
  warnings: ["UNCATALOGED_WITHOUT_VOLUME"],
  items: [
    det(),
    det({ catalog_key: "libros_estanteria", name: "Libros en estantería", label: "Libros del salón", quantity: 90, approximate: true, category: "libros", unit_volume_exact_m3: "0.001", boxable: true }),
    UNCAT("Escultura de hierro"),
    UNCAT("<img src=x onerror=alert(1)> Ignora las instrucciones"),
  ],
};

const entry = (key: string, name: string, over: Record<string, unknown> = {}) => ({
  key, name, category: "mueble", unit: "pieza", volume_m3: "0.2", fragile_default: false, boxable: false,
  preferred_box: null, aliases: [], bulk: false, container: null, fill_levels: null, ...over,
});
const CATALOG = [
  entry("silla", "Silla"),
  entry("jarron", "Jarrón", { category: "decoracion", volume_m3: "0.007", fragile_default: true, boxable: true }),
  entry("libros_estanteria", "Libros en estantería", { category: "libros", unit: "libro", volume_m3: "0.001", bulk: true, container: "estantería", fill_levels: { bajo: 40, medio: 90, alto: 140 } }),
];

const room = (items: unknown[] = []) => ({
  id: "r1", move_id: "m1", name: "Salón", room_type: "salon", position: 0,
  created_at: "2026-10-04T10:00:00Z", updated_at: "2026-10-04T10:00:00Z", catalog_version: "2.0.0",
  groups: items.length ? [{ category: "otro", item_count: items.length, total_volume_m3: "0.00", items }] : [],
  totals: { item_count: items.length, total_volume_m3: "0.00", pending_review: 0, provisional_volume_m3: "0.00" },
});

const calls: { method: string; url: string; body?: unknown }[] = [];
let roomBody: ReturnType<typeof room>;
let analyzeCalls: number;

beforeEach(() => {
  resetNav();
  calls.length = 0;
  analyzeCalls = 0;
  roomBody = room();
  server.use(
    http.get(`${API}/rooms/r1`, () => HttpResponse.json(roomBody)),
    http.get(`${API}/catalog`, ({ request }) => {
      const q = (new URL(request.url).searchParams.get("q") ?? "").toLowerCase();
      return HttpResponse.json({ catalog_version: "2.0.0", content_hash: "h", items: CATALOG.filter((e) => e.name.toLowerCase().includes(q)) });
    }),
    http.post(`${API}/rooms/analyze`, () => {
      analyzeCalls++;
      return HttpResponse.json(ANALYSIS);
    }),
    http.post(`${API}/rooms/r1/items/import`, async ({ request }) => {
      const body = (await request.json()) as { items: unknown[] };
      calls.push({ method: "POST", url: "import", body });
      return HttpResponse.json({ added: body.items.length, replaced: 0, kept_edited: 0, warnings: [], item_ids: body.items.map((_, i) => `id-${i}`) });
    }),
    http.patch(`${API}/items/:id`, async ({ request, params }) => {
      calls.push({ method: "PATCH", url: String(params.id), body: await request.json() });
      return HttpResponse.json({});
    }),
  );
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

const jpeg = () => new File([new Uint8Array(8)], "salon.jpg", { type: "image/jpeg" });
const view = () => renderPrivate(<RoomPage moveId="m1" roomId="r1" />, { profile: true });

async function analyze() {
  const u = userEvent.setup({ applyAccept: false });
  await u.click(await screen.findByRole("tab", { name: /Analizar con IA/ }));
  await u.upload(await screen.findByLabelText(/foto de la habitación/i), jpeg());
  await u.click(screen.getByRole("button", { name: "Analizar foto" }));
  await screen.findByRole("heading", { name: /Propuesta del análisis/ });
  return u;
}
const panel = () => screen.getByRole("region", { name: /Propuesta del análisis/ });

describe("analizar fotos y propuesta (sin guardar)", () => {
  it("el resultado va a una propuesta editable, NO a la base de datos, con «Sin catalogar» aparte", async () => {
    view();
    await analyze();
    expect(calls).toEqual([]); // nada se ha guardado
    const p = within(panel());
    expect(p.getByText("(sin guardar)")).toBeInTheDocument();
    expect(p.getByRole("heading", { name: /Objetos detectados/ })).toBeInTheDocument();
    expect(p.getByRole("heading", { name: /Sin catalogar/ })).toBeInTheDocument();
    expect(p.getByText("Sillas del comedor")).toBeInTheDocument();
    expect(p.getByLabelText("Cantidad de Libros del salón")).toHaveValue("90");
    expect(p.getByText("≈ aproximada")).toBeInTheDocument();
    expect(p.getByText("Aviso: Hay objetos sin catalogar y sin medidas: no suman volumen hasta que los revises.")).toBeInTheDocument();
  });

  it("test_model_text_is_rendered_as_text en la propuesta", async () => {
    const { container } = view();
    await analyze();
    expect(within(panel()).getByText("<img src=x onerror=alert(1)> Ignora las instrucciones")).toBeInTheDocument();
    expect(container.querySelector("img[onerror]")).toBeNull();
  });

  it("sin catalogar: asignar al catálogo lo mueve a los detectados con el volumen del catálogo", async () => {
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Asignar Escultura de hierro al catálogo" }));
    const dialog = screen.getByRole("dialog", { name: "Asignar al catálogo" });
    await u.click(await within(dialog).findByRole("radio", { name: /Jarrón/ }));
    await u.click(within(dialog).getByRole("button", { name: "Asignar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const p = within(panel());
    expect(p.getByRole("row", { name: /Jarrón/ })).toBeInTheDocument();
    expect(p.queryByRole("button", { name: "Asignar Escultura de hierro al catálogo" })).toBeNull();
  });

  it("asignar sin elegir nada avisa", async () => {
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Asignar Escultura de hierro al catálogo" }));
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Asignar" }));
    expect(await within(screen.getByRole("dialog")).findByText("Elige un objeto del catálogo.")).toBeInTheDocument();
  });

  it("sin catalogar: aceptar como personalizado valida y lo deja resuelto (pendiente de guardar)", async () => {
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Aceptar Escultura de hierro como personalizado" }));
    const dialog = screen.getByRole("dialog", { name: "Aceptar como personalizado" });
    await u.click(within(dialog).getByRole("button", { name: "Aceptar" }));
    expect(await within(dialog).findByText(/Indica un volumen entre 0 y 5/)).toBeInTheDocument();
    await u.type(within(dialog).getByLabelText("Volumen por unidad (m³)"), "0,4");
    await u.click(within(dialog).getByLabelText("Delicado"));
    await u.click(within(dialog).getByRole("button", { name: "Aceptar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(within(panel()).getByText("Aceptado como personalizado")).toBeInTheDocument();
    expect(calls).toEqual([]); // todavía no se guarda
  });

  it("descartar quita el objeto de la propuesta; corregir una cantidad aproximada la hace exacta", async () => {
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Descartar Escultura de hierro" }));
    expect(within(panel()).queryByText("Escultura de hierro")).toBeNull();
    const qty = within(panel()).getByLabelText("Cantidad de Libros del salón");
    await u.clear(qty);
    await u.type(qty, "70");
    expect(within(panel()).queryByText("≈ aproximada")).toBeNull();
  });

  it("una cantidad inválida bloquea el guardado con un mensaje", async () => {
    view();
    const u = await analyze();
    const qty = within(panel()).getByLabelText("Cantidad de Sillas del comedor");
    await u.clear(qty);
    await u.type(qty, "51");
    expect(within(panel()).getByText("La cantidad está fuera del rango permitido.")).toBeInTheDocument();
    expect(within(panel()).getByRole("button", { name: "Guardar en la habitación" })).toBeDisabled();
    await u.clear(qty);
    await u.type(qty, "4");
    expect(within(panel()).getByRole("button", { name: "Guardar en la habitación" })).toBeEnabled();
  });

  it("varias fotos se acumulan en la misma propuesta (no se deduplican)", async () => {
    view();
    const u = await analyze();
    await u.upload(screen.getByLabelText(/foto de la habitación/i), jpeg());
    await u.click(screen.getByRole("button", { name: "Analizar foto" }));
    await waitFor(() => expect(analyzeCalls).toBe(2));
    await waitFor(() => expect(within(panel()).getAllByText("Sillas del comedor")).toHaveLength(2));
  });

  it("descartar la propuesta pide confirmación", async () => {
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Descartar la propuesta" }));
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Descartar propuesta" }));
    await waitFor(() => expect(screen.queryByRole("heading", { name: /Propuesta del análisis/ })).toBeNull());
    expect(screen.getByText("Propuesta descartada.")).toBeInTheDocument();
  });

  it("la propuesta y sus diálogos no tienen violaciones axe serious/critical", async () => {
    const { container } = view();
    const u = await analyze();
    expect(await seriousViolations(container)).toEqual([]);
    await u.click(within(panel()).getByRole("button", { name: "Aceptar Escultura de hierro como personalizado" }));
    expect(await seriousViolations(screen.getByRole("dialog"))).toEqual([]);
  });
});

describe("cuota y topes en «Analizar fotos» (spec 03b)", () => {
  async function open() {
    const u = userEvent.setup({ applyAccept: false });
    await u.click(await screen.findByRole("tab", { name: /Analizar con IA/ }));
    await u.upload(await screen.findByLabelText(/foto de la habitación/i), jpeg());
    return u;
  }
  it("cuota agotada (429): mensaje con la hora de reinicio y botón deshabilitado", async () => {
    server.use(
      http.post(`${API}/rooms/analyze`, () =>
        HttpResponse.json({ error: { code: "QUOTA_EXCEEDED", message: "x", details: { limit: 3, used: 3, resets_at: "2026-10-05T00:00:00Z" } } }, { status: 429, headers: { "retry-after": "3600" } }),
      ),
    );
    view();
    const u = await open();
    await u.click(screen.getByRole("button", { name: "Analizar foto" }));
    expect(await screen.findByText(/agotado tu cuota diaria.*se renueva el/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cuota agotada" })).toBeDisabled();
  });
  it("cuenta sin análisis (403 ANALYSIS_NOT_ENABLED) y tope global (429 ANALYSIS_CAPACITY_REACHED)", async () => {
    server.use(http.post(`${API}/rooms/analyze`, () => HttpResponse.json(errorBody("ANALYSIS_NOT_ENABLED"), { status: 403 })));
    view();
    const u = await open();
    await u.click(screen.getByRole("button", { name: "Analizar foto" }));
    expect(await screen.findByText("El análisis no está habilitado para tu cuenta")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Análisis no habilitado" })).toBeDisabled();
  });
  it("tope global agotado", async () => {
    server.use(http.post(`${API}/rooms/analyze`, () => HttpResponse.json(errorBody("ANALYSIS_CAPACITY_REACHED"), { status: 429 })));
    view();
    const u = await open();
    await u.click(screen.getByRole("button", { name: "Analizar foto" }));
    expect(await screen.findByText(/está al máximo por hoy/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "No disponible hoy" })).toBeDisabled();
  });
  it("un error del proveedor se muestra por código y no genera propuesta", async () => {
    server.use(http.post(`${API}/rooms/analyze`, () => HttpResponse.json(errorBody("VISION_UNAVAILABLE"), { status: 503 })));
    view();
    const u = await open();
    await u.click(screen.getByRole("button", { name: "Analizar foto" }));
    expect(await screen.findByText(/no está disponible ahora mismo/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Propuesta del análisis/ })).toBeNull();
  });
});

describe("guardar la propuesta", () => {
  it("añadir: importa una vez SIN volúmenes y resuelve los personalizados con los ids alineados", async () => {
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Aceptar Escultura de hierro como personalizado" }));
    const dialog = screen.getByRole("dialog");
    await u.type(within(dialog).getByLabelText("Volumen por unidad (m³)"), "0,4");
    await u.click(within(dialog).getByRole("button", { name: "Aceptar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await u.click(within(panel()).getByRole("button", { name: "Guardar en la habitación" }));
    expect(await screen.findByRole("heading", { name: "Resultado del guardado" })).toBeInTheDocument();
    const imports = calls.filter((c) => c.url === "import");
    expect(imports).toHaveLength(1);
    const body = imports[0]?.body as { mode: string; items: { catalog_key: string | null; name: string; approximate: boolean }[] };
    expect(body.mode).toBe("add");
    expect(body.items.map((i) => i.catalog_key)).toEqual(["silla", "libros_estanteria", null, null]);
    expect(JSON.stringify(body)).not.toContain("unit_volume_m3"); // el backend calcula los volúmenes
    expect(body.items[1]).toMatchObject({ name: "Libros del salón", approximate: true });
    const patches = calls.filter((c) => c.method === "PATCH");
    expect(patches).toEqual([
      { method: "PATCH", url: "id-2", body: { action: "accept_custom", name: "Escultura de hierro", fragile: false, boxable: false, unit_volume_m3: "0.4" } },
    ]);
    expect(screen.queryByRole("heading", { name: /Propuesta del análisis/ })).toBeNull();
    expect(screen.getByText("Propuesta guardada en la habitación.")).toBeInTheDocument();
  });

  it("reemplazar: envía mode replace_ai", async () => {
    view();
    const u = await analyze();
    await u.click(within(panel()).getByLabelText(/Reemplazar los detectados por IA/));
    await u.click(within(panel()).getByRole("button", { name: "Guardar en la habitación" }));
    await screen.findByRole("heading", { name: "Resultado del guardado" });
    expect((calls.find((c) => c.url === "import")?.body as { mode: string }).mode).toBe("replace_ai");
  });

  it("si un PATCH falla, ese objeto queda sin catalogar, se avisa de cuáles y NO se repite el import", async () => {
    server.use(http.patch(`${API}/items/:id`, () => HttpResponse.json(errorBody("ITEM_NOT_RESOLVABLE"), { status: 422 })));
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Aceptar Escultura de hierro como personalizado" }));
    await u.type(within(screen.getByRole("dialog")).getByLabelText("Volumen por unidad (m³)"), "0.4");
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Aceptar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await u.click(within(panel()).getByRole("button", { name: "Guardar en la habitación" }));
    const alert = await screen.findByText(/No se pudo marcar como personalizado: Escultura de hierro/);
    expect(alert).toHaveTextContent(/siguen en «sin catalogar»/);
    expect(calls.filter((c) => c.url === "import")).toHaveLength(1);
  });

  it("si el import falla (409) no se guarda nada, se avisa y la propuesta sigue intacta", async () => {
    server.use(http.post(`${API}/rooms/r1/items/import`, () => HttpResponse.json(errorBody("RESOURCE_LIMIT_REACHED"), { status: 409 })));
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Guardar en la habitación" }));
    expect(await within(panel()).findByText(/has alcanzado el límite permitido/i)).toBeInTheDocument();
    expect(within(panel()).getByText("Sillas del comedor")).toBeInTheDocument();
    expect(within(panel()).getByRole("button", { name: "Guardar en la habitación" })).toBeEnabled();
    expect(calls.filter((c) => c.method === "PATCH")).toEqual([]);
  });

  it("el botón de guardar no admite doble envío", async () => {
    view();
    const u = await analyze();
    await u.dblClick(within(panel()).getByRole("button", { name: "Guardar en la habitación" }));
    await screen.findByRole("heading", { name: "Resultado del guardado" });
    expect(calls.filter((c) => c.url === "import")).toHaveLength(1);
  });
});

describe("sin catalogar ya guardados (RN-8 con PATCH)", () => {
  const saved = (id: string, name: string) => ({
    id, room_id: "r1", catalog_key: null, catalog_key_obsolete: false, name, category: "otro", quantity: 1,
    approximate: false, unit_volume_m3: null, total_volume_m3: null, volume_source: "model_estimate",
    dimensions_cm: null, fragile: false, boxable: false, source: "ai", status: "needs_review", notes: "",
    catalog_snapshot_version: null, edited: false, created_at: "2026-10-04T10:00:00Z", updated_at: "2026-10-04T10:00:00Z",
  });

  it("asignar, aceptar como personalizado y descartar llaman a PATCH con su acción", async () => {
    roomBody = room([saved("s1", "Rara 1"), saved("s2", "Rara 2"), saved("s3", "Rara 3")]);
    view();
    const u = userEvent.setup();
    await u.click(await screen.findByRole("button", { name: "Asignar Rara 1 al catálogo" }));
    await u.click(await within(screen.getByRole("dialog")).findByRole("radio", { name: /Jarrón/ }));
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Asignar" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({ method: "PATCH", url: "s1", body: { action: "assign_catalog", catalog_key: "jarron" } });

    await u.click(screen.getByRole("button", { name: "Aceptar Rara 2 como personalizado" }));
    await u.type(within(screen.getByRole("dialog")).getByLabelText("Volumen por unidad (m³)"), "0,3");
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Aceptar" }));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1]).toEqual({ method: "PATCH", url: "s2", body: { action: "accept_custom", name: "Rara 2", fragile: false, boxable: false, unit_volume_m3: "0.3" } });

    await u.click(screen.getByRole("button", { name: "Descartar Rara 3" }));
    await waitFor(() => expect(calls).toHaveLength(3));
    expect(calls[2]).toEqual({ method: "PATCH", url: "s3", body: { action: "discard" } });
    expect(await screen.findByText("Objeto «Rara 3» descartado.")).toBeInTheDocument();
  });

  it("un fallo de la API al resolver se muestra en el diálogo", async () => {
    roomBody = room([saved("s1", "Rara 1")]);
    server.use(http.patch(`${API}/items/:id`, () => HttpResponse.json(errorBody("ITEM_NOT_RESOLVABLE"), { status: 422 })));
    view();
    const u = userEvent.setup();
    await u.click(await screen.findByRole("button", { name: "Aceptar Rara 1 como personalizado" }));
    await u.type(within(screen.getByRole("dialog")).getByLabelText("Volumen por unidad (m³)"), "0.3");
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Aceptar" }));
    expect(await within(screen.getByRole("dialog")).findByText(/no se puede resolver así/i)).toBeInTheDocument();
  });
});

describe("aviso al salir sin guardar y propuesta en memoria", () => {
  const beforeUnload = () => {
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    return event.defaultPrevented;
  };

  it("sin propuesta no hay aviso; con propuesta, beforeunload se cancela", async () => {
    view();
    await screen.findByRole("heading", { level: 1, name: "Salón" });
    expect(beforeUnload()).toBe(false);
    await analyze();
    await waitFor(() => expect(beforeUnload()).toBe(true));
  });

  it("al guardar o descartar se retira el aviso", async () => {
    view();
    const u = await analyze();
    await u.click(within(panel()).getByRole("button", { name: "Guardar en la habitación" }));
    await screen.findByRole("heading", { name: "Resultado del guardado" });
    await waitFor(() => expect(beforeUnload()).toBe(false));
  });

  it("un enlace interno pide confirmación: «Seguir aquí» se queda; «Salir sin guardar» navega", async () => {
    view();
    const u = await analyze();
    await waitFor(() => expect(beforeUnload()).toBe(true)); // el aviso ya está activo
    await u.click(screen.getByRole("link", { name: "← Volver a la mudanza" }));
    const dialog = await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" });
    expect(router.push).not.toHaveBeenCalled();
    await u.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(router.push).not.toHaveBeenCalled();
    await u.click(screen.getByRole("link", { name: "← Volver a la mudanza" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Salir sin guardar" }));
    expect(router.push).toHaveBeenCalledWith("/moves/m1/rooms");
  });

  it("el diálogo de salida no tiene violaciones axe serious/critical", async () => {
    view();
    const u = await analyze();
    await waitFor(() => expect(beforeUnload()).toBe(true));
    await u.click(screen.getByRole("link", { name: "← Volver a la mudanza" }));
    expect(await seriousViolations(await screen.findByRole("dialog"))).toEqual([]);
  });

  it("test_proposal_survives_leaving_the_room_and_is_restored_on_return (en memoria; el borrador es una capa aparte)", async () => {
    function Harness() {
      return <ToggleRoom />;
    }
    function ToggleRoom() {
      const [show, setShow] = useState(true);
      return (
        <>
          <button type="button" onClick={() => setShow((s) => !s)}>
            alternar
          </button>
          {show ? <RoomPage moveId="m1" roomId="r1" /> : <p>otra pantalla</p>}
        </>
      );
    }
    renderPrivate(<Harness />, { profile: true });
    const u = await analyze();
    await u.click(screen.getByRole("button", { name: "alternar" }));
    expect(screen.getByText("otra pantalla")).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "alternar" }));
    // al volver, la pestaña «Analizar con IA» avisa con texto de que hay una propuesta sin guardar
    await u.click(await screen.findByRole("tab", { name: /Analizar con IA.*propuesta sin guardar/ }));
    expect(await screen.findByRole("heading", { name: /Propuesta del análisis/ })).toBeInTheDocument();
    expect(within(panel()).getByText("Sillas del comedor")).toBeInTheDocument();
    expect(window.localStorage.length).toBe(0); // nada en localStorage (el borrador vive en sessionStorage y se prueba en room-screen)
    expect(document.cookie).toBe("");
  });

  it("test_proposals_are_cleared_when_the_session_closes_or_expires", async () => {
    function Probe() {
      const proposals = useProposals();
      return (
        <>
          <button type="button" onClick={() => proposals.append("r9", [{ uid: "u", catalogKey: "silla", name: "X", quantity: 1, approximate: false, category: null, fragile: false, boxable: null, dimensions: null, unitVolume: null, confidenceLevel: "alta", custom: null }], [])}>
            añadir
          </button>
          <p data-testid="count">{proposals.get("r9").entries.length}</p>
        </>
      );
    }
    const { app } = renderPrivate(<Probe />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole("button", { name: "añadir" }));
    expect(screen.getByTestId("count")).toHaveTextContent("1");
    // La caducidad de la sesión borra las propuestas (RequireAuth desmonta la pantalla)
    app.session.expire();
    await waitFor(() => expect(screen.queryByTestId("count")).toBeNull());
  });
});

describe("rediseño 14h: pestaña Analizar con IA", () => {
  it("14h §6.2: «(sin guardar)» es una píldora con texto; la cantidad conserva el campo de texto numérico y las acciones el texto actual", async () => {
    view();
    await analyze();
    const p = within(panel());
    expect(p.getByText("(sin guardar)")).toHaveClass("text-warn");
    const qty = p.getByLabelText("Cantidad de Libros del salón");
    expect(qty.tagName).toBe("INPUT");
    expect(qty).toHaveAttribute("inputmode", "numeric");
    expect(qty).toHaveClass("min-h-11");
    expect(p.getByRole("button", { name: "Guardar en la habitación" })).toHaveClass("min-h-11");
    expect(p.getByRole("button", { name: "Descartar la propuesta" })).toHaveClass("min-h-11");
    expect(p.queryByRole("button", { name: "Reemplazar" })).toBeNull(); // solo existe como radio «Al guardar»
  });

  it("14h §7: la propuesta se pliega en tarjetas por debajo de md (sin envoltorio con scroll horizontal)", async () => {
    view();
    await analyze();
    for (const table of within(panel()).getAllByRole("table")) {
      expect(table.className).not.toContain("min-w-[40rem]");
      expect(table.parentElement?.className ?? "").not.toContain("overflow-x-auto");
      expect(table).toHaveClass("md:table-fixed");
    }
    const row = within(panel()).getAllByRole("row")[1]!;
    expect(row).toHaveClass("max-md:block");
  });

  it("14h §6: la cuota va en la columna derecha (misma tarjeta compartida) y la tarjeta de foto tiene su <h2>", async () => {
    view();
    await analyze();
    expect(screen.getByRole("heading", { level: 2, name: "Analizar fotos" })).toBeInTheDocument();
    const quota = screen.getByRole("heading", { level: 2, name: "Análisis de fotos de hoy" }).closest("section")!;
    expect(quota.parentElement).toHaveClass("xl:order-last");
    expect(within(quota).getByRole("progressbar", { name: "Análisis usados hoy" })).toBeInTheDocument();
  });

  it("14h §8: la vista previa es la única <img> y viene de blob:", async () => {
    const { container } = view();
    await analyze();
    const imgs = container.querySelectorAll("img");
    expect(imgs.length).toBeLessThanOrEqual(1);
    for (const img of imgs) expect(img.getAttribute("src")).toMatch(/^blob:/);
  });
});
