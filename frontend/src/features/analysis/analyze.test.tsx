import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse, delay } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProfileProvider } from "@/features/account/profile-context";
import { RequireAuth } from "@/features/auth/require-auth";
import { AppProvider } from "@/features/auth/session-context";
import { PlanProvider, usePlan } from "@/features/plan/plan-context";
import { createApp } from "@/lib/app";
import { seriousViolations } from "@/test/axe";
import { apps, errorBody, loggedIn, resetNav, TOKEN } from "@/test/helpers";
import { ORIGIN, server } from "@/test/server";
import { AnalyzePage } from "./analyze-page";

const ME = `${ORIGIN}/api/v1/users/me`;
const ANALYZE = `${ORIGIN}/api/v1/rooms/analyze`;

const profile = (used = 3, limit = 20) => ({
  id: "u1",
  email: "ana@example.com",
  created_at: "2026-10-01T10:00:00Z",
  analysis_quota: { limit, used, resets_at: "2026-10-04T00:00:00Z" },
});

const analysis = (names: string[] = ["Sofá 3 plazas", "Silla"]) => ({
  room_type: "salon",
  catalog_version: "1.0.0",
  total_volume_m3: "2.80",
  warnings: [],
  items: names.map((name, i) => ({
    catalog_key: i === 0 ? "sofa_3_plazas" : "silla",
    name,
    quantity: i + 1,
    unit_volume_m3: "2.00",
    total_volume_m3: "2.00",
    confidence: 0.92,
    confidence_level: "alta",
    is_estimated: false,
    fragile: i === 0,
  })),
});

const jpeg = (name = "salon.jpg", size = 2048, type = "image/jpeg") => {
  const f = new File([new Uint8Array(8)], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
};

function PlanProbe() {
  const { rooms } = usePlan();
  return <p data-testid="plan">{rooms.map((r) => `${r.label}:${r.items.length}`).join("|")}</p>;
}

beforeEach(() => {
  resetNav();
  loggedIn();
  server.use(http.get(ME, () => HttpResponse.json(profile())));
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

function renderPage() {
  const app = createApp();
  apps.push(app);
  const utils = render(
    <AppProvider app={app}>
      <RequireAuth>
        <ProfileProvider>
          <PlanProvider>
            <AnalyzePage />
            <PlanProbe />
          </PlanProvider>
        </ProfileProvider>
      </RequireAuth>
    </AppProvider>,
  );
  return { app, ...utils };
}

const user = () => userEvent.setup({ applyAccept: false });

async function choose(u: ReturnType<typeof user>, file: File, room = "salon") {
  const input = await screen.findByLabelText(/foto de la habitación/i);
  await u.selectOptions(screen.getByLabelText(/tipo de habitación/i), room);
  await u.upload(input, file);
}

describe("formulario", () => {
  it("botones etiquetados, una sola foto y solo formatos permitidos en el selector (CA-2, CA-5)", async () => {
    renderPage();
    const input = await screen.findByLabelText(/foto de la habitación/i);
    expect(input).toHaveAttribute("accept", "image/jpeg,image/png,image/webp");
    expect(input).not.toHaveAttribute("multiple");
    // En escritorio (puntero no táctil) no se ofrece «Hacer foto»
    expect(screen.queryByRole("button", { name: /hacer foto/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /elegir archivo/i })).toBeInTheDocument();
    expect(screen.getByText(/se analiza una foto cada vez y la foto no se guarda/i)).toBeInTheDocument();
    const select = screen.getByLabelText(/tipo de habitación/i);
    expect(within(select).getAllByRole("option")).toHaveLength(10);
  });

  it("muestra una vista previa con texto alternativo y la libera al sustituir la foto (CA-6)", async () => {
    const revoke = vi.spyOn(URL, "revokeObjectURL");
    const u = user();
    renderPage();
    await choose(u, jpeg("mi-salon.jpg"));
    const img = await screen.findByRole("img", { name: /vista previa de la foto seleccionada/i });
    expect(img).toHaveAttribute("src", expect.stringMatching(/^blob:/));
    expect(screen.getByRole("status", { name: "" })).toHaveTextContent(/foto lista/i);
    const first = img.getAttribute("src");
    await choose(u, jpeg("otra.jpg"));
    await waitFor(() => expect(revoke).toHaveBeenCalledWith(first));
    expect(await screen.findByText(/foto sustituida/i)).toBeInTheDocument();
    revoke.mockRestore();
  });

  it("rechaza en el cliente un tipo no compatible, uno enorme y un fichero vacío, sin enviar nada (caso 9.6, 9.8)", async () => {
    let called = false;
    server.use(http.post(ANALYZE, () => ((called = true), HttpResponse.json(analysis()))));
    const u = user();
    renderPage();
    await choose(u, jpeg("a.heic", 100, "image/heic"));
    expect(await screen.findByRole("alert")).toHaveTextContent(/formato no compatible. usa jpg, png o webp/i);
    await choose(u, jpeg("a.jpg", 31 * 1024 * 1024));
    expect(await screen.findByRole("alert")).toHaveTextContent(/archivo demasiado grande/i);
    await choose(u, jpeg("a.jpg", 0));
    expect(await screen.findByRole("alert")).toHaveTextContent(/vacío/i);
    expect(screen.getByRole("button", { name: /analizar/i })).toBeDisabled();
    expect(called).toBe(false);
  });

  it("una foto de 11 MB ya no se rechaza en el cliente: se reduce y se sube reducida (D11)", async () => {
    const u = user();
    renderPage();
    await choose(u, jpeg("grande.jpg", 11 * 1024 * 1024));
    expect(await screen.findByRole("img", { name: /vista previa/i })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("sin foto, «Analizar» está deshabilitado y el motivo se explica con texto (CA-7)", async () => {
    renderPage();
    const button = await screen.findByRole("button", { name: /analizar/i });
    expect(button).toBeDisabled();
    expect(screen.getByText(/se activa cuando hay una foto lista/i)).toBeInTheDocument();
  });
});

describe("análisis", () => {
  it("envía multipart con `file` y `room_type` y muestra los resultados", async () => {
    let seen: { type: string | null; body: string } | undefined;
    server.use(
      http.post(ANALYZE, async ({ request }) => {
        seen = { type: request.headers.get("content-type"), body: await request.text() };
        return HttpResponse.json(analysis());
      }),
    );
    const u = user();
    renderPage();
    await choose(u, jpeg("salon.jpg"), "comedor");
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    const table = await screen.findByRole("table", { name: /objetos detectados/i });
    expect(within(table).getByText("Sofá 3 plazas")).toBeInTheDocument();
    expect(screen.getByText(/2\.80 m³/)).toBeInTheDocument();
    expect(seen?.type).toMatch(/^multipart\/form-data; boundary=/);
    expect(seen?.body).toMatch(/name="room_type"\r\n\r\ncomedor/);
    // jsdom y Node no comparten `File`: el contenido real de la subida lo comprueba el e2e
    expect(seen?.body).toMatch(/name="file"/);
  });

  it("test_model_text_is_rendered_as_text: nada de HTML del modelo se interpreta", async () => {
    const hostile = '<img src=x onerror="window.__pwned=1"><script>window.__pwned=1</script>';
    server.use(http.post(ANALYZE, () => HttpResponse.json(analysis([hostile, "<b>negrita</b>"]))));
    const u = user();
    const { container } = renderPage();
    await choose(u, jpeg());
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    const table = await screen.findByRole("table", { name: /objetos detectados/i });
    expect(within(table).getByText(hostile)).toBeInTheDocument(); // literal
    expect(within(table).getByText("<b>negrita</b>")).toBeInTheDocument();
    expect(container.querySelector("table img, table script, table b")).toBeNull();
    expect((window as unknown as { __pwned?: number }).__pwned).toBeUndefined();
  });

  it("'ver respuesta cruda (JSON)' muestra el JSON como texto", async () => {
    server.use(http.post(ANALYZE, () => HttpResponse.json(analysis(["<i>x</i>"]))));
    const u = user();
    renderPage();
    await choose(u, jpeg());
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    await screen.findByRole("table", { name: /objetos detectados/i });
    const raw = screen.getByText(/ver respuesta cruda \(json\)/i);
    await u.click(raw);
    expect(screen.getByText(/"catalog_version": "1\.0\.0"/)).toBeInTheDocument();
  });

  it("avisos del análisis se muestran traducidos (código conocido) o con mensaje genérico (desconocido)", async () => {
    server.use(http.post(ANALYZE, () => HttpResponse.json({ ...analysis(), warnings: ["NO_ITEMS_DETECTED", "AVISO_NUEVO"] })));
    const u = user();
    renderPage();
    await choose(u, jpeg());
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    expect(await screen.findByText(/aviso: no se ha detectado ningún objeto en la foto/i)).toBeInTheDocument();
    expect(screen.getByText(/aviso: hay un aviso del servidor/i)).toBeInTheDocument();
    expect(screen.queryByText(/^Aviso: NO_ITEMS_DETECTED/)).toBeNull(); // el JSON crudo sí lo lleva
  });

  it("test_submit_buttons_ignore_double_click: dos clics = una petición", async () => {
    let calls = 0;
    server.use(
      http.post(ANALYZE, async () => {
        calls++;
        await delay(150);
        return HttpResponse.json(analysis());
      }),
    );
    const u = user();
    renderPage();
    await choose(u, jpeg());
    await u.dblClick(screen.getByRole("button", { name: /analizar/i }));
    await screen.findByRole("table", { name: /objetos detectados/i });
    expect(calls).toBe(1);
  });

  it("mientras analiza muestra un estado de carga y el botón no se puede pulsar", async () => {
    server.use(http.post(ANALYZE, async () => (await delay(200), HttpResponse.json(analysis()))));
    const u = user();
    renderPage();
    await choose(u, jpeg());
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    expect(await screen.findByRole("status", { name: /analizando/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /analizando/i })).toBeDisabled();
    await screen.findByRole("table", { name: /objetos detectados/i });
  });

  it("tras analizar, la cuota se vuelve a pedir y baja", async () => {
    let used = 3;
    server.use(
      http.get(ME, () => HttpResponse.json(profile(used))),
      http.post(ANALYZE, () => {
        used = 4;
        return HttpResponse.json(analysis());
      }),
    );
    const u = user();
    renderPage();
    expect(await screen.findByText(/3 de 20/)).toBeInTheDocument();
    await choose(u, jpeg());
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    expect(await screen.findByText(/4 de 20/)).toBeInTheDocument();
  });

  it("access token caducado durante la subida: un refresh, un reintento y sigue en la pantalla", async () => {
    let attempts = 0;
    let refreshes = 0;
    server.use(
      http.post(ANALYZE, () => {
        attempts++;
        return attempts === 1
          ? HttpResponse.json(errorBody("UNAUTHORIZED"), { status: 401 })
          : HttpResponse.json(analysis());
      }),
      http.post(`${ORIGIN}/api/v1/auth/refresh`, () => {
        refreshes++;
        return HttpResponse.json({ ...TOKEN, access_token: `tok-${refreshes + 1}` });
      }),
    );
    const u = user();
    renderPage();
    await choose(u, jpeg());
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    await screen.findByRole("table", { name: /objetos detectados/i });
    expect(attempts).toBe(2);
    expect(refreshes).toBe(2); // el del arranque y el reactivo
  });
});

describe("errores por código", () => {
  async function submitWith(handler: Parameters<typeof http.post>[1]) {
    server.use(http.post(ANALYZE, handler));
    const u = user();
    renderPage();
    await choose(u, jpeg());
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    return u;
  }

  it.each([
    [503, "VISION_UNAVAILABLE", /servicio de análisis no está disponible/i],
    [504, "VISION_TIMEOUT", /ha tardado demasiado/i],
    [502, "VISION_BAD_RESPONSE", /respuesta inesperada/i],
    [400, "INVALID_IMAGE", /no se pudo procesar la foto/i],
    [415, "UNSUPPORTED_MEDIA_TYPE", /formato no compatible/i],
    [413, "IMAGE_TOO_LARGE", /archivo demasiado grande/i],
  ])("%i %s -> mensaje en español, sin texto crudo", async (status, code, message) => {
    await submitWith(() => HttpResponse.json(errorBody(code), { status }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(alert).not.toHaveTextContent(/crudo/);
    expect(screen.getByRole("button", { name: /analizar/i })).toBeEnabled(); // se puede reintentar
  });

  it("QUOTA_EXCEEDED: deshabilita el análisis y muestra la hora de reinicio (CA-9)", async () => {
    await submitWith(() =>
      HttpResponse.json(
        { error: { code: "QUOTA_EXCEEDED", message: "m", details: { limit: 20, used: 20, resets_at: "2026-10-04T00:00:00Z" } } },
        { status: 429, headers: { "retry-after": "3600" } },
      ),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(/agotado tu cuota diaria/i);
    expect(screen.getByRole("alert")).toHaveTextContent(/00:00 UTC/);
    expect(screen.getByRole("button", { name: /cuota agotada/i })).toBeDisabled();
  });

  it("cuota ya agotada al entrar: el botón está deshabilitado desde el principio", async () => {
    server.use(http.get(ME, () => HttpResponse.json(profile(20, 20))));
    renderPage();
    expect(await screen.findByRole("button", { name: /cuota agotada/i })).toBeDisabled();
    expect(screen.getByText(/has agotado/i)).toBeInTheDocument();
  });

  it("ANALYSIS_NOT_ENABLED (403): mensaje de la spec y acción deshabilitada, sin cuenta atrás (RN-13)", async () => {
    await submitWith(() => HttpResponse.json(errorBody("ANALYSIS_NOT_ENABLED"), { status: 403 }));
    expect(await screen.findByRole("alert")).toHaveTextContent("El análisis no está habilitado para tu cuenta");
    const button = screen.getByRole("button", { name: /análisis no habilitado/i });
    expect(button).toBeDisabled();
    expect(screen.queryByRole("button", { name: /espera/i })).not.toBeInTheDocument();
  });

  it("ANALYSIS_CAPACITY_REACHED (429): mensaje de la spec, acción deshabilitada y sin cuenta atrás", async () => {
    await submitWith(() =>
      HttpResponse.json(errorBody("ANALYSIS_CAPACITY_REACHED"), { status: 429, headers: { "retry-after": "900" } }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "El servicio de análisis está al máximo por hoy, vuelve mañana",
    );
    expect(screen.getByRole("button", { name: /no disponible hoy/i })).toBeDisabled();
    expect(screen.queryByRole("button", { name: /espera/i })).not.toBeInTheDocument();
  });

  it("límite efectivo 0 al entrar: 'no habilitado' desde el principio y no se llama a la API", async () => {
    let called = false;
    server.use(
      http.get(ME, () => HttpResponse.json(profile(0, 0))),
      http.post(ANALYZE, () => ((called = true), HttpResponse.json(analysis()))),
    );
    const u = user();
    renderPage();
    const button = await screen.findByRole("button", { name: /análisis no habilitado/i });
    expect(button).toBeDisabled();
    expect(screen.getAllByText(/el análisis no está habilitado para tu cuenta/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/cuota agotada|has agotado/i)).not.toBeInTheDocument();
    await u.upload(await screen.findByLabelText(/foto de la habitación/i), jpeg());
    await u.click(button).catch(() => undefined);
    expect(called).toBe(false);
  });

  it("RATE_LIMITED (límite por minuto): cuenta atrás con Retry-After", async () => {
    await submitWith(() => HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429, headers: { "retry-after": "7" } }));
    const button = await screen.findByRole("button", { name: /espera 7 s/i });
    expect(button).toBeDisabled();
  });

  it("API caída (error de red): mensaje de conexión", async () => {
    await submitWith(() => HttpResponse.error());
    expect(await screen.findByRole("alert")).toHaveTextContent(/no se puede conectar/i);
  });
});

describe("añadir a la mudanza", () => {
  async function analyzeOnce() {
    server.use(http.post(ANALYZE, () => HttpResponse.json(analysis())));
    const u = user();
    renderPage();
    await choose(u, jpeg());
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    await screen.findByRole("table", { name: /objetos detectados/i });
    return u;
  }

  it("propone un nombre y añade la habitación a la lista en memoria", async () => {
    const u = await analyzeOnce();
    const label = screen.getByLabelText(/nombre de la habitación/i) as HTMLInputElement;
    expect(label.value).toBe("Salón");
    await u.click(screen.getByRole("button", { name: /añadir a mi mudanza/i }));
    expect(screen.getByTestId("plan")).toHaveTextContent("Salón:2");
    expect(await screen.findByRole("link", { name: /calcular cajas/i })).toHaveAttribute("href", "/packing");
    expect(JSON.stringify(localStorage) + JSON.stringify(sessionStorage)).not.toContain("Salón");
  });

  it("nombre vacío o repetido: error y no se añade", async () => {
    const u = await analyzeOnce();
    await u.click(screen.getByRole("button", { name: /añadir a mi mudanza/i })); // añade "Salón"
    await u.click(screen.getByRole("button", { name: /analizar foto/i })); // otro análisis
    const input = await screen.findByLabelText(/nombre de la habitación/i);
    expect((input as HTMLInputElement).value).toBe("Salón 2"); // la sugerencia evita el duplicado
    await u.clear(input);
    await u.type(input, "  salón ");
    await u.click(screen.getByRole("button", { name: /añadir a mi mudanza/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/ya hay una habitación con ese nombre/i);
    await u.clear(input);
    await u.click(screen.getByRole("button", { name: /añadir a mi mudanza/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/escribe un nombre/i);
    expect(screen.getByTestId("plan")).toHaveTextContent("Salón:2"); // solo la primera
  });
});

describe("accesibilidad", () => {
  it("test_pages_have_no_serious_axe_violations (formulario y resultados)", async () => {
    server.use(http.post(ANALYZE, () => HttpResponse.json(analysis())));
    const u = user();
    renderPage();
    await choose(u, jpeg());
    expect(await seriousViolations(document.body)).toEqual([]);
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    await screen.findByRole("table", { name: /objetos detectados/i });
    expect(await seriousViolations(document.body)).toEqual([]);
  });
});

