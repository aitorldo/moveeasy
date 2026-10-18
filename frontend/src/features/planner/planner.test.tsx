import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import type { MoveProfile, Planner, PlannerItem } from "@/lib/api/types";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderMovePage, resetNav, router } from "@/test/helpers";
import { emptyProfile, server } from "@/test/server";
import { AssistantProvider } from "@/features/assistant/assistant-context";
import { AssistantWidget } from "@/features/assistant/assistant-widget";
import { PlannerPage } from "./planner-page";

const MOVE = "11111111-1111-4111-8111-111111111111";
const pad = (n: number) => String(n).padStart(2, "0");
const iso = (days: number) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

let n = 0;
const item = (over: Partial<PlannerItem> = {}): PlannerItem => ({
  id: `00000000-0000-0000-0000-${String(++n).padStart(12, "0")}`, template_id: `t${n}`, title: `Tarea ${n}`,
  description: `Descripción ${n}`, phase: "1_month", due_date: iso(20), status: "pending", priority: "normal",
  category: "logistica", is_custom: false, compressed: false, due_date_overridden: false, note: "",
  guide_topic: null, assistant_prompt: null, app_link: null, completed_at: null, sort_order: n * 10,
  urgency: "upcoming", ...over,
});

const MADRID = { ine_code: "28079", name: "Madrid", province_name: "Madrid", autonomous_community: "Comunidad de Madrid" };
const BCN = { ine_code: "08019", name: "Barcelona", province_name: "Barcelona", autonomous_community: "Cataluña" };

/** Datos compartidos (spec 13): solo la fecha por defecto; cada prueba añade lo que necesita */
const sharedProfile = (over: Partial<MoveProfile> = {}): MoveProfile => ({ ...emptyProfile(MOVE), move_date: iso(14), ...over });
/** Perfil completo: lo que el planificador ya NO debe volver a preguntar */
const fullProfile = (over: Partial<MoveProfile> = {}): MoveProfile =>
  sharedProfile({
    origin: { municipality: MADRID, floor: 3, elevator: "yes" },
    destination: { municipality: BCN, floor: 0, elevator: "no" },
    municipality_changed: true,
    ...over,
  });

interface Backend {
  profile: MoveProfile;
  planner: Planner | null;
  items: PlannerItem[];
  calls: { method: string; path: string; body?: unknown; query?: string }[];
}
let db: Backend;

function seed() {
  db.items = [
    item({ title: "Reserva la empresa", phase: "2_months", due_date: iso(-2), urgency: "overdue", compressed: true }),
    item({ title: "Comprar cajas", assistant_prompt: "¿Cuántas cajas necesito?", app_link: "box_estimate" }),
    item({ title: "Etiqueta cada caja", phase: "1_week", due_date: iso(5), urgency: "due_soon", app_link: "box_labels" }),
    item({ title: "Entregar llaves", phase: "d_day", due_date: iso(10), urgency: "upcoming" }),
    item({ title: "Empadronamiento", phase: "after", due_date: iso(30), urgency: "upcoming" }),
  ];
}
const planner = (over: Partial<Planner> = {}): Planner => ({
  move_id: "11111111-1111-4111-8111-111111111111", move_date: iso(14), version: 1, catalog_version: 1, created_at: "2026-10-01T10:00:00Z",
  updated_at: "2026-10-01T10:00:00Z",
  profile: { moving_mode: "unknown", housing_origin: "unknown", elevator_origin: "unknown", elevator_destination: "unknown", change_municipality: false, has_pets: false, has_school_children: false, needs_storage: false },
  ...over,
});

beforeEach(() => {
  resetNav();
  n = 0;
  db = { profile: sharedProfile(), planner: null, items: [], calls: [] };
  const log = (method: string, path: string, body?: unknown, query?: string) => db.calls.push({ method, path, body, query });
  const base = `${API}/moves/11111111-1111-4111-8111-111111111111`;
  server.use(
    http.get(`${base}/profile`, () => {
      log("GET", "profile");
      return HttpResponse.json(db.profile);
    }),
    http.get(base, () => HttpResponse.json({ id: "11111111-1111-4111-8111-111111111111", name: "Mi mudanza", move_date: iso(14), created_at: "x", updated_at: "x", rooms: [], total_volume_m3: "0", pending_review: 0 })),
    http.get(`${base}/planner`, () => {
      log("GET", "planner");
      return db.planner ? HttpResponse.json(db.planner) : HttpResponse.json(errorBody("PLANNER_NOT_FOUND"), { status: 404 });
    }),
    http.put(`${base}/planner`, async ({ request }) => {
      const body = (await request.json()) as { move_date: string; profile: Planner["profile"]; expected_version?: number };
      const dry = new URL(request.url).searchParams.get("dry_run") === "true";
      log("PUT", "planner", body, dry ? "dry_run" : "");
      if (db.planner && body.expected_version !== db.planner.version) return HttpResponse.json(errorBody("VERSION_CONFLICT"), { status: 409 });
      const summary = { created: 3, updated: 1, removed: 2, kept: 9 };
      if (!dry) {
        const created = !db.planner;
        db.planner = planner({ move_date: body.move_date, profile: body.profile, version: (db.planner?.version ?? 0) + 1 });
        if (created) seed();
        return HttpResponse.json({ planner: db.planner, summary, applied: true }, { status: created ? 201 : 200 });
      }
      return HttpResponse.json({ planner: db.planner ?? planner(), summary, applied: false });
    }),
    http.delete(`${base}/planner`, () => {
      log("DELETE", "planner");
      db.planner = null;
      db.items = [];
      return new HttpResponse(null, { status: 204 });
    }),
    http.get(`${base}/planner/items`, () => {
      log("GET", "items");
      return HttpResponse.json(db.items);
    }),
    http.patch(`${base}/planner/items/:id`, async ({ params, request }) => {
      const body = (await request.json()) as Partial<PlannerItem> & { reset_due_date?: boolean };
      log("PATCH", `items/${String(params.id)}`, body);
      const current = db.items.find((i) => i.id === params.id);
      if (!current) return HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 });
      if (body.note === "BOOM") return HttpResponse.json(errorBody("INTERNAL_ERROR"), { status: 500 });
      const updated: PlannerItem = {
        ...current,
        ...(body.status ? { status: body.status, completed_at: body.status === "done" ? "2026-10-08T10:00:00Z" : null, urgency: body.status === "pending" ? "upcoming" : null } : {}),
        ...(body.note !== undefined && body.note !== null ? { note: body.note } : {}),
        ...(body.due_date ? { due_date: body.due_date, due_date_overridden: true, compressed: false } : {}),
        ...(body.reset_due_date ? { due_date: iso(20), due_date_overridden: false } : {}),
      };
      db.items = db.items.map((i) => (i.id === updated.id ? updated : i));
      return HttpResponse.json(updated);
    }),
    http.post(`${base}/planner/items`, async ({ request }) => {
      const body = (await request.json()) as { title: string; due_date: string; note: string };
      log("POST", "items", body);
      const created = item({ title: body.title, due_date: body.due_date, note: body.note, is_custom: true, template_id: null, sort_order: 100000 });
      db.items.push(created);
      return HttpResponse.json(created, { status: 201 });
    }),
    http.delete(`${base}/planner/items/:id`, ({ params }) => {
      log("DELETE", `items/${String(params.id)}`);
      db.items = db.items.filter((i) => i.id !== params.id);
      return new HttpResponse(null, { status: 204 });
    }),
    http.post(`${base}/planner/regenerate`, () => {
      log("POST", "regenerate");
      if (db.planner) db.planner = { ...db.planner, version: db.planner.version + 1 };
      db.items.push(item({ title: "Protección para frágiles", phase: "1_month" }));
      return HttpResponse.json({ planner: db.planner, summary: { created: 1, updated: 0, removed: 0, kept: 5 }, applied: true });
    }),
  );
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

const view = () => renderMovePage(<PlannerPage moveId="11111111-1111-4111-8111-111111111111" />, MOVE);
/** Tareas con enlaces nuevos (spec 11): se añaden solo donde se prueban, sin alterar los recuentos. */
const budgetItems = (): PlannerItem[] => [
  item({ title: "Pide presupuestos", phase: "2_months", due_date: iso(-1), urgency: "overdue", app_link: "budget" }),
  item({ title: "Tarea de un servidor más nuevo", phase: "1_month", due_date: iso(21), app_link: "enlace_futuro" as PlannerItem["app_link"] }),
];
const ready = async (extra: PlannerItem[] = []) => {
  db.planner = db.planner ?? planner();
  seed();
  db.items.push(...extra);
  const utils = view();
  await screen.findByRole("heading", { level: 1, name: "Planificador de la mudanza" });
  await screen.findByText("Reserva la empresa");
  return utils;
};
// 14m: el color de «guardado» pasa del token crudo green-900 al token `ok`
const live = () => document.querySelector('p[role="status"].text-ok, p[role="status"].sr-only') as HTMLElement;
const callsTo = (method: string, path: string) => db.calls.filter((c) => c.method === method && c.path.startsWith(path));

describe("alta del planificador", () => {
  it("test_ca1_setup_form_is_labelled_and_creates_the_planner_with_the_date_of_the_move", async () => {
    view();
    const u = userEvent.setup();
    await screen.findByRole("button", { name: "Crear mi planificador" });
    // La fecha ya no se pregunta (spec 13 §7.3): se enseña en la tarjeta de datos de la mudanza
    expect(screen.queryByLabelText("Fecha de la mudanza")).toBeNull();
    expect(screen.getByRole("region", { name: "Datos de la mudanza" })).toHaveTextContent(String(new Date(iso(14) + "T00:00:00Z").getUTCFullYear()));
    for (const legend of ["¿Cómo te vas a mudar?", "La vivienda actual es…", "¿Hay ascensor en la vivienda actual?", "¿Hay ascensor en la vivienda nueva?", "Otros datos"]) {
      expect(screen.getByRole("group", { name: legend })).toBeInTheDocument();
    }
    await u.click(screen.getByRole("radio", { name: "Con una empresa de mudanza" }));
    await u.click(screen.getByRole("checkbox", { name: "Tengo mascotas" }));
    await u.click(screen.getByRole("button", { name: "Crear mi planificador" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Planificador de la mudanza" })).toBeInTheDocument();
    const put = callsTo("PUT", "planner")[0];
    expect(put?.body).toMatchObject({ move_date: iso(14), profile: { moving_mode: "company", has_pets: true, housing_origin: "unknown" } });
    expect(put?.body).not.toHaveProperty("expected_version");
    expect(await screen.findByText("Planificador creado con 3 tareas.")).toBeInTheDocument();
  });

  it("sin fecha en la mudanza no deja crear el planificador y enlaza a «Datos de la mudanza»", async () => {
    db.profile = sharedProfile({ move_date: null });
    view();
    expect(await screen.findByRole("heading", { name: "Falta la fecha de la mudanza" })).toBeInTheDocument();
    expect(screen.getByText("Indica la fecha de la mudanza para crear el planificador.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir a Datos de la mudanza" })).toHaveAttribute("href", `/moves/${MOVE}/details?next=%2Fmoves%2F${MOVE}%2Fplanner`);
    expect(screen.queryByRole("button", { name: "Crear mi planificador" })).toBeNull();
    expect(callsTo("PUT", "planner")).toHaveLength(0);
  });

  it("un error del servidor al crear se muestra sin texto crudo y se puede reintentar", async () => {
    server.use(http.put(`${API}/moves/11111111-1111-4111-8111-111111111111/planner`, () => HttpResponse.json(errorBody("INVALID_MOVE_DATE"), { status: 422 })));
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Crear mi planificador" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La fecha de mudanza debe estar entre hoy y los próximos dos años.");
    expect(screen.queryByText("texto crudo del servidor")).toBeNull();
  });
});

describe("sin preguntas duplicadas (spec 13 §7.3; AC §12-1)", () => {
  const legends = () => screen.queryAllByRole("group").map((g) => g.querySelector("legend")?.textContent);

  it("con el perfil completo y un escenario elegido solo pregunta lo propio y deriva el modo", async () => {
    db.profile = fullProfile({ chosen_scenario: "diy", effective_moving_mode: "self" });
    view();
    const u = userEvent.setup();
    await screen.findByRole("button", { name: "Crear mi planificador" });
    expect(legends()).toEqual(["La vivienda actual es…", "Otros datos"]);
    expect(screen.queryByRole("checkbox", { name: "Me cambio de municipio" })).toBeNull();
    const card = screen.getByRole("region", { name: "Datos de la mudanza" });
    expect(card).toHaveTextContent("Cómo te mudasPor tu cuenta");
    expect(card).toHaveTextContent("Cambio de municipioSí, cambias de municipio");
    expect(card).toHaveTextContent("Madrid (Madrid) · planta 3 · con ascensor");
    expect(within(card).getByRole("link", { name: "Editar datos" })).toHaveAttribute("href", `/moves/${MOVE}/details?next=%2Fmoves%2F${MOVE}%2Fplanner`);
    await u.click(screen.getByRole("checkbox", { name: "Hay niños en edad escolar" }));
    await u.click(screen.getByRole("button", { name: "Crear mi planificador" }));
    await screen.findByText("Planificador creado con 3 tareas.");
    expect(callsTo("PUT", "planner")[0]?.body).toEqual({
      move_date: iso(14),
      profile: {
        moving_mode: "self", housing_origin: "unknown", elevator_origin: "yes", elevator_destination: "no",
        change_municipality: true, has_pets: false, has_school_children: true, needs_storage: false,
      },
    });
  });

  it("un modo indicado en «Datos de la mudanza» sin escenario tampoco se vuelve a preguntar", async () => {
    db.profile = sharedProfile({ moving_mode: "company", effective_moving_mode: "company" });
    view();
    await screen.findByRole("button", { name: "Crear mi planificador" });
    expect(screen.queryByRole("group", { name: "¿Cómo te vas a mudar?" })).toBeNull();
    expect(screen.getByRole("region", { name: "Datos de la mudanza" })).toHaveTextContent("Cómo te mudasCon empresa");
  });

  it("si el perfil no tiene el dato, lo sigue preguntando (y mismo origen/destino sin cambio de municipio)", async () => {
    db.profile = fullProfile({
      destination: { municipality: MADRID, floor: 0, elevator: null },
      municipality_changed: false,
    });
    view();
    await screen.findByRole("button", { name: "Crear mi planificador" });
    expect(screen.queryByRole("group", { name: "¿Hay ascensor en la vivienda actual?" })).toBeNull();
    expect(screen.getByRole("group", { name: "¿Hay ascensor en la vivienda nueva?" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "¿Cómo te vas a mudar?" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Crear mi planificador" }));
    await screen.findByText("Planificador creado con 3 tareas.");
    expect(callsTo("PUT", "planner")[0]?.body).toMatchObject({ profile: { elevator_origin: "yes", change_municipality: false } });
  });

  it("el perfil se pide una sola vez al cargar la pantalla", async () => {
    view();
    await screen.findByRole("button", { name: "Crear mi planificador" });
    expect(callsTo("GET", "profile")).toHaveLength(1);
  });

  it("fallo al cargar el perfil: reintentar", async () => {
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111/profile`, () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 })));
    view();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se han podido cargar los datos de la mudanza");
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111/profile`, () => HttpResponse.json(db.profile)));
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("button", { name: "Crear mi planificador" })).toBeInTheDocument();
  });
});

describe("avisos de datos cambiados (spec 13 §7.4; AC §12-3)", () => {
  /** Planificador creado con estos datos; después cambia el perfil */
  const created = (over: Partial<Planner["profile"]> = {}) =>
    planner({
      profile: {
        moving_mode: "company", housing_origin: "rented", elevator_origin: "yes", elevator_destination: "no",
        change_municipality: true, has_pets: true, has_school_children: false, needs_storage: false, ...over,
      },
    });
  const notice = () => screen.queryByRole("status", { name: "Aviso de datos cambiados" });

  it("sin cambios no hay aviso, y un dato que el perfil no tiene no cuenta como cambio", async () => {
    db.profile = fullProfile({ chosen_scenario: "company_full", effective_moving_mode: "company" });
    db.planner = created();
    await ready();
    expect(notice()).toBeNull();
  });

  it("al cambiar la fecha avisa SIN regenerar nada; «Revisar y regenerar» enseña el efecto y solo aplica al confirmar", async () => {
    db.profile = fullProfile({ chosen_scenario: "company_full", effective_moving_mode: "company", move_date: iso(30) });
    db.planner = created();
    const u = userEvent.setup();
    await ready();
    const warning = await screen.findByRole("status", { name: "Aviso de datos cambiados" });
    expect(warning).toHaveTextContent("Los datos de la mudanza han cambiado desde que creaste el planificador");
    expect(warning).toHaveTextContent("Ha cambiado: la fecha.");
    // la cabecera no llama «fecha de la mudanza» a la antigua mientras el perfil tenga otra
    expect(screen.getByText(/Fecha con la que se calcularon las tareas/)).toHaveTextContent(String(new Date(iso(14) + "T00:00:00Z").getUTCDate()));
    expect(callsTo("PUT", "planner")).toHaveLength(0); // nunca se regenera solo
    expect(callsTo("POST", "regenerate")).toHaveLength(0);

    await u.click(within(warning).getByRole("button", { name: "Revisar y regenerar" }));
    const dialog = await screen.findByRole("dialog", { name: "Confirmar los cambios" });
    expect(dialog).toHaveTextContent("Se añadirán 3 tareas");
    const dry = callsTo("PUT", "planner");
    expect(dry).toHaveLength(1);
    expect(dry[0]?.query).toBe("dry_run");
    expect(dry[0]?.body).toEqual({
      move_date: iso(30),
      profile: {
        moving_mode: "company", housing_origin: "rented", elevator_origin: "yes", elevator_destination: "no",
        change_municipality: true, has_pets: true, has_school_children: false, needs_storage: false,
      },
      expected_version: 1,
    });
    expect(db.planner?.move_date).toBe(iso(14)); // todavía sin tocar

    await u.click(within(dialog).getByRole("button", { name: "Aplicar cambios" }));
    await waitFor(() => expect(db.planner?.move_date).toBe(iso(30)));
    expect(callsTo("PUT", "planner")[1]?.query).toBe("");
    await waitFor(() => expect(notice()).toBeNull()); // ya coincide: el aviso desaparece
  });

  it("cancelar la revisión no cambia nada y el aviso sigue ahí", async () => {
    db.profile = fullProfile({ chosen_scenario: "diy", effective_moving_mode: "self" });
    db.planner = created();
    const u = userEvent.setup();
    await ready();
    const warning = await screen.findByRole("status", { name: "Aviso de datos cambiados" });
    expect(warning).toHaveTextContent("cómo te mudas");
    await u.click(within(warning).getByRole("button", { name: "Revisar y regenerar" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(callsTo("PUT", "planner")).toHaveLength(1); // solo la vista previa
    expect(db.planner?.version).toBe(1);
    expect(notice()).not.toBeNull();
  });

  it("detecta ascensores y cambio de municipio, y la tarjeta enseña los datos nuevos", async () => {
    db.profile = fullProfile({
      origin: { municipality: MADRID, floor: 3, elevator: "no" },
      destination: { municipality: MADRID, floor: 0, elevator: "no" },
      municipality_changed: false,
      effective_moving_mode: "company",
      moving_mode: "company",
    });
    db.planner = created();
    await ready();
    const warning = await screen.findByRole("status", { name: "Aviso de datos cambiados" });
    expect(warning).toHaveTextContent("los ascensores, el cambio de municipio");
    expect(screen.getByRole("region", { name: "Datos de la mudanza" })).toHaveTextContent("No, es el mismo municipio");
  });

  it("un conflicto de versión al revisar recarga y avisa (otra pestaña se adelantó)", async () => {
    db.profile = fullProfile({ move_date: iso(30), chosen_scenario: "company_full", effective_moving_mode: "company" });
    db.planner = created();
    const u = userEvent.setup();
    await ready();
    db.planner = { ...(db.planner as Planner), version: 9 };
    await u.click(within(await screen.findByRole("status", { name: "Aviso de datos cambiados" })).getByRole("button", { name: "Revisar y regenerar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("ha cambiado en otra pestaña o dispositivo");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("sin violaciones graves de accesibilidad (axe) con la tarjeta y el aviso", async () => {
    db.profile = fullProfile({ chosen_scenario: "diy", effective_moving_mode: "self" });
    db.planner = created();
    const { container } = await ready();
    await screen.findByRole("status", { name: "Aviso de datos cambiados" });
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("lista por fases, progreso y accesibilidad", () => {
  it("test_ca11_phases_are_real_headings_and_tasks_are_native_checkboxes_with_labels", async () => {
    await ready();
    for (const name of ["Vencidas (1)", "1 mes antes", "1 semana antes", "Día de la mudanza", "Después de la mudanza"]) {
      expect(screen.getByRole("heading", { level: 2, name: new RegExp(name.replace("(", "\\(").replace(")", "\\)")) })).toBeInTheDocument();
    }
    const box = screen.getByRole("checkbox", { name: "Comprar cajas" });
    expect(box).toHaveAttribute("type", "checkbox");
    expect(box).not.toBeChecked();
    expect(screen.getAllByRole("checkbox")).toHaveLength(5);
  });

  it("test_ca11_progress_bar_exposes_value_and_equivalent_text", async () => {
    await ready();
    const bar = screen.getByRole("progressbar", { name: "Progreso del planificador" });
    expect(bar).toHaveAttribute("aria-valuemin", "0");
    expect(bar).toHaveAttribute("aria-valuemax", "100");
    expect(bar).toHaveAttribute("aria-valuenow", "0");
    expect(bar).toHaveAttribute("aria-valuetext", "0 de 5 tareas completadas (0 %)");
    expect(screen.getByText("0 de 5 tareas completadas (0 %)")).toBeInTheDocument();
    expect(screen.getByText(/· 1 vencidas/)).toBeInTheDocument();
  });

  it("test_ca5_checking_a_task_saves_it_and_announces_it_in_a_polite_live_region_without_moving_focus", async () => {
    await ready();
    const u = userEvent.setup();
    const box = screen.getByRole("checkbox", { name: "Comprar cajas" });
    await u.click(box);
    await waitFor(() => expect(box).toBeChecked());
    expect(callsTo("PATCH", "items/")[0]?.body).toEqual({ status: "done" });
    expect(live()).toHaveAttribute("aria-live", "polite");
    expect(live()).toHaveTextContent("Tarea completada. 1 de 5");
    expect(box).toHaveFocus();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "20");
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuetext", "1 de 5 tareas completadas (20 %)");
    await u.click(box);
    await waitFor(() => expect(box).not.toBeChecked());
    expect(live()).toHaveTextContent("Tarea marcada como pendiente. 0 de 5");
  });

  it("test_ca11_the_checkbox_is_operable_with_the_keyboard", async () => {
    await ready();
    const u = userEvent.setup();
    const box = screen.getByRole("checkbox", { name: "Comprar cajas" });
    box.focus();
    await u.keyboard(" ");
    await waitFor(() => expect(box).toBeChecked());
  });

  it("test_ca11_urgency_and_short_notice_are_text_plus_icon_never_only_colour", async () => {
    await ready();
    const overdue = screen.getByRole("region", { name: /Vencidas/ });
    expect(within(overdue).getByText("Vencida")).toBeInTheDocument();
    expect(within(overdue).getByText("Ajustada por poco margen")).toBeInTheDocument();
    // 14k: el glifo «⚠» pasa a un icono SVG decorativo junto al texto (el texto de la urgencia no cambia)
    expect(overdue.querySelector('svg[aria-hidden="true"]')).not.toBeNull(); // el icono se oculta al lector
    const soon = screen.getByRole("checkbox", { name: "Etiqueta cada caja" }).closest("li") as HTMLElement;
    expect(within(soon).getByText("Vence pronto")).toBeInTheDocument();
    const upcoming = screen.getByRole("checkbox", { name: "Entregar llaves" }).closest("li") as HTMLElement;
    expect(within(upcoming).getByText("Próxima")).toBeInTheDocument();
  });

  it("done and skipped tasks say so with words", async () => {
    await ready();
    const u = userEvent.setup();
    const rowOf = (name: string) => screen.getByRole("checkbox", { name }).closest("li") as HTMLElement;
    await u.click(screen.getByRole("checkbox", { name: "Comprar cajas" }));
    await u.click(screen.getByRole("button", { name: "Omitir: Etiqueta cada caja" }));
    expect(await within(rowOf("Comprar cajas")).findByText("Hecha")).toBeInTheDocument();
    expect(await within(rowOf("Etiqueta cada caja")).findByText("Omitida")).toBeInTheDocument();
    expect(live()).toHaveTextContent("Tarea omitida. 1 de 4");
    await u.click(screen.getByRole("button", { name: "Recuperar tarea" }));
    await waitFor(() => expect(within(rowOf("Etiqueta cada caja")).queryByText("Omitida")).toBeNull());
  });

  it("test_ca10_task_text_from_the_catalog_or_the_user_is_rendered_as_text_never_html", async () => {
    db.planner = planner();
    seed();
    db.items.push(item({ title: '<img src=x onerror="alert(1)"> <b>hola</b>', note: "<script>alert(1)</script>", is_custom: true, template_id: null }));
    const { container } = view();
    expect(await screen.findByText('<img src=x onerror="alert(1)"> <b>hola</b>')).toBeInTheDocument();
    expect(screen.getByText("Nota: <script>alert(1)</script>")).toBeInTheDocument();
    expect(container.querySelector("img, script, b")).toBeNull();
  });

  it("test_ca11_no_serious_axe_violations_in_setup_and_checklist", async () => {
    const setup = view();
    await screen.findByRole("button", { name: "Crear mi planificador" });
    expect(await seriousViolations(setup.container)).toEqual([]);
    setup.unmount();
    const { container } = await ready();
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("filtros", () => {
  it("filtran por fase, estado y urgencia y cuentan lo que se muestra", async () => {
    await ready();
    const u = userEvent.setup();
    expect(screen.getByText("Mostrando 5 de 5 tareas.")).toBeInTheDocument();
    await u.selectOptions(screen.getByLabelText("Fase"), "1_week");
    expect(screen.getByText("Mostrando 1 de 5 tareas.")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: "Comprar cajas" })).toBeNull();
    await u.selectOptions(screen.getByLabelText("Estado"), "done");
    expect(screen.getByText("Ninguna tarea coincide con el filtro.")).toBeInTheDocument();
    await u.selectOptions(screen.getByLabelText("Fase"), "all");
    await u.selectOptions(screen.getByLabelText("Estado"), "all");
    await u.selectOptions(screen.getByLabelText("Urgencia"), "overdue");
    expect(screen.getByText("Mostrando 1 de 5 tareas.")).toBeInTheDocument();
  });
});

describe("editar una tarea", () => {
  it("guarda la nota con su contador y muestra un fallo en la propia fila", async () => {
    await ready();
    const u = userEvent.setup();
    const row = screen.getByRole("checkbox", { name: "Comprar cajas" }).closest("li") as HTMLElement;
    await u.click(within(row).getByText("Nota y fecha"));
    const note = within(row).getByLabelText("Nota");
    await u.type(note, "Pedir a Marta");
    expect(within(row).getByText("13 de 280 caracteres")).toBeInTheDocument();
    await u.click(within(row).getByRole("button", { name: "Guardar nota" }));
    expect(await within(row).findByText("Nota: Pedir a Marta")).toBeInTheDocument();
    expect(live()).toHaveTextContent("Nota guardada.");
    await u.clear(note);
    await u.type(note, "BOOM");
    await u.click(within(row).getByRole("button", { name: "Guardar nota" }));
    expect(await within(row).findByRole("alert")).toHaveTextContent("Error interno del servidor");
  });

  it("test_ca5_rescheduling_validates_locally_then_marks_the_task_and_can_be_reset", async () => {
    await ready();
    const u = userEvent.setup();
    const row = screen.getByRole("checkbox", { name: "Comprar cajas" }).closest("li") as HTMLElement;
    await u.click(within(row).getByText("Nota y fecha"));
    const date = within(row).getByLabelText("Fecha límite");
    await u.clear(date);
    await u.type(date, iso(-5));
    await u.click(within(row).getByRole("button", { name: "Cambiar fecha" }));
    expect(within(row).getByText("La fecha no puede ser anterior a hoy.")).toBeInTheDocument();
    expect(date).toHaveAttribute("aria-invalid", "true");
    expect(callsTo("PATCH", "items/")).toHaveLength(0);
    await u.clear(date);
    await u.type(date, iso(8));
    await u.click(within(row).getByRole("button", { name: "Cambiar fecha" }));
    expect(await within(row).findByText("Reprogramada")).toBeInTheDocument();
    expect(callsTo("PATCH", "items/")[0]?.body).toEqual({ due_date: iso(8) });
    await u.click(within(row).getByRole("button", { name: "Restablecer fecha" }));
    await waitFor(() => expect(within(row).queryByText("Reprogramada")).toBeNull());
    expect(callsTo("PATCH", "items/")[1]?.body).toEqual({ reset_due_date: true });
  });

  it("tarea con enlace a la app y con pregunta para el asistente", async () => {
    await ready();
    const links = screen.getAllByRole("link", { name: "Estimar cajas" });
    expect(links[0]).toHaveAttribute("href", "/moves/11111111-1111-4111-8111-111111111111/packing");
    expect(screen.getByRole("link", { name: "Abrir etiquetas de cajas" })).toHaveAttribute("href", "/moves/11111111-1111-4111-8111-111111111111/packing");
  });

  it("AC-15: las tareas con app_link «budget» llevan a la pantalla del presupuesto", async () => {
    await ready(budgetItems());
    expect(screen.getByRole("link", { name: "Ver presupuesto" })).toHaveAttribute("href", "/moves/11111111-1111-4111-8111-111111111111/budget");
  });

  it("AC-15: un app_link desconocido no da enlace y no rompe la lista", async () => {
    await ready(budgetItems());
    const row = screen.getByText("Tarea de un servidor más nuevo").closest("li") as HTMLElement;
    expect(within(row).queryByRole("link")).toBeNull();
    expect(screen.getByText("Pide presupuestos")).toBeInTheDocument();
  });
});

describe("tareas propias", () => {
  it("test_ca6_adds_validates_and_deletes_a_custom_task", async () => {
    await ready();
    const u = userEvent.setup();
    await u.click(screen.getByRole("button", { name: "Añadir tarea" }));
    const title = screen.getByLabelText("Título de la tarea");
    expect(title).toHaveFocus();
    expect(screen.getByText("Escribe el título de la tarea.")).toBeInTheDocument();
    expect(callsTo("POST", "items")).toHaveLength(0);
    await u.type(title, "  Llamar al casero  ");
    await u.click(screen.getByRole("button", { name: "Añadir tarea" }));
    expect(await screen.findByRole("checkbox", { name: "Llamar al casero" })).toBeInTheDocument();
    expect(callsTo("POST", "items")[0]?.body).toMatchObject({ title: "Llamar al casero", note: "" });
    expect(live()).toHaveTextContent("Tarea añadida.");
    expect(screen.getByLabelText("Título de la tarea")).toHaveValue("");
    await u.click(screen.getByRole("button", { name: "Borrar tarea propia: Llamar al casero" }));
    await waitFor(() => expect(screen.queryByRole("checkbox", { name: "Llamar al casero" })).toBeNull());
    expect(live()).toHaveTextContent("Tarea borrada.");
  });

  it("un límite del servidor (409) se explica en el formulario", async () => {
    await ready();
    server.use(http.post(`${API}/moves/11111111-1111-4111-8111-111111111111/planner/items`, () => HttpResponse.json(errorBody("LIMIT_REACHED"), { status: 409 })));
    const u = userEvent.setup();
    await u.type(screen.getByLabelText("Título de la tarea"), "Otra");
    await u.click(screen.getByRole("button", { name: "Añadir tarea" }));
    expect(await screen.findByText(/máximo de tareas del planificador/)).toBeInTheDocument();
  });
});

describe("cambiar los datos del planificador", () => {
  it("test_ca4_review_shows_a_dry_run_summary_in_a_dialog_and_only_then_applies", async () => {
    await ready();
    const u = userEvent.setup();
    await u.click(screen.getByRole("button", { name: "Cambiar datos del planificador" }));
    await u.click(screen.getByRole("checkbox", { name: "Tengo mascotas" }));
    await u.click(screen.getByRole("button", { name: "Revisar cambios" }));
    const dialog = await screen.findByRole("dialog", { name: "Confirmar los cambios" });
    expect(dialog).toHaveTextContent("Se añadirán 3 tareas, se quitarán 2 tareas pendientes, se actualizarán 1 fecha o texto de tareas pendientes.");
    const dry = callsTo("PUT", "planner")[0];
    expect(dry?.query).toBe("dry_run");
    expect(dry?.body).toMatchObject({ expected_version: 1, profile: { has_pets: true } });
    expect(callsTo("PUT", "planner")).toHaveLength(1); // todavía nada guardado
    await u.click(within(dialog).getByRole("button", { name: "Aplicar cambios" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const real = callsTo("PUT", "planner")[1];
    expect(real?.query).toBe("");
    expect(real?.body).toMatchObject({ expected_version: 1 });
    expect(await screen.findByText(/Planificador actualizado/)).toBeInTheDocument();
    expect(db.planner?.version).toBe(2);
  });

  it("cancelar el diálogo no guarda nada y devuelve el foco", async () => {
    await ready();
    const u = userEvent.setup();
    await u.click(screen.getByRole("button", { name: "Cambiar datos del planificador" }));
    await u.click(screen.getByRole("checkbox", { name: "Tengo mascotas" }));
    await u.click(screen.getByRole("button", { name: "Revisar cambios" }));
    const dialog = await screen.findByRole("dialog");
    await u.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(callsTo("PUT", "planner")).toHaveLength(1); // solo la vista previa
    expect(db.planner?.version).toBe(1);
  });

  it("test_ca9_a_version_conflict_closes_the_dialog_reloads_and_warns", async () => {
    await ready();
    const u = userEvent.setup();
    await u.click(screen.getByRole("button", { name: "Cambiar datos del planificador" }));
    await u.click(screen.getByRole("checkbox", { name: "Tengo mascotas" }));
    await u.click(screen.getByRole("button", { name: "Revisar cambios" }));
    const dialog = await screen.findByRole("dialog");
    db.planner = { ...(db.planner as Planner), version: 7 }; // otra pestaña guardó antes
    const getsBefore = callsTo("GET", "planner").length;
    await u.click(within(dialog).getByRole("button", { name: "Aplicar cambios" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("ha cambiado en otra pestaña o dispositivo");
    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => expect(callsTo("GET", "planner").length).toBeGreaterThan(getsBefore));
  });
});

describe("regenerar, borrar y límites", () => {
  it("regenerar añade tareas, lo anuncia y recarga la lista", async () => {
    await ready();
    await userEvent.click(screen.getByRole("button", { name: "Actualizar con mi plan de cajas" }));
    expect(await screen.findByText("Checklist actualizado: 1 añadidas, 0 actualizadas, 0 quitadas.")).toBeInTheDocument();
    expect(await screen.findByRole("checkbox", { name: "Protección para frágiles" })).toBeInTheDocument();
  });

  it("un 429 explica cuánto esperar", async () => {
    await ready();
    server.use(http.post(`${API}/moves/11111111-1111-4111-8111-111111111111/planner/regenerate`, () => HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429, headers: { "retry-after": "12" } })));
    await userEvent.click(screen.getByRole("button", { name: "Actualizar con mi plan de cajas" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Espera 12 segundos");
  });

  it("test_d9_deleting_the_planner_needs_confirmation_and_returns_to_the_setup", async () => {
    await ready();
    const u = userEvent.setup();
    await u.click(screen.getByRole("button", { name: "Eliminar planificador" }));
    const dialog = await screen.findByRole("dialog", { name: "Eliminar el planificador" });
    await u.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(callsTo("DELETE", "planner")).toHaveLength(0);
    await u.click(screen.getByRole("button", { name: "Eliminar planificador" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Eliminar" }));
    expect(await screen.findByRole("button", { name: "Crear mi planificador" })).toBeInTheDocument();
    expect(screen.getByText("Planificador eliminado.")).toBeInTheDocument();
  });
});

describe("estados", () => {
  it("una mudanza que no existe o es ajena: «Mudanza no encontrada» con enlace a la lista (AC-06)", async () => {
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111/planner`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    view();
    // AC-06 / R5.9 / CL9: se queda en la ruta con «Mudanza no encontrada» y un enlace a elegir otra
    expect(await screen.findByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver mis mudanzas" })).toHaveAttribute("href", "/moves");
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("un fallo de carga ofrece reintentar", async () => {
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111/planner`, () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 })));
    view();
    expect(await screen.findByRole("alert")).toHaveTextContent("El servicio no está disponible");
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111/planner`, () => HttpResponse.json(planner())));
    server.use(http.get(`${API}/moves/11111111-1111-4111-8111-111111111111/planner/items`, () => HttpResponse.json([item({ title: "Única tarea" })])));
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("checkbox", { name: "Única tarea" })).toBeInTheDocument();
  });

  it("mientras carga muestra un estado accesible", async () => {
    db.planner = planner();
    seed();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.get(`${API}/moves/11111111-1111-4111-8111-111111111111/planner`, async () => {
        await gate;
        return HttpResponse.json(db.planner);
      }),
    );
    view();
    expect(await screen.findByText("Cargando el planificador…")).toBeInTheDocument();
    release();
    expect(await screen.findByRole("heading", { level: 1, name: "Planificador de la mudanza" })).toBeInTheDocument();
  });
});

describe("integración con el chat (spec 09 §8)", () => {
  const withChat = () =>
    renderMovePage(
      <AssistantProvider>
        <PlannerPage moveId="11111111-1111-4111-8111-111111111111" />
        <AssistantWidget />
      </AssistantProvider>,
      MOVE,
    );

  it("test_ca11_ask_the_assistant_opens_the_chat_with_the_question_written_but_not_sent", async () => {
    let chatCalls = 0;
    server.use(http.post(`${API}/assistant/chat`, () => {
      chatCalls += 1;
      return new HttpResponse(null, { status: 500 });
    }));
    db.planner = planner();
    seed();
    withChat();
    const u = userEvent.setup();
    await screen.findByText("Reserva la empresa");
    await u.click(screen.getByRole("button", { name: "Preguntar al asistente sobre: Comprar cajas" }));
    const box = await screen.findByLabelText("Tu mensaje");
    expect(box).toHaveValue("¿Cuántas cajas necesito?");
    expect(box).toHaveFocus();
    expect(chatCalls).toBe(0); // no se envía solo
    expect(screen.getByRole("button", { name: "Enviar" })).toBeEnabled();
  });

  it("solo las tareas con pregunta ofrecen el botón", async () => {
    db.planner = planner();
    seed();
    withChat();
    await screen.findByText("Reserva la empresa");
    expect(screen.getAllByRole("button", { name: /^Preguntar al asistente sobre:/ })).toHaveLength(1);
  });

  it("sin proveedor del chat la pantalla funciona y no ofrece el botón", async () => {
    await ready();
    expect(screen.queryByRole("button", { name: /Preguntar al asistente/ })).toBeNull();
  });

  it("al enfocar una pregunta del cuestionario el chat sabe de qué campo se habla (por su leyenda)", async () => {
    withChat();
    const u = userEvent.setup();
    await screen.findByRole("button", { name: "Crear mi planificador" });
    await u.click(screen.getByRole("button", { name: "Abrir asistente" }));
    await u.click(screen.getByRole("radio", { name: "Con una empresa de mudanza" }));
    expect(await screen.findByText("¿Cómo te vas a mudar?", { selector: "strong" })).toBeInTheDocument();
    await u.click(screen.getByRole("checkbox", { name: "Tengo mascotas" }));
    expect(await screen.findByText("Tengo mascotas", { selector: "strong" })).toBeInTheDocument();
  });
});

describe("rediseño 14k: cabecera, progreso, tareas y columna lateral", () => {
  it("14k §3.1: las acciones de cabecera conservan sus textos con icono; ninguna queda inalcanzable", async () => {
    await ready();
    for (const name of ["Cambiar datos del planificador", "Actualizar con mi plan de cajas", "Eliminar planificador"]) {
      const button = screen.getByRole("button", { name });
      expect(button).toHaveClass("min-h-11");
      expect(button.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
    }
    expect(screen.getByRole("heading", { level: 1, name: "Planificador de la mudanza" })).toBeInTheDocument();
  });

  it("14k §3.3: el progreso es un <progress> nativo (rol y valores de siempre), sin style inline", async () => {
    const { container } = await ready();
    const bar = screen.getByRole("progressbar", { name: "Progreso del planificador" });
    expect(bar.tagName).toBe("PROGRESS");
    expect(bar).toHaveClass("planner-progress");
    expect(container.querySelector("[style]")).toBeNull();
    expect(screen.getByText(/^Progreso$/)).toBeInTheDocument();
  });

  it("14k §3.3: los filtros están dentro de la tarjeta de progreso y siguen siendo selects nativos de ≥ 44 px", async () => {
    await ready();
    const card = screen.getByRole("region", { name: "Progreso" });
    for (const label of ["Fase", "Estado", "Urgencia"]) {
      const select = within(card).getByLabelText(label);
      expect(select.tagName).toBe("SELECT");
      expect(select).toHaveClass("min-h-11");
    }
    expect(within(card).getByText("Mostrando 5 de 5 tareas.")).toBeInTheDocument();
  });

  it("14k §3.3: «Vencidas (N)» sigue agrupando las tareas vencidas, ahora en una tarjeta de aviso con icono", async () => {
    await ready();
    const overdue = screen.getByRole("region", { name: /Vencidas/ });
    expect(overdue).toHaveClass("border-warn", "bg-warn-soft");
    expect(within(overdue).getByRole("heading", { level: 2 }).querySelector('svg[aria-hidden="true"]')).not.toBeNull();
    expect(within(overdue).getAllByRole("checkbox")).toHaveLength(1);
  });

  it("14k §3.3: el control de hecha es el checkbox nativo con área de 44 px y el mismo nombre; tachada y con contraste al marcarla", async () => {
    await ready();
    const u = userEvent.setup();
    const box = screen.getByRole("checkbox", { name: "Comprar cajas" });
    expect(box.parentElement).toHaveClass("h-11", "w-11");
    expect(box.nextElementSibling?.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    await u.click(box);
    const label = await screen.findByText("Comprar cajas", { selector: "label" });
    await waitFor(() => expect(label).toHaveClass("line-through", "text-slate-600"));
  });

  it("14k §3.3: píldora de estado con texto — «Pendiente» solo sin urgencia, «Hecha» al marcar, urgencia con icono", async () => {
    await ready([item({ title: "Sin urgencia", phase: "1_month", urgency: null })]);
    const rowOf = (name: string) => screen.getByRole("checkbox", { name }).closest("li") as HTMLElement;
    expect(within(rowOf("Sin urgencia")).getByText("Pendiente")).toHaveClass("bg-slate-100");
    expect(within(rowOf("Comprar cajas")).queryByText("Pendiente")).toBeNull(); // tiene su urgencia «Próxima»
    expect(within(rowOf("Etiqueta cada caja")).queryByText("Pendiente")).toBeNull(); // tiene «Vence pronto»
    expect(within(rowOf("Etiqueta cada caja")).getByText("Vence pronto").querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    await userEvent.click(screen.getByRole("checkbox", { name: "Comprar cajas" }));
    expect(await within(rowOf("Comprar cajas")).findByText("Hecha")).toHaveClass("bg-ok-soft", "text-ok");
  });

  it("14k §4.3: las acciones de tarea siguen siendo botones visibles (sin menú) con sus nombres accesibles", async () => {
    const { container } = await ready();
    expect(container.querySelector('[aria-haspopup], [role="menu"]')).toBeNull();
    expect(screen.getByRole("button", { name: "Omitir: Etiqueta cada caja" })).toHaveClass("min-h-11");
  });

  it("14k §3.4: «Datos de la mudanza» va en la columna lateral con «Editar datos» y sin «Tus respuestas» inventada", async () => {
    const { container } = await ready();
    const aside = container.querySelector("aside") as HTMLElement;
    const card = within(aside).getByRole("region", { name: "Datos de la mudanza" });
    expect(within(card).getByRole("link", { name: "Editar datos" })).toHaveAttribute("href", `/moves/${MOVE}/details?next=%2Fmoves%2F${MOVE}%2Fplanner`);
    expect(within(aside).queryByText(/Tus respuestas/)).toBeNull();
  });

  it("14k: «Añadir una tarea propia» va en la columna lateral, bajo «Datos de la mudanza», con su formulario y el botón «Añadir tarea»", async () => {
    const { container } = await ready();
    const aside = container.querySelector("aside") as HTMLElement;
    const section = within(aside).getByRole("region", { name: "Añadir una tarea propia" });
    const regions = within(aside).getAllByRole("region").map((r) => r.getAttribute("aria-labelledby"));
    expect(regions).toHaveLength(2);
    expect(aside.querySelector("section:nth-of-type(2)")).toBe(section); // la segunda tarjeta, debajo de los datos de la mudanza
    expect(within(section).getByRole("form", { name: "Añadir tarea propia" })).toBeInTheDocument();
    expect(within(section).getByRole("button", { name: "Añadir tarea" }).parentElement?.className).toContain("min-h-11");
  });

  it("14k §4.1: primera vez con las mismas preguntas en una tarjeta con título, y los datos compartidos a un lado", async () => {
    view();
    const { container } = { container: document.body };
    await screen.findByRole("button", { name: "Crear mi planificador" });
    const card = screen.getByRole("region", { name: "Datos del planificador" });
    expect(within(card).getByRole("heading", { level: 2, name: "Datos del planificador" })).toBeInTheDocument();
    expect(within(card).getByRole("checkbox", { name: "Tengo mascotas" })).toHaveClass("h-5");
    expect(container.querySelector("aside")?.textContent).toContain("Datos de la mudanza");
  });

  it("14k: cada fase se pliega y se despliega con un botón (aria-expanded), el resto no cambia y todas entran desplegadas", async () => {
    await ready();
    const u = userEvent.setup();
    const toggle = screen.getByRole("button", { name: "1 mes antes" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("checkbox", { name: "Comprar cajas" })).toBeVisible();
    await u.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("checkbox", { name: "Comprar cajas" })).toBeNull(); // plegada: sus tareas salen del árbol accesible
    expect(screen.getByRole("button", { name: "1 semana antes" })).toHaveAttribute("aria-expanded", "true"); // las demás siguen abiertas
    expect(screen.getByRole("heading", { level: 2, name: "1 mes antes" })).toBeInTheDocument(); // el título sigue siendo un h2
    expect(document.getElementById(toggle.getAttribute("aria-controls") as string)).toHaveAttribute("hidden");
    await u.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findByRole("checkbox", { name: "Comprar cajas" })).toBeInTheDocument();
  });

  it("14k: el botón de plegar es de 44 px, tiene icono decorativo y el recuento de la fase va oculto al lector (ya está en el progreso)", async () => {
    await ready();
    const toggle = screen.getByRole("button", { name: "1 semana antes" });
    expect(toggle).toHaveClass("min-h-11");
    expect(toggle.querySelectorAll('svg[aria-hidden="true"]').length).toBeGreaterThanOrEqual(2);
    expect(within(toggle).getByText(/^\d+ de \d+$/)).toHaveAttribute("aria-hidden", "true");
  });

  it("14k: plegar una fase no cambia el progreso ni el recuento «Mostrando N de M tareas»", async () => {
    await ready();
    await userEvent.click(screen.getByRole("button", { name: "1 mes antes" }));
    expect(screen.getByText("Mostrando 5 de 5 tareas.")).toBeInTheDocument();
    expect(screen.getByText("0 de 5 tareas completadas (0 %)")).toBeInTheDocument();
  });
});
