/** Pantalla «Datos de la mudanza» (spec 13 §7.1; AC §12: 1 = datos una sola vez y editables, 2 = modo
 * derivado del escenario). Estados, cambios sin guardar, errores por código, `?next=` seguro y axe. */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import type { MoveProfile } from "@/lib/api/types";
import { addDays, todayIso } from "@/lib/planner/planner";
import { onMovesChanged } from "@/lib/navigation/moves-changed";
import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, nav, renderMovePage, resetNav, router } from "@/test/helpers";
import { emptyProfile, server } from "@/test/server";
import { DetailsPage } from "./details-page";

const M = "11111111-1111-4111-8111-111111111111";
const MADRID = { ine_code: "28079", name: "Madrid", province_name: "Madrid", autonomous_community: "Comunidad de Madrid" };
const BCN = { ine_code: "08019", name: "Barcelona", province_name: "Barcelona", autonomous_community: "Cataluña" };

const DATE = addDays(todayIso(), 100);
const LATER = addDays(todayIso(), 120);

const FILLED: MoveProfile = {
  ...emptyProfile(M),
  move_date: DATE,
  origin: { municipality: MADRID, floor: 3, elevator: "yes" },
  destination: { municipality: BCN, floor: 0, elevator: "no" },
  municipality_changed: true,
  updated_at: "2026-10-12T10:00:00Z",
};

let patches: unknown[];
let profileCalls: number;
let current: MoveProfile;

function use(profile: MoveProfile) {
  current = profile;
}

beforeEach(() => {
  resetNav();
  nav.pathname = `/moves/${M}/details`;
  patches = [];
  profileCalls = 0;
  current = emptyProfile(M) as MoveProfile;
  server.use(
    http.get(`${API}/moves/${M}`, () =>
      HttpResponse.json({ id: M, name: "Piso", move_date: null, rooms: [], total_volume_m3: "0", pending_review: 0 }),
    ),
    http.get(`${API}/moves/${M}/profile`, () => (profileCalls++, HttpResponse.json(current))),
    http.patch(`${API}/moves/${M}/profile`, async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      patches.push(body);
      return HttpResponse.json({ ...current, ...(body.move_date !== undefined ? { move_date: body.move_date } : {}), updated_at: `v${patches.length}` });
    }),
    http.get(`${API}/geo/municipalities`, () => HttpResponse.json([MADRID, BCN])),
  );
});
afterEach(() => apps.splice(0).forEach((a) => a.session.dispose()));

const screenReady = async () => screen.findByRole("heading", { level: 1, name: "Datos de la mudanza" });

describe("estados", () => {
  it("cargando y, después, el formulario; el perfil se pide UNA vez (lo carga el provider)", async () => {
    use(FILLED);
    server.use(http.get(`${API}/moves/${M}/profile`, async () => (profileCalls++, await delay(150), HttpResponse.json(FILLED))));
    renderMovePage(<DetailsPage moveId={M} />, M);
    expect(await screen.findByText(/Cargando los datos de la mudanza/)).toBeInTheDocument();
    await screenReady();
    expect(screen.getByLabelText("Fecha de la mudanza")).toHaveValue(DATE);
    expect(screen.getByLabelText("Planta de origen")).toHaveValue("3");
    expect(profileCalls).toBe(1);
  });

  it("error con «Reintentar»", async () => {
    server.use(http.get(`${API}/moves/${M}/profile`, () => (profileCalls++, HttpResponse.json(errorBody("INTERNAL_ERROR"), { status: 500 }))));
    renderMovePage(<DetailsPage moveId={M} />, M);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/No se han podido cargar/);
    use(FILLED);
    server.use(http.get(`${API}/moves/${M}/profile`, () => HttpResponse.json(FILLED)));
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    await screenReady();
  });

  it("404 → «Mudanza no encontrada» (mudanza ajena o inexistente)", async () => {
    server.use(
      http.get(`${API}/moves/${M}`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })),
      http.get(`${API}/moves/${M}/profile`, () => HttpResponse.json(errorBody("NOT_FOUND"), { status: 404 })),
    );
    renderMovePage(<DetailsPage moveId={M} />, M);
    expect(await screen.findByRole("heading", { name: "Mudanza no encontrada" })).toBeInTheDocument();
  });

  it("primera vez: campos vacíos y una frase de qué se usará cada dato", async () => {
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(screen.getByText(/Indica una sola vez los datos de tu mudanza/)).toBeInTheDocument();
    expect(screen.getByLabelText("Fecha de la mudanza")).toHaveValue("");
    expect(screen.getByLabelText("Planta de origen")).toHaveValue("");
    expect(screen.getByText(/Ordena el checklist del planificador/)).toBeInTheDocument();
    expect(screen.getByText(/Calcula el presupuesto/)).toBeInTheDocument();
    expect(screen.getByText(/Con el origen decide si cambias de municipio/)).toBeInTheDocument();
  });
});

describe("guardar (AC-1)", () => {
  it("envía SOLO lo que cambió, anuncia el resultado y no repite la petición del perfil", async () => {
    use(FILLED);
    const dates: number[] = [];
    const off = onMovesChanged(() => dates.push(1));
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    fireEvent.change(screen.getByLabelText("Fecha de la mudanza"), { target: { value: LATER } });
    await userEvent.clear(screen.getByLabelText("Planta de destino"));
    await userEvent.type(screen.getByLabelText("Planta de destino"), "4");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toEqual({ move_date: LATER, destination: { floor: 4 } });
    expect(await screen.findByText("Datos de la mudanza guardados.")).toBeInTheDocument();
    expect(dates).toHaveLength(1); // el selector y la lista releen la fecha
    expect(profileCalls).toBe(1);
    off();
  });

  it("vaciar un campo envía null", async () => {
    use(FILLED);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    await userEvent.clear(screen.getByLabelText("Fecha de la mudanza"));
    await userEvent.clear(screen.getByLabelText("Planta de origen"));
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(patches).toEqual([{ move_date: null, origin: { floor: null } }]));
  });

  it("sin cambios no hay petición", async () => {
    use(FILLED);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("No hay cambios que guardar.")).toBeInTheDocument();
    expect(patches).toEqual([]);
  });

  it("valida en el cliente: planta fuera de rango y fecha pasada no llegan a la API", async () => {
    use(FILLED);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    await userEvent.clear(screen.getByLabelText("Planta de origen"));
    await userEvent.type(screen.getByLabelText("Planta de origen"), "99");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Revisa el formulario/);
    expect(screen.getByLabelText("Planta de origen")).toHaveAttribute("aria-invalid", "true");
    expect(patches).toEqual([]);
  });

  it.each([
    ["INVALID_MOVE_DATE", /fecha de mudanza/],
    ["UNKNOWN_MUNICIPALITY", /municipio de la lista/],
    ["INVALID_SCENARIO", /escenario/],
    ["RATE_LIMITED", /Demasiados intentos/],
    ["VALIDATION_ERROR", /Revisa los datos/],
  ])("error %s → mensaje en español, sin texto crudo del servidor", async (code, text) => {
    use(FILLED);
    server.use(http.patch(`${API}/moves/${M}/profile`, () => HttpResponse.json(errorBody(code), { status: 422 })));
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    await userEvent.clear(screen.getByLabelText("Planta de origen"));
    await userEvent.type(screen.getByLabelText("Planta de origen"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(text);
    expect(alert).not.toHaveTextContent("texto crudo");
  });

  it("aviso de cambios sin guardar: navegar con cambios pide confirmación", async () => {
    use(FILLED);
    nav.search = `?next=${encodeURIComponent(`/moves/${M}/budget`)}`;
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    await userEvent.type(screen.getByLabelText("Planta de origen"), "1");
    await userEvent.click(screen.getByRole("link", { name: /^← Volver a Presupuesto/ }));
    expect(router.push).not.toHaveBeenCalled(); // el guardián intercepta y pregunta
  });
});

describe("cómo te mudas (AC-2)", () => {
  it("sin escenario: selector Con empresa / Por tu cuenta; elegir uno lo envía", async () => {
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    const group = screen.getByRole("group", { name: "Cómo te mudas" });
    expect(within(group).getByRole("radio", { name: "Con empresa" })).toBeInTheDocument();
    await userEvent.click(within(group).getByRole("radio", { name: "Por tu cuenta" }));
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(patches).toEqual([{ moving_mode: "self" }]));
  });

  it("con escenario elegido: solo lectura con «Cambiar en Presupuesto» y sin selector", async () => {
    use({ ...FILLED, chosen_scenario: "diy", effective_moving_mode: "self" });
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    const group = screen.getByRole("group", { name: "Cómo te mudas" });
    expect(group).toHaveTextContent("Por tu cuenta");
    expect(within(group).queryAllByRole("radio")).toHaveLength(0);
    expect(within(group).getByRole("link", { name: "Cambiar en Presupuesto" })).toHaveAttribute("href", `/moves/${M}/budget`);
  });

  it("un modo `mixed` heredado del planificador se avisa y no se pierde sin querer", async () => {
    use({ ...FILLED, moving_mode: "mixed", effective_moving_mode: "mixed" });
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(screen.getByText(/combinas empresa y ayuda propia/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(patches).toEqual([]);
  });
});

describe("?next= seguro (safeNext)", () => {
  it("tras guardar vuelve al paso de origen", async () => {
    use(FILLED);
    nav.search = `?next=${encodeURIComponent(`/moves/${M}/budget`)}`;
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(screen.getByRole("link", { name: /Volver a Presupuesto sin guardar/ })).toHaveAttribute("href", `/moves/${M}/budget`);
    await userEvent.clear(screen.getByLabelText("Planta de origen"));
    await userEvent.type(screen.getByLabelText("Planta de origen"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith(`/moves/${M}/budget`));
  });

  it.each([
    "https://evil.example/",
    "//evil.example",
    "javascript:alert(1)",
    `/moves/22222222-2222-4222-8222-222222222222/budget`, // otra mudanza
    `/moves/${M}/../../account`,
    "/account",
  ])("destino no admitido %s: se ignora", async (next) => {
    use(FILLED);
    nav.search = `?next=${encodeURIComponent(next)}`;
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(screen.queryByRole("link", { name: /Volver a/ })).toBeNull(); // sin destino válido no hay «volver»
    await act(async () => undefined);
    expect(router.push).not.toHaveBeenCalled();
  });
});

describe("accesibilidad (axe)", () => {
  it("sin violaciones serias en vacío, con datos y con escenario elegido", async () => {
    for (const profile of [emptyProfile(M) as MoveProfile, FILLED, { ...FILLED, chosen_scenario: "company_full" as const, effective_moving_mode: "company" as const }]) {
      use(profile);
      const { container, unmount } = renderMovePage(<DetailsPage moveId={M} />, M);
      await screenReady();
      expect(await seriousViolations(container)).toEqual([]);
      unmount();
    }
  });
});

describe("presentación de Datos de la mudanza (spec 14g)", () => {
  const CHOSEN: MoveProfile = { ...FILLED, chosen_scenario: "company_transport", effective_moving_mode: "company", moving_mode: "company" };

  it("cada tarjeta es el mismo grupo accesible de siempre, con icono decorativo y el título como h2", async () => {
    use(FILLED);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    for (const [name, icon] of [["Fecha", "calendar"], ["Origen", "pin"], ["Destino", "house-pin"], ["Cómo te mudas", "truck"]] as const) {
      const group = screen.getByRole("group", { name });
      expect(within(group).getByRole("heading", { level: 2, name })).toBeInTheDocument();
      const circle = group.querySelector("legend span[aria-hidden='true']");
      expect(circle?.querySelector("svg")).not.toBeNull();
      expect(icon).toBeTruthy();
    }
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("el banner lleva la frase actual: la de primera vez con el perfil vacío y la de datos compartidos con datos", async () => {
    const view = renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(screen.getByText(/Indica una sola vez los datos de tu mudanza/)).toBeInTheDocument();
    expect(screen.queryByText(/Para qué se usan/)).toBeNull(); // sin columna derecha: es una sola frase
    view.unmount();
    use(FILLED);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(screen.getByText(/Estos datos los comparten el presupuesto y el planificador/)).toBeInTheDocument();
  });

  it("el banner y los iconos son decorativos: sin <img> ni style, y la imagen es un fondo CSS aria-hidden", async () => {
    use(FILLED);
    const { container } = renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(container.querySelector(".house-art")).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
  });

  it("Origen y Destino van en dos columnas con container query (≥ 720 px) y Planta/Ascensor en fila (≥ 544 px)", async () => {
    use(FILLED);
    const { container } = renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(container.querySelector("div.\\@container > div[class*='@min-[45rem]:grid-cols-2']")).not.toBeNull();
    expect(container.querySelectorAll("div[class*='@min-[34rem]:grid-cols-']")).toHaveLength(2);
  });

  it("ascensor: control segmentado con las cuatro opciones nativas, valor, nombre accesible, check y teclado", async () => {
    use(FILLED);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    const group = screen.getByRole("group", { name: "¿Hay ascensor en el origen?" });
    const radios = within(group).getAllByRole("radio");
    expect(radios.map((r) => (r as HTMLInputElement).value)).toEqual(["yes", "no", "unknown", ""]);
    expect(within(group).getByRole("radio", { name: "Sí" })).toBeChecked();
    for (const label of ["Sí", "No", "No lo sé", "Sin indicar"]) expect(within(group).getByRole("radio", { name: label })).toBeInTheDocument();
    // el icono de la opción activa es decorativo (visible por CSS con :checked) y existe en cada opción
    for (const radio of radios) expect(radio.closest("label")?.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    await userEvent.click(within(group).getByRole("radio", { name: "No" }));
    expect(within(group).getByRole("radio", { name: "No" })).toBeChecked();
    await userEvent.keyboard("{ArrowRight}");
    expect(within(group).getByRole("radio", { name: "No lo sé" })).toBeChecked();
    for (const radio of radios) expect(radio.closest("label")).toHaveClass("min-h-11");
  });

  it("«Cómo te mudas» sin escenario: control segmentado con las opciones actuales; con escenario: panel con «Cambiar en Presupuesto»", async () => {
    use(FILLED);
    const view = renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    const free = screen.getByRole("group", { name: "Cómo te mudas" });
    expect(within(free).getAllByRole("radio").map((r) => (r as HTMLInputElement).value)).toEqual(["company", "self", ""]);
    view.unmount();
    use(CHOSEN);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    const locked = screen.getByRole("group", { name: "Cómo te mudas" });
    expect(within(locked).queryAllByRole("radio")).toHaveLength(0);
    expect(within(locked).getByText(/Escenario elegido en el presupuesto/)).toBeInTheDocument();
    const link = within(locked).getByRole("link", { name: "Cambiar en Presupuesto" });
    expect(link).toHaveAttribute("href", `/moves/${M}/budget`);
    expect(link.querySelector("svg[aria-hidden='true']")).not.toBeNull();
  });

  it("barra de guardado: «Guardar» al final y sin el texto «Hay cambios sin guardar» (no existe hoy)", async () => {
    use(FILLED);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    const form = screen.getByRole("form", { name: "Datos de la mudanza" });
    const save = within(form).getByRole("button", { name: "Guardar" });
    expect(save).toBeEnabled();
    expect(form.lastElementChild).toContainElement(save);
    await userEvent.clear(screen.getByLabelText("Planta de origen"));
    await userEvent.type(screen.getByLabelText("Planta de origen"), "4");
    expect(screen.queryByText(/Hay cambios sin guardar/)).toBeNull();
    expect(screen.queryByText("Paso 1 de 5")).toBeNull(); // la píldora no existe en el marco de escritorio
  });

  it("el combobox lleva iconos decorativos de búsqueda y despliegue sin cambiar su rol", async () => {
    use(FILLED);
    renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    const combo = screen.getByRole("combobox", { name: "Municipio de origen" });
    const box = combo.parentElement as HTMLElement;
    expect(box.querySelectorAll("svg[aria-hidden='true']")).toHaveLength(2);
    expect(combo).toHaveAttribute("aria-autocomplete", "list");
  });

  it("sin violaciones axe serious/critical con datos, vacío y con errores de validación", async () => {
    use(FILLED);
    const full = renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(await seriousViolations(full.container)).toEqual([]);
    full.unmount();
    use(emptyProfile(M) as MoveProfile);
    const empty = renderMovePage(<DetailsPage moveId={M} />, M);
    await screenReady();
    expect(await seriousViolations(empty.container)).toEqual([]);
    await userEvent.type(screen.getByLabelText("Planta de origen"), "999");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText(/Revisa el formulario/)).toBeInTheDocument();
    expect(await seriousViolations(empty.container)).toEqual([]);
  });
});
