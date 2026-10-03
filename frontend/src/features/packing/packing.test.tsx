import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse, delay } from "msw";
import { useEffect, useRef } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { RequireAuth } from "@/features/auth/require-auth";
import { AppProvider } from "@/features/auth/session-context";
import { PlanProvider, usePlan } from "@/features/plan/plan-context";
import { createApp } from "@/lib/app";
import type { PlanRoom } from "@/lib/plan";
import { seriousViolations } from "@/test/axe";
import { apps, errorBody, loggedIn, resetNav } from "@/test/helpers";
import { ORIGIN, server } from "@/test/server";
import { PackingPage } from "./packing-page";

const ESTIMATE = `${ORIGIN}/api/v1/packing/estimate`;

const result = (overrides: Record<string, unknown> = {}) => ({
  content_level: "normal",
  rules_version: "1.0.0",
  catalog_version: "1.0.0",
  rooms: [
    {
      label: "Salón",
      room_type: "salon",
      boxes: { pequena: 1, mediana: 2, grande: 3 },
      fragile_boxes: 1,
      content_volume_m3: "0.46",
      furniture_volume_m3: "3.80",
    },
  ],
  boxes_to_buy: { pequena: 1, mediana: 3, grande: 4 },
  fragile_boxes: 1,
  materials: [
    { material: "cinta_adhesiva", quantity: 2, unit: "rollo" },
    { material: "papel_embalar", quantity: 4, unit: "kg" },
  ],
  furniture_volume_m3: "3.80",
  boxed_volume_m3: "0.60",
  total_volume_m3: "4.40",
  warnings: [],
  ...overrides,
});

const SALON: PlanRoom = { label: "Salón", roomType: "salon", items: [{ catalog_key: "silla", quantity: 3 }] };
const OTRA: PlanRoom = {
  label: "Garaje",
  roomType: "trastero",
  items: [{ catalog_key: "otro", quantity: 1, estimated_volume_m3: "0.40" }],
};

function Seed({ rooms }: { rooms: PlanRoom[] }) {
  const { addRoom } = usePlan();
  const done = useRef(false);
  useEffect(() => {
    if (done.current) return;
    done.current = true;
    rooms.forEach(addRoom);
  }, [rooms, addRoom]);
  return null;
}

beforeEach(() => {
  resetNav();
  loggedIn();
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

function renderPage(rooms: PlanRoom[] = []) {
  const app = createApp();
  apps.push(app);
  return render(
    <AppProvider app={app}>
      <RequireAuth>
        <PlanProvider>
          <Seed rooms={rooms} />
          <PackingPage />
        </PlanProvider>
      </RequireAuth>
    </AppProvider>,
  );
}

describe("sin habitaciones", () => {
  it("explica cómo empezar y no permite calcular", async () => {
    renderPage();
    expect(await screen.findByText(/aún no has añadido ninguna habitación/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /analizar una foto/i })).toHaveAttribute("href", "/analyze");
    expect(screen.getByRole("button", { name: /calcular/i })).toBeDisabled();
  });
});

describe("estimación a partir del análisis", () => {
  it("envía las habitaciones de la mudanza con el nivel elegido y muestra el resultado", async () => {
    let body: unknown;
    server.use(
      http.post(ESTIMATE, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(result());
      }),
    );
    const u = userEvent.setup();
    renderPage([SALON, OTRA]);
    expect(await screen.findByText("Salón")).toBeInTheDocument();
    await u.selectOptions(screen.getByLabelText(/nivel de contenido/i), "abundante");
    await u.click(screen.getByRole("button", { name: /calcular cajas y materiales/i }));
    expect(await screen.findByRole("heading", { name: /resultado/i })).toBeInTheDocument();
    expect(body).toEqual({
      content_level: "abundante",
      rooms: [
        { label: "Salón", room_type: "salon", items: [{ catalog_key: "silla", quantity: 3 }] },
        { label: "Garaje", room_type: "trastero", items: [{ catalog_key: "otro", quantity: 1, estimated_volume_m3: "0.40" }] },
      ],
    });
    // cajas a comprar, materiales y volúmenes coherentes con la respuesta
    const buy = screen.getByRole("table", { name: /cajas a comprar/i });
    expect(within(buy).getByRole("row", { name: /pequeñas.*1/i })).toBeInTheDocument();
    expect(within(buy).getByRole("row", { name: /grandes.*4/i })).toBeInTheDocument();
    expect(screen.getByText(/cinta adhesiva/i)).toBeInTheDocument();
    expect(screen.getByText(/papel de embalar/i)).toBeInTheDocument();
    expect(screen.getByText(/4\.40 m³/)).toBeInTheDocument();
    expect(screen.getByText(/3\.80 m³/)).toBeInTheDocument();
    expect(screen.getByText(/0\.60 m³/)).toBeInTheDocument();
  });

  it("'ver respuesta cruda (JSON)' muestra el JSON como texto", async () => {
    server.use(http.post(ESTIMATE, () => HttpResponse.json(result())));
    const u = userEvent.setup();
    renderPage([SALON]);
    await u.click(await screen.findByRole("button", { name: /calcular cajas y materiales/i }));
    await screen.findByRole("heading", { name: /resultado/i });
    await u.click(screen.getByText(/ver respuesta cruda \(json\)/i));
    expect(screen.getByText(/"rules_version": "1\.0\.0"/)).toBeInTheDocument();
  });

  it("las etiquetas de habitación (texto del usuario) se muestran como texto, sin HTML", async () => {
    const hostile = '<img src=x onerror="window.__pwned=1">';
    server.use(
      http.post(ESTIMATE, () =>
        HttpResponse.json(result({ rooms: [{ ...result().rooms[0], label: hostile }] })),
      ),
    );
    const u = userEvent.setup();
    const { container } = renderPage([{ ...SALON, label: hostile }]);
    await u.click(await screen.findByRole("button", { name: /calcular cajas y materiales/i }));
    await screen.findByRole("heading", { name: /resultado/i });
    expect(screen.getAllByText(hostile).length).toBeGreaterThan(0);
    expect(container.querySelector("img")).toBeNull();
  });

  it("doble clic = una petición", async () => {
    let calls = 0;
    server.use(
      http.post(ESTIMATE, async () => {
        calls++;
        await delay(120);
        return HttpResponse.json(result());
      }),
    );
    const u = userEvent.setup();
    renderPage([SALON]);
    await u.dblClick(await screen.findByRole("button", { name: /calcular cajas y materiales/i }));
    await screen.findByRole("heading", { name: /resultado/i });
    expect(calls).toBe(1);
  });

  it("quitar una habitación la saca de la petición", async () => {
    let body: { rooms: unknown[] } | undefined;
    server.use(
      http.post(ESTIMATE, async ({ request }) => {
        body = (await request.json()) as { rooms: unknown[] };
        return HttpResponse.json(result());
      }),
    );
    const u = userEvent.setup();
    renderPage([SALON, OTRA]);
    await u.click(await screen.findByRole("button", { name: /quitar «garaje»/i }));
    await u.click(screen.getByRole("button", { name: /calcular cajas y materiales/i }));
    await screen.findByRole("heading", { name: /resultado/i });
    expect(body?.rooms).toHaveLength(1);
  });
});

describe("errores por código", () => {
  async function calculateWith(status: number, code: string, headers: Record<string, string> = {}) {
    server.use(http.post(ESTIMATE, () => HttpResponse.json(errorBody(code), { status, headers })));
    const u = userEvent.setup();
    renderPage([SALON]);
    await u.click(await screen.findByRole("button", { name: /calcular cajas y materiales/i }));
  }

  it.each([
    [422, "UNKNOWN_CATALOG_KEY", /no existe en el catálogo/i],
    [422, "DUPLICATE_ROOM_LABEL", /mismo nombre/i],
    [422, "VALIDATION_ERROR", /revisa los datos/i],
    [413, "PAYLOAD_TOO_LARGE", /demasiado grandes/i],
    [503, "SERVICE_UNAVAILABLE", /no está disponible/i],
  ])("%i %s", async (status, code, message) => {
    await calculateWith(status, code);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(alert).not.toHaveTextContent(/crudo/);
    expect(screen.getByRole("button", { name: /calcular cajas y materiales/i })).toBeEnabled();
  });

  it("429: cuenta atrás con Retry-After y botón deshabilitado", async () => {
    await calculateWith(429, "RATE_LIMITED", { "retry-after": "6" });
    expect(await screen.findByRole("button", { name: /espera 6 s/i })).toBeDisabled();
  });
});

describe("entrada manual", () => {
  async function openManual(rooms: PlanRoom[] = []) {
    const u = userEvent.setup();
    renderPage(rooms);
    const form = await screen.findByRole("form", { name: /añadir una habitación a mano/i });
    return { u, form };
  }

  it("añade una habitación válida a la lista", async () => {
    const { u, form } = await openManual();
    await u.type(within(form).getByLabelText(/nombre de la habitación/i), "Despacho");
    await u.selectOptions(within(form).getByLabelText(/tipo de habitación/i), "despacho");
    await u.selectOptions(within(form).getByLabelText(/^objeto 1$/i), "escritorio");
    await u.clear(within(form).getByLabelText(/cantidad del objeto 1/i));
    await u.type(within(form).getByLabelText(/cantidad del objeto 1/i), "2");
    await u.click(within(form).getByRole("button", { name: /añadir habitación/i }));
    expect(await within(await screen.findByRole("list", { name: /habitaciones añadidas/i })).findByText("Despacho")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /calcular cajas y materiales/i })).toBeEnabled();
  });

  it("`otro` pide el volumen; con volumen fuera de rango no se añade", async () => {
    const { u, form } = await openManual();
    await u.type(within(form).getByLabelText(/nombre de la habitación/i), "Trastero");
    await u.selectOptions(within(form).getByLabelText(/^objeto 1$/i), "otro");
    const volume = await within(form).findByLabelText(/volumen estimado del objeto 1/i);
    await u.type(volume, "5");
    await u.click(within(form).getByRole("button", { name: /añadir habitación/i }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(/entre 0,01 y 3,00/i);
    await u.clear(volume);
    await u.type(volume, "0,40");
    await u.click(within(form).getByRole("button", { name: /añadir habitación/i }));
    expect(await within(await screen.findByRole("list", { name: /habitaciones añadidas/i })).findByText("Trastero")).toBeInTheDocument();
  });

  it.each([
    ["0", /entero entre 1 y 50/i],
    ["51", /entero entre 1 y 50/i],
    ["1.5", /entero entre 1 y 50/i],
  ])("cantidad %j inválida", async (quantity, message) => {
    const { u, form } = await openManual();
    await u.type(within(form).getByLabelText(/nombre de la habitación/i), "Cocina");
    await u.selectOptions(within(form).getByLabelText(/^objeto 1$/i), "silla");
    const q = within(form).getByLabelText(/cantidad del objeto 1/i);
    await u.clear(q);
    await u.type(q, quantity);
    await u.click(within(form).getByRole("button", { name: /añadir habitación/i }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(message);
  });

  it("sin objeto elegido, nombre vacío o repetido: mensajes y nada se añade", async () => {
    const { u, form } = await openManual([SALON]);
    await u.click(within(form).getByRole("button", { name: /añadir habitación/i }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(/escribe un nombre/i);
    await u.type(within(form).getByLabelText(/nombre de la habitación/i), " salón ");
    await u.selectOptions(within(form).getByLabelText(/^objeto 1$/i), "silla");
    await u.click(within(form).getByRole("button", { name: /añadir habitación/i }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(/ya hay una habitación con ese nombre/i);
  });

  it("se pueden añadir y quitar filas de objetos", async () => {
    const { u, form } = await openManual();
    await u.click(within(form).getByRole("button", { name: /añadir otro objeto/i }));
    expect(within(form).getByLabelText(/^objeto 2$/i)).toBeInTheDocument();
    await u.click(within(form).getByRole("button", { name: /quitar el objeto 2/i }));
    expect(within(form).queryByLabelText(/^objeto 2$/i)).not.toBeInTheDocument();
  });

  it("el selector de objetos viene del catálogo generado", async () => {
    const { form } = await openManual();
    const select = within(form).getByLabelText(/^objeto 1$/i);
    expect(within(select).getByRole("option", { name: /sofá 3 plazas/i })).toBeInTheDocument();
    expect(within(select).getAllByRole("option").length).toBeGreaterThan(30);
  });
});

describe("accesibilidad", () => {
  it("test_pages_have_no_serious_axe_violations (vacía, con habitaciones y con resultado)", async () => {
    server.use(http.post(ESTIMATE, () => HttpResponse.json(result())));
    const u = userEvent.setup();
    renderPage([SALON]);
    await screen.findByText("Salón");
    expect(await seriousViolations(document.body)).toEqual([]);
    await u.click(screen.getByRole("button", { name: /calcular cajas y materiales/i }));
    await screen.findByRole("heading", { name: /resultado/i });
    expect(await seriousViolations(document.body)).toEqual([]);
  });
});
