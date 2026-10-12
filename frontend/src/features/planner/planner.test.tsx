import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import type { Planner, PlannerItem } from "@/lib/api/types";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { AssistantProvider } from "@/features/assistant/assistant-context";
import { AssistantWidget } from "@/features/assistant/assistant-widget";
import { PlannerPage } from "./planner-page";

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

interface Backend {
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
  move_id: "m1", move_date: iso(14), version: 1, catalog_version: 1, created_at: "2026-10-01T10:00:00Z",
  updated_at: "2026-10-01T10:00:00Z",
  profile: { moving_mode: "unknown", housing_origin: "unknown", elevator_origin: "unknown", elevator_destination: "unknown", change_municipality: false, has_pets: false, has_school_children: false, needs_storage: false },
  ...over,
});

beforeEach(() => {
  resetNav();
  n = 0;
  db = { planner: null, items: [], calls: [] };
  const log = (method: string, path: string, body?: unknown, query?: string) => db.calls.push({ method, path, body, query });
  const base = `${API}/moves/m1`;
  server.use(
    http.get(base, () => HttpResponse.json({ id: "m1", name: "Mi mudanza", move_date: iso(14), created_at: "x", updated_at: "x", rooms: [], total_volume_m3: "0", pending_review: 0 })),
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

const view = () => renderPrivate(<PlannerPage moveId="m1" />);
/** Tareas con enlaces nuevos (spec 11): se añaden solo donde se prueban, sin alterar los recuentos. */
const budgetItems = (): PlannerItem[] => [
  item({ title: "Pide presupuestos", phase: "2_months", due_date: iso(-1), urgency: "overdue", app_link: "budget" }),
  item({ title: "Tarea de un servidor más nuevo", phase: "1_month", due_date: iso(21), app_link: "enlace_futuro" as PlannerItem["app_link"] }),
];
const ready = async (extra: PlannerItem[] = []) => {
  db.planner = planner();
  seed();
  db.items.push(...extra);
  const utils = view();
  await screen.findByRole("heading", { level: 1, name: "Planificador de la mudanza" });
  await screen.findByText("Reserva la empresa");
  return utils;
};
const live = () => document.querySelector('p[role="status"].text-green-900, p[role="status"].sr-only') as HTMLElement;
const callsTo = (method: string, path: string) => db.calls.filter((c) => c.method === method && c.path.startsWith(path));

describe("alta del planificador", () => {
  it("test_ca1_setup_form_is_prefilled_labelled_and_creates_the_planner", async () => {
    view();
    const u = userEvent.setup();
    const date = await screen.findByLabelText("Fecha de la mudanza");
    expect(date).toHaveValue(iso(14)); // propone la fecha de la mudanza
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

  it("test_ca11_a_missing_or_out_of_range_date_shows_an_associated_error_and_focuses_the_field", async () => {
    server.use(http.get(`${API}/moves/m1`, () => HttpResponse.json({ id: "m1", name: "M", move_date: null, created_at: "x", updated_at: "x", rooms: [], total_volume_m3: "0", pending_review: 0 })));
    view();
    const u = userEvent.setup();
    const date = await screen.findByLabelText("Fecha de la mudanza");
    expect(date).toHaveValue("");
    await u.click(screen.getByRole("button", { name: "Crear mi planificador" }));
    expect(date).toHaveFocus();
    expect(date).toHaveAttribute("aria-invalid", "true");
    expect(date.getAttribute("aria-describedby")).toContain(screen.getByText("Indica la fecha de la mudanza.").id);
    await u.type(date, iso(-3));
    await u.click(screen.getByRole("button", { name: "Crear mi planificador" }));
    expect(screen.getByText("La fecha no puede ser anterior a hoy.")).toBeInTheDocument();
    expect(callsTo("PUT", "planner")).toHaveLength(0); // nada viaja al servidor
  });

  it("un error del servidor al crear se muestra sin texto crudo y se puede reintentar", async () => {
    server.use(http.put(`${API}/moves/m1/planner`, () => HttpResponse.json(errorBody("INVALID_MOVE_DATE"), { status: 422 })));
    view();
    await userEvent.click(await screen.findByRole("button", { name: "Crear mi planificador" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La fecha de mudanza debe estar entre hoy y los próximos dos años.");
    expect(screen.queryByText("texto crudo del servidor")).toBeNull();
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
    expect(overdue.textContent).toContain("⚠");
    expect(overdue.querySelector('[aria-hidden="true"]')).not.toBeNull(); // el icono se oculta al lector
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
    await screen.findByLabelText("Fecha de la mudanza");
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
    expect(links[0]).toHaveAttribute("href", "/moves/m1/packing");
    expect(screen.getByRole("link", { name: "Abrir etiquetas de cajas" })).toHaveAttribute("href", "/moves/m1/packing");
  });

  it("AC-15: las tareas con app_link «budget» llevan a la pantalla del presupuesto", async () => {
    await ready(budgetItems());
    expect(screen.getByRole("link", { name: "Ver presupuesto" })).toHaveAttribute("href", "/moves/m1/budget");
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
    server.use(http.post(`${API}/moves/m1/planner/items`, () => HttpResponse.json(errorBody("LIMIT_REACHED"), { status: 409 })));
    const u = userEvent.setup();
    await u.type(screen.getByLabelText("Título de la tarea"), "Otra");
    await u.click(screen.getByRole("button", { name: "Añadir tarea" }));
    expect(await screen.findByText(/máximo de tareas del planificador/)).toBeInTheDocument();
  });
});

describe("cambiar fecha o perfil", () => {
  it("test_ca4_review_shows_a_dry_run_summary_in_a_dialog_and_only_then_applies", async () => {
    await ready();
    const u = userEvent.setup();
    await u.click(screen.getByRole("button", { name: "Cambiar fecha o datos" }));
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
    await u.click(screen.getByRole("button", { name: "Cambiar fecha o datos" }));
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
    await u.click(screen.getByRole("button", { name: "Cambiar fecha o datos" }));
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
    server.use(http.post(`${API}/moves/m1/planner/regenerate`, () => HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429, headers: { "retry-after": "12" } })));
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
    server.use(http.get(`${API}/moves/m1`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    server.use(http.get(`${API}/moves/m1/planner`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })));
    view();
    // AC-06 / R5.9 / CL9: se queda en la ruta con «Mudanza no encontrada» y un enlace a elegir otra
    expect(await screen.findByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver mis mudanzas" })).toHaveAttribute("href", "/moves");
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("un fallo de carga ofrece reintentar", async () => {
    server.use(http.get(`${API}/moves/m1/planner`, () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 })));
    view();
    expect(await screen.findByRole("alert")).toHaveTextContent("El servicio no está disponible");
    server.use(http.get(`${API}/moves/m1/planner`, () => HttpResponse.json(planner())));
    server.use(http.get(`${API}/moves/m1/planner/items`, () => HttpResponse.json([item({ title: "Única tarea" })])));
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("checkbox", { name: "Única tarea" })).toBeInTheDocument();
  });

  it("mientras carga muestra un estado accesible", async () => {
    db.planner = planner();
    seed();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.get(`${API}/moves/m1/planner`, async () => {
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
    renderPrivate(
      <AssistantProvider>
        <PlannerPage moveId="m1" />
        <AssistantWidget />
      </AssistantProvider>,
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
    await screen.findByLabelText("Fecha de la mudanza");
    await u.click(screen.getByRole("button", { name: "Abrir asistente" }));
    await u.click(screen.getByRole("radio", { name: "Con una empresa de mudanza" }));
    expect(await screen.findByText("¿Cómo te vas a mudar?", { selector: "strong" })).toBeInTheDocument();
    await u.click(screen.getByRole("checkbox", { name: "Tengo mascotas" }));
    expect(await screen.findByText("Tengo mascotas", { selector: "strong" })).toBeInTheDocument();
  });
});
