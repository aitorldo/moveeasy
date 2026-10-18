import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProfileProvider } from "@/features/account/profile-context";
import { AppProvider } from "@/features/auth/session-context";
import { RequireAuth } from "@/features/auth/require-auth";
import { MoveFlowProvider } from "@/features/navigation/move-flow-provider";
import { NavigationGuardProvider } from "@/features/navigation/navigation-guard";
import { ProposalProvider, useProposals } from "@/features/proposals/proposal-context";
import { createApp } from "@/lib/app";
import { createLastRoom, LAST_ROOM_PREFIX } from "@/lib/rooms/last-room";
import { DRAFT_PREFIX } from "@/lib/rooms/proposal-draft";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, loggedIn, nav, PROFILE, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { RoomPage } from "./room-page";

// Spec 12 fase F2: pantalla de habitación con pestañas, conmutador, borrador de la propuesta y
// tabla de objetos que se pliega en tarjetas (R6.4, R8.1-R8.3, AC-15 a AC-17, AC-20, AC-21; CL7, CL10).

const M = "11111111-1111-4111-8111-111111111111";
const R1 = "55555555-5555-4555-8555-555555555555";
const R2 = "66666666-6666-4666-8666-666666666666";
const R3 = "77777777-7777-4777-8777-777777777777";
const OTHER_MOVE = "22222222-2222-4222-8222-222222222222";

const det = (over: Record<string, unknown> = {}) => ({
  catalog_key: "silla", name: "Silla", quantity: 4, unit_volume_m3: "0.20", total_volume_m3: "0.80", confidence: 0.9,
  confidence_level: "alta", is_estimated: false, fragile: false, label: "Sillas del comedor", category: "mueble",
  approximate: false, status: "confirmed", volume_source: "catalog", unit_volume_exact_m3: "0.2",
  unit_volume_known: true, boxable: false, dimensions_cm: null, ...over,
});
const ANALYSIS = { room_type: "salon", catalog_version: "2.0.0", total_volume_m3: "0.80", warnings: [], items: [det()] };

const roomBody = (id: string, name: string, over: Record<string, unknown> = {}, items: unknown[] = []) => ({
  id, move_id: M, name, room_type: "salon", position: 0, created_at: "2026-10-04T10:00:00Z", updated_at: "2026-10-04T10:00:00Z",
  catalog_version: "2.0.0",
  groups: items.length ? [{ category: "mueble", item_count: items.length, total_volume_m3: "0.40", items }] : [],
  totals: { item_count: items.length, total_volume_m3: "0.40", pending_review: 0, provisional_volume_m3: "0.00" },
  ...over,
});
const item = (id: string, name: string) => ({
  id, room_id: R1, catalog_key: "silla", catalog_key_obsolete: false, name, category: "mueble", quantity: 2, approximate: false,
  unit_volume_m3: "0.20", total_volume_m3: "0.40", volume_source: "catalog", dimensions_cm: null, fragile: false, boxable: false,
  source: "manual", status: "confirmed", notes: "", catalog_snapshot_version: "2.0.0", edited: false, created_at: "x", updated_at: "x",
});

interface World {
  rooms: { id: string; name: string; item_count?: number }[];
  room: Record<string, ReturnType<typeof roomBody> | "gone">;
  analyzeCalls: number;
  imports: unknown[];
}
let world: World;

const catalogEntry = { key: "silla", name: "Silla", category: "mueble", unit: "pieza", volume_m3: "0.2", fragile_default: false, boxable: false, preferred_box: null, aliases: [], bulk: false, container: null, fill_levels: null };

beforeEach(() => {
  resetNav();
  sessionStorage.clear();
  localStorage.clear();
  loggedIn();
  nav.pathname = `/moves/${M}/rooms/${R1}`;
  world = {
    rooms: [{ id: R1, name: "Salón" }, { id: R2, name: "Cocina" }, { id: R3, name: "Baño" }],
    room: { [R1]: roomBody(R1, "Salón", {}, [item("i1", "Silla de comedor")]), [R2]: roomBody(R2, "Cocina"), [R3]: roomBody(R3, "Baño") },
    analyzeCalls: 0,
    imports: [],
  };
  server.use(
    http.get(`${API}/users/me`, () => HttpResponse.json(PROFILE)),
    http.get(`${API}/moves/${M}`, () =>
      HttpResponse.json({ id: M, name: "Piso", move_date: null, rooms: world.rooms.map((r) => ({ item_count: 1, ...r })), total_volume_m3: "1", pending_review: 0 }),
    ),
    http.get(`${API}/moves/${M}/budget/inputs`, () => HttpResponse.json(errorBody("BUDGET_INPUTS_NOT_FOUND"), { status: 404 })),
    http.get(`${API}/moves/${M}/planner`, () => HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 })),
    http.get(`${API}/rooms/:id`, ({ params }) => {
      const body = world.room[String(params.id)];
      return !body || body === "gone" ? HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 }) : HttpResponse.json(body);
    }),
    http.get(`${API}/catalog`, () => HttpResponse.json({ catalog_version: "2.0.0", content_hash: "h", items: [catalogEntry] })),
    http.post(`${API}/rooms/analyze`, () => (world.analyzeCalls++, HttpResponse.json(ANALYSIS))),
    http.post(`${API}/rooms/:id/items/import`, async ({ request }) => {
      const body = (await request.json()) as { items: unknown[] };
      world.imports.push(body);
      return HttpResponse.json({ added: body.items.length, replaced: 0, kept_edited: 0, warnings: [], item_ids: body.items.map((_, i) => `n${i}`) });
    }),
  );
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
  vi.restoreAllMocks();
  document.title = "";
});

function tree(roomId: string, app = apps[0]!) {
  return (
    <AppProvider app={app}>
      <NavigationGuardProvider>
        <ProposalProvider>
          <ProfileProvider>
            <RequireAuth>
              <MoveFlowProvider moveId={M}>
                <RoomPage moveId={M} roomId={roomId} />
              </MoveFlowProvider>
            </RequireAuth>
          </ProfileProvider>
        </ProposalProvider>
      </NavigationGuardProvider>
    </AppProvider>
  );
}
function mount(roomId = R1) {
  const app = createApp();
  apps.push(app);
  const view = render(tree(roomId, app));
  return { app, ...view, rerenderRoom: (id: string) => view.rerender(tree(id, app)) };
}
const jpeg = () => new File([new Uint8Array(8)], "salon.jpg", { type: "image/jpeg" });
const tabs = () => screen.findByRole("tablist", { name: "Secciones de la habitación" });
const draftKeys = () => Object.keys(sessionStorage).filter((k) => k.startsWith(DRAFT_PREFIX));

async function analyze(user = userEvent.setup({ applyAccept: false })) {
  await user.click(await screen.findByRole("tab", { name: /Analizar con IA/ }));
  await user.upload(await screen.findByLabelText(/foto de la habitación/i), jpeg());
  await user.click(screen.getByRole("button", { name: "Analizar foto" }));
  await screen.findByRole("heading", { name: /Propuesta del análisis/ });
  return user;
}

describe("Pestañas «Objetos» / «Analizar con IA» (R8.2; WAI-ARIA tabs; ?tab= en la URL)", () => {
  it("R8.2: tablist con dos pestañas diferenciadas; por defecto «Objetos» seleccionada y su panel visible", async () => {
    mount();
    const list = await tabs();
    const [objects, analyze] = within(list).getAllByRole("tab") as [HTMLElement, HTMLElement];
    expect(objects).toHaveAccessibleName("Objetos");
    expect(objects).toHaveAttribute("aria-selected", "true");
    expect(analyze).toHaveAttribute("aria-selected", "false");
    expect(objects.getAttribute("aria-controls")).toBeTruthy();
    const panel = screen.getByRole("tabpanel", { name: "Objetos" });
    expect(panel.id).toBe(objects.getAttribute("aria-controls"));
    expect(within(panel).getByText("Silla de comedor")).toBeInTheDocument();
    expect(screen.queryByRole("tabpanel", { name: /Analizar con IA/ })).toBeNull(); // el otro panel está oculto
  });

  it("el panel «Analizar con IA» no está visible en «Objetos» (formulario de foto oculto)", async () => {
    mount();
    await tabs();
    expect(screen.getByLabelText(/foto de la habitación/i)).not.toBeVisible(); // montado (conserva la foto elegida) pero oculto
  });

  it("?tab=analyze abre la pestaña de análisis", async () => {
    nav.search = "tab=analyze";
    mount();
    const list = await tabs();
    expect(within(list).getByRole("tab", { name: /Analizar con IA/ })).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByLabelText(/foto de la habitación/i)).toBeInTheDocument();
  });

  it.each(["<script>", "otra", "ANALYZE", "../x", ""])("?tab=%j inválido → cae en «Objetos»", async (bad) => {
    nav.search = `tab=${encodeURIComponent(bad)}`;
    mount();
    expect(within(await tabs()).getByRole("tab", { name: "Objetos" })).toHaveAttribute("aria-selected", "true");
  });

  it("elegir la pestaña la refleja en la URL (?tab=analyze) sin añadir historial y mantiene el foco en la pestaña", async () => {
    mount();
    const user = userEvent.setup();
    const analyzeTab = within(await tabs()).getByRole("tab", { name: /Analizar con IA/ });
    await user.click(analyzeTab);
    expect(router.replace).toHaveBeenCalledWith(`/moves/${M}/rooms/${R1}?tab=analyze`, { scroll: false });
    expect(analyzeTab).toHaveAttribute("aria-selected", "true");
    expect(analyzeTab).toHaveFocus();
    expect(await screen.findByLabelText(/foto de la habitación/i)).toBeInTheDocument();
    await user.click(within(await tabs()).getByRole("tab", { name: "Objetos" }));
    expect(router.replace).toHaveBeenLastCalledWith(`/moves/${M}/rooms/${R1}`, { scroll: false });
  });

  it("teclado: flechas, Inicio y Fin mueven la selección y el foco; tabindex itinerante", async () => {
    mount();
    const user = userEvent.setup();
    const list = await tabs();
    const [objects, analyze] = within(list).getAllByRole("tab") as [HTMLElement, HTMLElement];
    expect(objects).toHaveAttribute("tabindex", "0");
    expect(analyze).toHaveAttribute("tabindex", "-1");
    objects.focus();
    await user.keyboard("{ArrowRight}");
    expect(analyze).toHaveAttribute("aria-selected", "true");
    expect(analyze).toHaveFocus();
    expect(analyze).toHaveAttribute("tabindex", "0");
    await user.keyboard("{ArrowRight}"); // da la vuelta
    expect(objects).toHaveFocus();
    await user.keyboard("{End}");
    expect(analyze).toHaveFocus();
    await user.keyboard("{Home}");
    expect(objects).toHaveFocus();
    await user.keyboard("{ArrowLeft}");
    expect(analyze).toHaveFocus();
  });

  it("R10.5: el título del documento refleja la habitación y la pestaña", async () => {
    mount();
    const user = userEvent.setup();
    await tabs();
    await waitFor(() => expect(document.title).toBe("Salón · Objetos"));
    await user.click(within(await tabs()).getByRole("tab", { name: /Analizar con IA/ }));
    expect(document.title).toBe("Salón · Analizar con IA");
  });

  it("una propuesta pendiente se indica en el texto de la pestaña de análisis (no solo con color)", async () => {
    mount();
    await analyze();
    await userEvent.click(within(await tabs()).getByRole("tab", { name: "Objetos" }));
    expect(within(await tabs()).getByRole("tab", { name: /Analizar con IA.*propuesta sin guardar/ })).toBeInTheDocument();
  });

  it("AC-21: en táctil, el campo de foto de la pestaña de análisis ofrece la cámara y la galería", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("coarse"), media: query, addEventListener() {}, removeEventListener() {} }));
    nav.search = "tab=analyze";
    mount();
    expect(await screen.findByRole("button", { name: "Hacer foto de la habitación" })).toBeInTheDocument();
    expect(screen.getByTestId("room-photo-camera-input")).toHaveAttribute("capture", "environment");
    expect(screen.getByRole("button", { name: "Elegir foto de la galería" })).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("sin violaciones axe serious/critical en ambas pestañas", async () => {
    const { container } = mount();
    const user = userEvent.setup();
    await tabs();
    expect(await seriousViolations(container)).toEqual([]);
    await user.click(within(await tabs()).getByRole("tab", { name: /Analizar con IA/ }));
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("Conmutador de habitaciones (R8.1; AC-15)", () => {
  const switcher = () => screen.findByRole("navigation", { name: "Habitaciones de la mudanza" });

  it("AC-15: lista las habitaciones de la mudanza con la actual marcada (aria-current) y enlaces que conservan la pestaña", async () => {
    nav.search = "tab=analyze";
    mount();
    const links = within(await switcher()).getAllByRole("link");
    expect(links.map((l) => l.textContent)).toEqual(["Salón", "Cocina", "Baño"]);
    expect(links[0]).toHaveAttribute("aria-current", "page");
    expect(links[1]).not.toHaveAttribute("aria-current");
    expect(links.map((l) => l.getAttribute("href"))).toEqual([
      `/moves/${M}/rooms/${R1}?tab=analyze`,
      `/moves/${M}/rooms/${R2}?tab=analyze`,
      `/moves/${M}/rooms/${R3}?tab=analyze`,
    ]);
  });

  it("en la pestaña «Objetos» los enlaces no llevan ?tab=", async () => {
    mount();
    const hrefs = within(await switcher()).getAllByRole("link").map((l) => l.getAttribute("href"));
    expect(hrefs[1]).toBe(`/moves/${M}/rooms/${R2}`);
  });

  it("no pide el detalle de cada habitación: usa las habitaciones que ya carga el flujo de la mudanza (sin N+1)", async () => {
    const requested: string[] = [];
    server.use(http.get(`${API}/rooms/:id`, ({ params }) => (requested.push(String(params.id)), HttpResponse.json(world.room[String(params.id)] as object))));
    mount();
    await switcher();
    await screen.findByText("Silla de comedor");
    expect(requested).toEqual([R1]);
  });

  it("móvil: un desplegable «Habitación» (select) con las mismas opciones; elegir una navega conservando la pestaña", async () => {
    nav.search = "tab=analyze";
    mount();
    await switcher();
    const select = screen.getByLabelText("Habitación");
    expect(select.tagName).toBe("SELECT");
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual(["Salón", "Cocina", "Baño"]);
    await userEvent.selectOptions(select, R2);
    expect(router.push).toHaveBeenCalledWith(`/moves/${M}/rooms/${R2}?tab=analyze`);
  });

  it("una sola habitación: no hay conmutador (no aporta opciones)", async () => {
    world.rooms = [{ id: R1, name: "Salón" }];
    mount();
    await screen.findByText("Silla de comedor");
    await waitFor(() => expect(document.title).toBe("Salón · Objetos"));
    expect(screen.queryByRole("navigation", { name: "Habitaciones de la mudanza" })).toBeNull();
    expect(screen.queryByLabelText("Habitación")).toBeNull();
  });

  it("CL10/A03: nombres largos con elipsis y tooltip; HTML como texto", async () => {
    const evil = `<img src=x onerror=alert(1)>${"z".repeat(70)}`;
    world.rooms = [{ id: R1, name: "Salón" }, { id: R2, name: evil }];
    const { container } = mount();
    const link = within(await switcher()).getByRole("link", { name: evil });
    expect(link).toHaveAttribute("title", evil);
    expect(within(link).getByText(evil)).toHaveClass("truncate");
    expect(container.querySelector("img")).toBeNull();
  });

  it("muchas habitaciones: las píldoras envuelven en varias líneas dentro de su contenedor, no ensanchan la página", async () => {
    world.rooms = Array.from({ length: 20 }, (_, i) => ({ id: `${i}`.padStart(8, "0") + "-0000-4000-8000-000000000000", name: `Habitación número ${i + 1}` }));
    world.rooms[0] = { id: R1, name: "Salón" };
    mount();
    const list = within(await switcher()).getByRole("list");
    expect(list).toHaveClass("flex-wrap"); // 14h §7: envuelve (antes overflow-x-auto); no ensancha la página
    expect((await switcher()).className).toContain("min-w-0");
    for (const link of within(list).getAllByRole("link")) expect(link).toHaveClass("min-h-11", "shrink-0");
  });

  it("cambiar de habitación con una propuesta pendiente NO pide confirmación y no la pierde", async () => {
    const seen: { current: ReturnType<typeof useProposals> | null } = { current: null };
    function Spy() {
      seen.current = useProposals();
      return null;
    }
    const app = createApp();
    apps.push(app);
    render(
      <AppProvider app={app}>
        <NavigationGuardProvider>
          <ProposalProvider>
            <Spy />
            <ProfileProvider>
              <RequireAuth>
                <MoveFlowProvider moveId={M}>
                  <RoomPage moveId={M} roomId={R1} />
                </MoveFlowProvider>
              </RequireAuth>
            </ProfileProvider>
          </ProposalProvider>
        </NavigationGuardProvider>
      </AppProvider>,
    );
    await analyze();
    await userEvent.click(within(await switcher()).getByRole("link", { name: "Cocina" }));
    expect(screen.queryByRole("dialog", { name: "Tienes cambios sin guardar" })).toBeNull();
    expect(seen.current?.get(R1).entries.length).toBeGreaterThan(0);
  });

  it("salir de la mudanza con una propuesta pendiente SÍ pide confirmación (se mantiene el aviso)", async () => {
    mount();
    await analyze();
    await userEvent.click(screen.getByRole("link", { name: "← Volver a la mudanza" }));
    expect(await screen.findByRole("dialog", { name: "Tienes cambios sin guardar" })).toBeInTheDocument();
  });

  it("R10.5: al cambiar de habitación cambia el título del documento", async () => {
    const view = mount();
    await waitFor(() => expect(document.title).toBe("Salón · Objetos"));
    view.rerenderRoom(R2);
    await waitFor(() => expect(document.title).toBe("Cocina · Objetos"));
  });
});

describe("Nombre largo y resultado del guardado (CL10; fase F2)", () => {
  it("CL10: el título (h1) se trunca con elipsis y ofrece el nombre completo, sin ensanchar la página", async () => {
    const long = "H".repeat(80);
    world.room[R1] = roomBody(R1, long, {}, [item("i1", "Silla de comedor")]);
    mount();
    const h1 = await screen.findByRole("heading", { level: 1, name: long });
    expect(h1).toHaveClass("truncate");
    expect(h1).toHaveAttribute("title", long);
  });

  it("tras guardar la propuesta se vuelve a «Objetos» y el resultado del guardado se ve sin cambiar de pestaña", async () => {
    mount();
    const user = await analyze();
    await user.click(screen.getByRole("button", { name: "Guardar en la habitación" }));
    expect(await screen.findByRole("heading", { name: "Resultado del guardado" })).toBeVisible();
    expect(screen.getByRole("tab", { name: "Objetos" })).toHaveAttribute("aria-selected", "true");
    expect(router.replace).toHaveBeenLastCalledWith(`/moves/${M}/rooms/${R1}`, { scroll: false });
  });
});

describe("Última habitación abierta por mudanza (R8.3)", () => {
  it("al abrir una habitación se recuerda para esa mudanza", async () => {
    mount(R2);
    await screen.findByRole("heading", { level: 1, name: "Cocina" });
    await waitFor(() => expect(localStorage.getItem(`${LAST_ROOM_PREFIX}${M}`)).toBe(R2));
  });

  it("una habitación de OTRA mudanza (move_id distinto) no se recuerda", async () => {
    world.room[R2] = roomBody(R2, "Cocina", { move_id: OTHER_MOVE });
    mount(R2);
    await screen.findByRole("heading", { level: 1, name: "Cocina" });
    await new Promise((r) => setTimeout(r, 30));
    expect(localStorage.getItem(`${LAST_ROOM_PREFIX}${M}`)).toBeNull();
  });

  it("habitación borrada desde otra pestaña (404): se descarta lastRoom y se vuelve a /rooms con un aviso", async () => {
    createLastRoom().remember(M, R2);
    world.room[R2] = "gone";
    mount(R2);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith(`/moves/${M}/rooms?aviso=habitacion-borrada`));
    expect(localStorage.getItem(`${LAST_ROOM_PREFIX}${M}`)).toBeNull();
  });
});

describe("Recuperar la propuesta de IA tras recargar (R6.4; AC-16, AC-17; CL7)", () => {
  const recover = () => screen.findByRole("status", { name: "Propuesta sin guardar" });

  it("AC-16/AC-17: al analizar, el borrador se guarda en sessionStorage con solo el JSON de los objetos (sin fotos)", async () => {
    mount();
    await analyze();
    await waitFor(() => expect(draftKeys()).toEqual([`${DRAFT_PREFIX}${M}:${R1}`]));
    const saved = sessionStorage.getItem(draftKeys()[0]!) ?? "";
    expect(JSON.parse(saved).entries).toHaveLength(1);
    expect(saved).not.toMatch(/data:|blob:|base64|[A-Za-z0-9+/=]{150,}/i);
    expect(JSON.stringify({ ...sessionStorage })).not.toMatch(/salon\.jpg/);
  });

  it("CL7/AC-16: tras recargar se ofrece «Recuperar propuesta»; recuperar NO llama al análisis (no gasta cuota)", async () => {
    const first = mount();
    await analyze();
    await waitFor(() => expect(draftKeys()).toHaveLength(1));
    expect(world.analyzeCalls).toBe(1);
    first.unmount(); // «recargar»: la memoria se pierde, sessionStorage sigue
    apps.splice(0).forEach((a) => a.session.dispose());
    loggedIn();
    mount();
    const notice = await recover();
    expect(notice).toHaveTextContent(/propuesta/i);
    expect(screen.queryByRole("heading", { name: /Propuesta del análisis/ })).toBeNull();
    await userEvent.click(within(notice).getByRole("button", { name: "Recuperar propuesta" }));
    expect(await screen.findByRole("heading", { name: /Propuesta del análisis/ })).toBeInTheDocument();
    expect(screen.getByText("Sillas del comedor")).toBeInTheDocument();
    expect(world.analyzeCalls).toBe(1); // ninguna llamada nueva
    expect(screen.queryByRole("status", { name: "Propuesta sin guardar" })).toBeNull();
  });

  it("recuperar abre la pestaña de análisis y la propuesta recuperada se guarda con la validación de servidor habitual", async () => {
    const first = mount();
    await analyze();
    await waitFor(() => expect(draftKeys()).toHaveLength(1));
    first.unmount();
    apps.splice(0).forEach((a) => a.session.dispose());
    loggedIn();
    mount();
    await userEvent.click(within(await recover()).getByRole("button", { name: "Recuperar propuesta" }));
    await userEvent.click(await screen.findByRole("button", { name: "Guardar en la habitación" }));
    await waitFor(() => expect(world.imports).toHaveLength(1)); // POST /items/import, como una propuesta recién generada
    expect((world.imports[0] as { items: { catalog_key: string }[] }).items[0]?.catalog_key).toBe("silla");
    await waitFor(() => expect(draftKeys()).toEqual([])); // AC-16: se elimina al aceptar
  });

  it("«Descartar» elimina el borrador sin recuperar nada", async () => {
    const first = mount();
    await analyze();
    await waitFor(() => expect(draftKeys()).toHaveLength(1));
    first.unmount();
    apps.splice(0).forEach((a) => a.session.dispose());
    loggedIn();
    mount();
    await userEvent.click(within(await recover()).getByRole("button", { name: "Eliminar borrador" }));
    await waitFor(() => expect(draftKeys()).toEqual([]));
    expect(screen.queryByRole("heading", { name: /Propuesta del análisis/ })).toBeNull();
    expect(screen.queryByRole("status", { name: "Propuesta sin guardar" })).toBeNull();
  });

  it("AC-16: «Descartar todo» en la propuesta elimina el borrador", async () => {
    mount();
    const user = await analyze();
    await waitFor(() => expect(draftKeys()).toHaveLength(1));
    await user.click(screen.getByRole("button", { name: "Descartar la propuesta" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Descartar la propuesta" })).getByRole("button", { name: "Descartar propuesta" }));
    await waitFor(() => expect(draftKeys()).toEqual([]));
  });

  it("CL7: si ya hay propuesta en memoria no se ofrece recuperar otra", async () => {
    mount();
    await analyze();
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByRole("status", { name: "Propuesta sin guardar" })).toBeNull();
  });

  it("propuesta obsoleta: habitación borrada (404) → se descarta el borrador sin ofrecerlo", async () => {
    sessionStorage.setItem(`${DRAFT_PREFIX}${M}:${R2}`, JSON.stringify({ v: 1, entries: [], warnings: [] }));
    world.room[R2] = "gone";
    // Un borrador válido de una habitación que ya no existe
    const valid = { v: 1, warnings: [], entries: [{ uid: "u1", catalogKey: "silla", name: "Silla", quantity: 1, approximate: false, category: "mueble", fragile: false, boxable: null, dimensions: null, unitVolume: "0.20", confidenceLevel: "alta", custom: null }] };
    sessionStorage.setItem(`${DRAFT_PREFIX}${M}:${R2}`, JSON.stringify(valid));
    mount(R2);
    await waitFor(() => expect(router.replace).toHaveBeenCalled());
    expect(screen.queryByRole("status", { name: "Propuesta sin guardar" })).toBeNull();
    await waitFor(() => expect(sessionStorage.getItem(`${DRAFT_PREFIX}${M}:${R2}`)).toBeNull());
  });

  it("propuesta de una habitación que pertenece a OTRA mudanza (move_id distinto): se descarta (A01)", async () => {
    world.room[R1] = roomBody(R1, "Salón", { move_id: OTHER_MOVE });
    const valid = { v: 1, warnings: [], entries: [{ uid: "u1", catalogKey: "silla", name: "Silla", quantity: 1, approximate: false, category: "mueble", fragile: false, boxable: null, dimensions: null, unitVolume: "0.20", confidenceLevel: "alta", custom: null }] };
    sessionStorage.setItem(`${DRAFT_PREFIX}${M}:${R1}`, JSON.stringify(valid));
    mount();
    await screen.findByRole("heading", { level: 1, name: "Salón" });
    expect(screen.queryByRole("status", { name: "Propuesta sin guardar" })).toBeNull();
    await waitFor(() => expect(sessionStorage.getItem(`${DRAFT_PREFIX}${M}:${R1}`)).toBeNull());
  });

  it("borrador corrupto, manipulado o de otra versión: no se ofrece y se limpia en silencio", async () => {
    for (const bad of ["{roto", JSON.stringify({ v: 99, entries: [], warnings: [] }), JSON.stringify({ v: 1, warnings: [], entries: [{ uid: "u", name: "x", photo: "data:image/png;base64,AAAA" }] })]) {
      sessionStorage.setItem(`${DRAFT_PREFIX}${M}:${R1}`, bad);
      const view = mount();
      await screen.findByRole("heading", { level: 1, name: "Salón" });
      expect(screen.queryByRole("status", { name: "Propuesta sin guardar" })).toBeNull();
      expect(screen.queryByRole("alert")).toBeNull();
      await waitFor(() => expect(sessionStorage.getItem(`${DRAFT_PREFIX}${M}:${R1}`)).toBeNull());
      view.unmount();
      apps.splice(0).forEach((a) => a.session.dispose());
      loggedIn();
    }
  });

  it("almacenamiento que falla (cuota/bloqueado): la pantalla funciona igual, sin error visible", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("QuotaExceededError");
    });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("SecurityError");
    });
    mount();
    await analyze();
    expect(screen.getByRole("heading", { name: /Propuesta del análisis/ })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("A07: al perder la sesión se borran los borradores y la última habitación", async () => {
    const view = mount();
    await analyze();
    await waitFor(() => expect(draftKeys()).toHaveLength(1));
    await waitFor(() => expect(localStorage.getItem(`${LAST_ROOM_PREFIX}${M}`)).toBe(R1));
    act(() => view.app.session.endSession());
    await waitFor(() => expect(draftKeys()).toEqual([]));
    expect(localStorage.getItem(`${LAST_ROOM_PREFIX}${M}`)).toBeNull();
  });

  it("el aviso es role=status con texto y botones secundarios; sin violaciones axe", async () => {
    const first = mount();
    await analyze();
    await waitFor(() => expect(draftKeys()).toHaveLength(1));
    first.unmount();
    apps.splice(0).forEach((a) => a.session.dispose());
    loggedIn();
    const { container } = mount();
    const notice = await recover();
    expect(notice.textContent).toMatch(/propuesta/i);
    for (const b of within(notice).getAllByRole("button")) expect(b).toHaveClass("min-h-11");
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("Tabla de objetos → tarjetas en móvil (AC-20)", () => {
  it("la tabla se pliega por CSS en tarjetas (max-md) con todas las acciones, sin envoltorio con scroll horizontal", async () => {
    mount();
    const row = await screen.findByRole("row", { name: /Silla de comedor/ });
    expect(row.className).toContain("max-md:block");
    const table = row.closest("table") as HTMLElement;
    expect(table.className).not.toMatch(/(^|\s)min-w-\[40rem\]/); // el ancho mínimo solo desde md
    expect(table.className).toContain("md:table-fixed"); // 14h §5: anchos compartidos entre grupos (antes md:min-w-[40rem])
    expect(table.parentElement?.className ?? "").not.toContain("overflow-x-auto");
    for (const name of ["Editar Silla de comedor", "Borrar Silla de comedor"]) {
      expect(within(row).getByRole("button", { name })).toHaveClass("min-h-11");
    }
  });

  it("las celdas llevan su etiqueta (data-label) para leerse como tarjeta", async () => {
    mount();
    const row = await screen.findByRole("row", { name: /Silla de comedor/ });
    const labels = [...row.querySelectorAll("[data-label]")].map((c) => c.getAttribute("data-label"));
    expect(labels).toEqual(["Cantidad", "Volumen total", "Etiquetas", "Acciones"]);
  });
});
