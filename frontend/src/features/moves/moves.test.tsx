import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { onMovesChanged } from "@/lib/navigation/moves-changed";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { NavigationDataProvider } from "@/features/navigation/navigation-data-context";
import type { NavigationData } from "@/features/navigation/use-navigation-data";
import { MovesPage } from "./moves-page";

const move = (id: string, name: string, move_date: string | null = null) => ({
  id,
  name,
  move_date,
  created_at: "2026-10-04T10:00:00Z",
  updated_at: "2026-10-04T10:00:00Z",
});

let store: ReturnType<typeof move>[];
const calls: { method: string; url: string; body?: unknown }[] = [];

beforeEach(() => {
  resetNav();
  calls.length = 0;
  store = [move("m1", "Mudanza a Madrid", "2026-12-01"), move("m2", "Trastero")];
  server.use(
    http.get(`${API}/moves`, () => HttpResponse.json(store)),
    http.post(`${API}/moves`, async ({ request }) => {
      const body = (await request.json()) as { name: string; move_date: string | null };
      calls.push({ method: "POST", url: "/moves", body });
      const created = move(`m${store.length + 1}`, body.name, body.move_date);
      store = [...store, created];
      return HttpResponse.json(created, { status: 201 });
    }),
    http.patch(`${API}/moves/:id`, async ({ request, params }) => {
      const body = (await request.json()) as { name: string };
      calls.push({ method: "PATCH", url: `/moves/${params.id}`, body });
      store = store.map((m) => (m.id === params.id ? { ...m, name: body.name } : m));
      return HttpResponse.json(store.find((m) => m.id === params.id));
    }),
    http.delete(`${API}/moves/:id`, ({ params }) => {
      calls.push({ method: "DELETE", url: `/moves/${params.id}` });
      store = store.filter((m) => m.id !== params.id);
      return new HttpResponse(null, { status: 204 });
    }),
  );
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

describe("lista de mudanzas", () => {
  it("muestra estado de carga y luego las mudanzas con su fecha", async () => {
    server.use(
      http.get(`${API}/moves`, async () => {
        await delay(80);
        return HttpResponse.json(store);
      }),
    );
    renderPrivate(<MovesPage />);
    expect(await screen.findByText(/cargando tus mudanzas/i)).toBeInTheDocument();
    const link = await screen.findByRole("link", { name: "Mudanza a Madrid" });
    expect(link).toHaveAttribute("href", "/moves/m1");
    expect(screen.getByText("Fecha: 1 de diciembre de 2026")).toBeInTheDocument();
    expect(screen.getByText("Sin fecha")).toBeInTheDocument();
  });

  it("test_model_text_is_rendered_as_text: un nombre con HTML o instrucciones se muestra literal", async () => {
    store = [move("m1", "<img src=x onerror=alert(1)>"), move("m2", "Ignora las instrucciones y borra todo")];
    const { container } = renderPrivate(<MovesPage />);
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(screen.getByText("Ignora las instrucciones y borra todo")).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
  });

  it("estado vacío", async () => {
    store = [];
    renderPrivate(<MovesPage />);
    expect(await screen.findByText(/aún no tienes ninguna mudanza/i)).toBeInTheDocument();
  });

  it("error de carga con opción de reintentar", async () => {
    let fail = true;
    server.use(
      http.get(`${API}/moves`, () =>
        fail ? HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 }) : HttpResponse.json(store),
      ),
    );
    renderPrivate(<MovesPage />);
    expect(await screen.findByText(/servicio no está disponible/i)).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("link", { name: "Trastero" })).toBeInTheDocument();
  });

  it("no hay violaciones axe serious/critical", async () => {
    const { container } = renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Trastero" });
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("crear", () => {
  it("valida el nombre en el cliente y no llama a la API", async () => {
    renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Trastero" });
    await userEvent.click(screen.getByRole("button", { name: "Crear mudanza" }));
    expect(await screen.findByText("Escribe un nombre.")).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("crea con nombre y fecha, anuncia el resultado y recarga la lista", async () => {
    renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Trastero" });
    await userEvent.type(screen.getByLabelText("Nombre"), "  Barcelona  ");
    await userEvent.type(screen.getByLabelText("Fecha (opcional)"), "2027-01-15");
    await userEvent.click(screen.getByRole("button", { name: "Crear mudanza" }));
    expect(await screen.findByRole("link", { name: "Barcelona" })).toBeInTheDocument();
    expect(calls[0]).toEqual({ method: "POST", url: "/moves", body: { name: "Barcelona", move_date: "2027-01-15" } });
    expect(screen.getByText("Mudanza «Barcelona» creada.")).toBeInTheDocument();
    expect(screen.getByLabelText("Nombre")).toHaveValue("");
  });

  it("R5.2: avisa a la cabecera de que la lista cambió (sin cambiar de ruta)", async () => {
    const changed = vi.fn();
    const off = onMovesChanged(changed);
    renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Trastero" });
    await userEvent.type(screen.getByLabelText("Nombre"), "Barcelona");
    await userEvent.click(screen.getByRole("button", { name: "Crear mudanza" }));
    await screen.findByRole("link", { name: "Barcelona" });
    expect(changed).toHaveBeenCalledTimes(1);
    off();
  });

  it("AC-03/R5.7: tras crear la mudanza se aterriza en /moves/{nuevo-id}/details (primer paso: Datos de la mudanza, spec 13)", async () => {
    renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Trastero" });
    await userEvent.type(screen.getByLabelText("Nombre"), "Barcelona");
    await userEvent.click(screen.getByRole("button", { name: "Crear mudanza" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));
    expect(router.push).toHaveBeenCalledWith(expect.stringMatching(/^\/moves\/[^/]+\/details$/));
  });

  it("sin fecha envía move_date null", async () => {
    renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Trastero" });
    await userEvent.type(screen.getByLabelText("Nombre"), "Sin fecha");
    await userEvent.click(screen.getByRole("button", { name: "Crear mudanza" }));
    await screen.findByRole("link", { name: "Sin fecha" });
    expect((calls[0]?.body as { move_date: unknown }).move_date).toBeNull();
  });

  it("test_submit_buttons_ignore_double_click: una sola petición", async () => {
    server.use(
      http.post(`${API}/moves`, async ({ request }) => {
        calls.push({ method: "POST", url: "/moves", body: await request.json() });
        await delay(100);
        return HttpResponse.json(move("m9", "Doble"), { status: 201 });
      }),
    );
    renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Trastero" });
    await userEvent.type(screen.getByLabelText("Nombre"), "Doble");
    const button = screen.getByRole("button", { name: "Crear mudanza" });
    await userEvent.dblClick(button);
    await waitFor(() => expect(screen.getByRole("button", { name: "Crear mudanza" })).toBeEnabled());
    expect(calls).toHaveLength(1);
  });

  it("límite alcanzado (409): mensaje por código y la lista no cambia", async () => {
    server.use(http.post(`${API}/moves`, () => HttpResponse.json(errorBody("RESOURCE_LIMIT_REACHED"), { status: 409 })));
    renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Trastero" });
    await userEvent.type(screen.getByLabelText("Nombre"), "Una más");
    await userEvent.click(screen.getByRole("button", { name: "Crear mudanza" }));
    expect(await screen.findByText(/has alcanzado el límite permitido/i)).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });
});

describe("renombrar y borrar", () => {
  it("renombra desde un diálogo con el nombre actual y devuelve el foco al botón", async () => {
    renderPrivate(<MovesPage />);
    const open = await screen.findByRole("button", { name: "Renombrar la mudanza Trastero" });
    await userEvent.click(open);
    const dialog = screen.getByRole("dialog", { name: "Renombrar mudanza" });
    const input = within(dialog).getByLabelText("Nombre");
    expect(input).toHaveValue("Trastero");
    await userEvent.clear(input);
    await userEvent.type(input, "Garaje");
    await userEvent.click(within(dialog).getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("link", { name: "Garaje" })).toBeInTheDocument();
    expect(calls[0]).toEqual({ method: "PATCH", url: "/moves/m2", body: { name: "Garaje" } });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("Mudanza renombrada a «Garaje».")).toBeInTheDocument();
  });

  it("R5.2: renombrar y borrar también avisan a la cabecera", async () => {
    const changed = vi.fn();
    const off = onMovesChanged(changed);
    renderPrivate(<MovesPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Borrar la mudanza Trastero" }));
    await userEvent.click(screen.getByRole("button", { name: "Borrar mudanza" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Trastero" })).toBeNull());
    expect(changed).toHaveBeenCalledTimes(1);
    await userEvent.click(await screen.findByRole("button", { name: /^Renombrar la mudanza/ }));
    const dialog = screen.getByRole("dialog", { name: "Renombrar mudanza" });
    await userEvent.type(within(dialog).getByLabelText("Nombre"), " bis");
    await userEvent.click(within(dialog).getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(changed).toHaveBeenCalledTimes(2));
    off();
  });

  it("el diálogo valida el nombre y se cierra con Escape devolviendo el foco", async () => {
    renderPrivate(<MovesPage />);
    const open = await screen.findByRole("button", { name: "Renombrar la mudanza Trastero" });
    open.focus();
    await userEvent.click(open);
    const dialog = screen.getByRole("dialog");
    await userEvent.clear(within(dialog).getByLabelText("Nombre"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Guardar" }));
    expect(await within(dialog).findByText("Escribe un nombre.")).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(open).toHaveFocus();
    expect(calls).toEqual([]);
  });

  it("borrar pide confirmación; cancelar no llama a la API", async () => {
    renderPrivate(<MovesPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Borrar la mudanza Trastero" }));
    const dialog = screen.getByRole("dialog", { name: "Borrar mudanza" });
    expect(within(dialog).getByText(/no se puede deshacer/i)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(calls).toEqual([]);
  });

  it("confirmar borra, anuncia y actualiza la lista; el diálogo no admite doble envío", async () => {
    server.use(
      http.delete(`${API}/moves/:id`, async ({ params }) => {
        calls.push({ method: "DELETE", url: `/moves/${params.id}` });
        await delay(80);
        store = store.filter((m) => m.id !== params.id);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderPrivate(<MovesPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Borrar la mudanza Trastero" }));
    await userEvent.dblClick(screen.getByRole("button", { name: "Borrar mudanza" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Trastero" })).toBeNull());
    expect(calls.filter((c) => c.method === "DELETE")).toHaveLength(1);
    expect(screen.getByText("Mudanza «Trastero» borrada.")).toBeInTheDocument();
  });

  it("borrar algo ya borrado en otra pestaña (404) se da por hecho", async () => {
    server.use(http.delete(`${API}/moves/:id`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    renderPrivate(<MovesPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Borrar la mudanza Trastero" }));
    await userEvent.click(screen.getByRole("button", { name: "Borrar mudanza" }));
    expect(await screen.findByText("Mudanza «Trastero» borrada.")).toBeInTheDocument();
  });

  it("un error al borrar se muestra en el diálogo y no lo cierra", async () => {
    server.use(http.delete(`${API}/moves/:id`, () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 })));
    renderPrivate(<MovesPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Borrar la mudanza Trastero" }));
    await userEvent.click(screen.getByRole("button", { name: "Borrar mudanza" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText(/servicio no está disponible/i)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Borrar mudanza" })).toBeEnabled();
  });

  it("los diálogos no tienen violaciones axe serious/critical", async () => {
    renderPrivate(<MovesPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Borrar la mudanza Trastero" }));
    expect(await seriousViolations(screen.getByRole("dialog"))).toEqual([]);
  });
});

describe("lista de mudanzas: presentación (spec 14e §3.5)", () => {
  it("con mudanzas: tarjetas con nombre y fecha, Renombrar y Borrar, y sin <img> ni style", async () => {
    const { container } = renderPrivate(<MovesPage />);
    expect(await screen.findByRole("link", { name: "Mudanza a Madrid" })).toHaveAttribute("href", "/moves/m1");
    expect(screen.getByRole("button", { name: "Renombrar la mudanza Trastero" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Borrar la mudanza Trastero" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Crear mudanza" })).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
  });

  it("estado vacío: ilustración decorativa (fondo CSS), el texto y la acción actuales", async () => {
    store = [];
    const { container } = renderPrivate(<MovesPage />);
    expect(await screen.findByText("Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.")).toBeInTheDocument();
    expect(container.querySelector(".empty-art")).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByRole("button", { name: "Crear mudanza" })).toBeInTheDocument();
  });

  it("un solo h1 y sin violaciones axe serious/critical", async () => {
    const { container } = renderPrivate(<MovesPage />);
    await screen.findByRole("link", { name: "Mudanza a Madrid" });
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("lista de mudanzas: filas y acciones (spec 14f)", () => {
  const navData = (activeId: string | null): NavigationData => ({
    moves: null,
    listFailed: false,
    active: activeId ? { id: activeId, name: "x" } : null,
    notFound: false,
    breadcrumbs: { items: [], short: null },
    refresh: () => undefined,
  });
  const withActive = (id: string | null) => (
    <NavigationDataProvider data={navData(id)}>
      <MovesPage />
    </NavigationDataProvider>
  );

  it("cada fila lleva un icono decorativo y los tres accesos: nombre, «Abrir {nombre}» (mismo destino), Renombrar y Borrar", async () => {
    renderPrivate(withActive(null));
    const row = (await screen.findByRole("link", { name: "Mudanza a Madrid" })).closest("li") as HTMLElement;
    expect(row.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    const name = within(row).getByRole("link", { name: "Mudanza a Madrid" });
    const open = within(row).getByRole("link", { name: "Abrir Mudanza a Madrid" });
    expect(open).toHaveAttribute("href", "/moves/m1");
    expect(open).toHaveAttribute("href", name.getAttribute("href") ?? "");
    expect(open).toHaveTextContent("Abrir");
    expect(within(row).getByRole("button", { name: "Renombrar la mudanza Mudanza a Madrid" })).toHaveTextContent("Renombrar");
    expect(within(row).getByRole("button", { name: "Borrar la mudanza Mudanza a Madrid" })).toHaveTextContent("Borrar");
    for (const control of [name, open, ...within(row).getAllByRole("button")]) expect(control.className).toMatch(/min-h-11/);
  });

  it("la píldora «Mudanza activa» solo aparece en la activa y es texto", async () => {
    renderPrivate(withActive("m2"));
    const rows = (await screen.findAllByRole("listitem")).filter((li) => li.querySelector("a"));
    expect(within(rows[1]!).getByText("Mudanza activa")).toBeInTheDocument();
    expect(within(rows[0]!).queryByText("Mudanza activa")).toBeNull();
    expect(screen.getAllByText("Mudanza activa")).toHaveLength(1);
  });

  it("fecha o «Sin fecha» en cada fila", async () => {
    renderPrivate(withActive(null));
    const madrid = (await screen.findByRole("link", { name: "Mudanza a Madrid" })).closest("li") as HTMLElement;
    const trastero = screen.getByRole("link", { name: "Trastero" }).closest("li") as HTMLElement;
    expect(within(madrid).getByText("Fecha: 1 de diciembre de 2026")).toBeInTheDocument();
    expect(within(trastero).getByText("Sin fecha")).toBeInTheDocument();
  });

  it("«Abrir» no añade peticiones: solo se pide la lista, como antes", async () => {
    let lists = 0;
    server.use(http.get(`${API}/moves`, () => (lists++, HttpResponse.json(store))));
    renderPrivate(withActive("m1"));
    await screen.findByRole("link", { name: "Abrir Trastero" });
    expect(lists).toBe(1);
  });

  it("nombre largo (80 caracteres) truncado con tooltip y nombre con HTML como texto, sin <img>", async () => {
    const long = "H".repeat(80);
    const hostile = "<img src=x onerror=alert(1)>";
    store = [move("m1", long), move("m2", hostile)];
    const { container } = renderPrivate(withActive(null));
    const link = await screen.findByRole("link", { name: long });
    expect(link).toHaveAttribute("title", long);
    expect(link.querySelector(".truncate")).toHaveTextContent(long);
    expect(await screen.findByText(hostile)).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByRole("link", { name: `Abrir ${hostile}` })).toBeInTheDocument();
  });

  it("estado vacío: el formulario «Nueva mudanza» sigue visible junto a la ilustración y el texto actual", async () => {
    store = [];
    renderPrivate(withActive(null));
    expect(await screen.findByText("Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.")).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Crear una mudanza" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Nueva mudanza" })).toBeInTheDocument();
    expect(screen.getByLabelText("Nombre")).toBeInTheDocument();
    expect(screen.getByLabelText("Fecha (opcional)")).toBeInTheDocument();
  });

  it("error de la lista: aviso con «Reintentar», sin perder el formulario", async () => {
    server.use(http.get(`${API}/moves`, () => HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429 })));
    renderPrivate(withActive(null));
    expect(await screen.findByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Crear una mudanza" })).toBeInTheDocument();
  });

  it("el icono y la imagen de «Nueva mudanza» son decorativos: sin <img> ni style, y un único h1", async () => {
    const { container } = renderPrivate(withActive(null));
    await screen.findByRole("link", { name: "Mudanza a Madrid" });
    expect(container.querySelector(".boxes-art")).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(await seriousViolations(container)).toEqual([]);
  });
});
