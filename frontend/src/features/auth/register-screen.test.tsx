/** Pantalla de registro con modo y captcha (spec 03c §9, AC-08, AC-09, AC-10). */
import { cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { seriousViolations } from "@/test/axe";
import { anonymous, apps, errorBody, renderWithApp, resetNav, router, TOKEN } from "@/test/helpers";
import { ORIGIN, server } from "@/test/server";
import { resetTurnstileLoaderForTests, type TurnstileRenderOptions } from "@/lib/captcha/turnstile";
import { RegisterScreen } from "./register-screen";

const CONFIG = `${ORIGIN}/api/v1/config/public`;
const REGISTER = `${ORIGIN}/api/v1/auth/register`;
const LOGIN = `${ORIGIN}/api/v1/auth/login`;
const PASSWORD = "una-contraseña-larga";
const SITE_KEY = "clave-de-sitio-publica";

const closed = () => server.use(http.get(CONFIG, () => HttpResponse.json({ registration: { open: false, captcha: null } })));
const open = (captcha: boolean) =>
  server.use(
    http.get(CONFIG, () =>
      HttpResponse.json({
        registration: { open: true, captcha: captcha ? { provider: "turnstile", site_key: SITE_KEY } : null },
      }),
    ),
  );

/** Turnstile simulado: guarda las opciones de render para disparar callbacks desde el test. */
function installFakeTurnstile() {
  const state = { options: null as TurnstileRenderOptions | null, container: null as HTMLElement | null };
  const api = {
    render: vi.fn((container: HTMLElement, options: TurnstileRenderOptions) => {
      state.options = options;
      state.container = container;
      return "widget-1";
    }),
    reset: vi.fn(),
    remove: vi.fn(),
  };
  window.turnstile = api;
  return { api, state, solve: (token = "token-1") => act(() => state.options?.callback(token)) };
}

beforeEach(() => {
  resetNav();
  anonymous();
  resetTurnstileLoaderForTests();
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
  cleanup();
  resetTurnstileLoaderForTests();
});

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(/email/i), "ana@example.com");
  await user.type(screen.getByLabelText(/contraseña/i), PASSWORD);
}

describe("RegisterScreen: modo", () => {
  it("mientras consulta la configuración muestra un estado de carga accesible y ningún formulario", () => {
    server.use(http.get(CONFIG, async () => new Promise(() => {})));
    renderWithApp(<RegisterScreen />);
    expect(screen.getByRole("status")).toHaveTextContent(/comprobando/i);
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
  });

  it("cerrado: aviso claro y enlace a iniciar sesión, sin formulario ni script de terceros", async () => {
    closed();
    renderWithApp(<RegisterScreen />);
    expect(await screen.findByText(/el registro está cerrado por ahora/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /iniciar sesión/i })).toHaveAttribute("href", "/login");
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
    expect(document.querySelector('script[src*="turnstile"]')).toBeNull();
  });

  it("si la consulta falla: error con reintento y NUNCA el formulario (fail-closed)", async () => {
    server.use(http.get(CONFIG, () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 })));
    const user = userEvent.setup();
    renderWithApp(<RegisterScreen />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/no hemos podido comprobar/i);
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
    open(false);
    await user.click(screen.getByRole("button", { name: /reintentar/i }));
    expect(await screen.findByLabelText(/email/i)).toBeInTheDocument();
  });

  it("respuesta de configuración no reconocida = error, no formulario", async () => {
    server.use(http.get(CONFIG, () => HttpResponse.json({ algo: "raro" })));
    renderWithApp(<RegisterScreen />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
  });

  it("abierto sin captcha (dev): formulario sin widget ni aviso de terceros", async () => {
    open(false);
    renderWithApp(<RegisterScreen />);
    expect(await screen.findByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.queryByText(/verificación anti-robots/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/cloudflare/i)).not.toBeInTheDocument();
  });

  it("AC-08: el modo se lee en cada carga (sin build): otro valor, otra pantalla", async () => {
    closed();
    const first = renderWithApp(<RegisterScreen />);
    expect(await screen.findByText(/cerrado por ahora/i)).toBeInTheDocument();
    first.unmount();
    open(false);
    renderWithApp(<RegisterScreen />);
    expect(await screen.findByLabelText(/email/i)).toBeInTheDocument();
  });
});

describe("RegisterScreen: captcha", () => {
  it("renderiza el widget con la site key, la acción 'register' y en español", async () => {
    open(true);
    const t = installFakeTurnstile();
    renderWithApp(<RegisterScreen />);
    await screen.findByLabelText(/email/i);
    await waitFor(() => expect(t.api.render).toHaveBeenCalledTimes(1));
    expect(t.state.options).toMatchObject({ sitekey: SITE_KEY, action: "register", language: "es" });
    expect(screen.getByRole("group", { name: /verificación anti-robots/i })).toBeInTheDocument();
  });

  it("sin token el botón está deshabilitado y el motivo se explica con texto", async () => {
    open(true);
    installFakeTurnstile();
    renderWithApp(<RegisterScreen />);
    const button = await screen.findByRole("button", { name: /crear cuenta/i });
    expect(button).toBeDisabled();
    expect(screen.getByText(/se activa cuando completes la verificación/i)).toBeInTheDocument();
  });

  it("con token se habilita y el registro envía captcha_token", async () => {
    open(true);
    const t = installFakeTurnstile();
    let body: Record<string, unknown> = {};
    server.use(
      http.post(REGISTER, async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: "1", email: "ana@example.com" }, { status: 201 });
      }),
      http.post(LOGIN, () => HttpResponse.json(TOKEN)),
    );
    const user = userEvent.setup();
    renderWithApp(<RegisterScreen />);
    await fill(user);
    await waitFor(() => expect(t.state.options).not.toBeNull());
    await t.solve("tok-abc");
    const button = screen.getByRole("button", { name: /crear cuenta/i });
    expect(button).toBeEnabled();
    expect(screen.getByText(/verificación completada/i)).toBeInTheDocument();
    await user.click(button);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
    expect(body).toEqual({ email: "ana@example.com", password: PASSWORD, captcha_token: "tok-abc" });
  });

  it.each([
    ["CAPTCHA_FAILED", 422, /vuelve a completar la verificación/i],
    ["CAPTCHA_UNAVAILABLE", 503, /servicio de verificación no está disponible/i],
    ["EMAIL_ALREADY_REGISTERED", 409, /ya existe una cuenta/i],
  ])("tras el error %s resetea el widget (token de un solo uso) y deshabilita el envío", async (code, status, message) => {
    open(true);
    const t = installFakeTurnstile();
    server.use(http.post(REGISTER, () => HttpResponse.json(errorBody(code), { status })));
    const user = userEvent.setup();
    renderWithApp(<RegisterScreen />);
    await fill(user);
    await waitFor(() => expect(t.state.options).not.toBeNull());
    await t.solve();
    await user.click(screen.getByRole("button", { name: /crear cuenta/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(t.api.reset).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: /crear cuenta/i })).toBeDisabled();
  });

  it("el 429 también resetea el widget y mantiene la cuenta atrás", async () => {
    open(true);
    const t = installFakeTurnstile();
    server.use(
      http.post(REGISTER, () =>
        HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429, headers: { "retry-after": "20" } }),
      ),
    );
    const user = userEvent.setup();
    renderWithApp(<RegisterScreen />);
    await fill(user);
    await waitFor(() => expect(t.state.options).not.toBeNull());
    await t.solve();
    await user.click(screen.getByRole("button", { name: /crear cuenta/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/demasiados intentos/i);
    expect(t.api.reset).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: /espera 20 s/i })).toBeDisabled();
  });

  it("si el token caduca se deshabilita el envío y se anuncia", async () => {
    open(true);
    const t = installFakeTurnstile();
    renderWithApp(<RegisterScreen />);
    await screen.findByLabelText(/email/i);
    await waitFor(() => expect(t.state.options).not.toBeNull());
    await t.solve();
    expect(screen.getByRole("button", { name: /crear cuenta/i })).toBeEnabled();
    act(() => t.state.options?.["expired-callback"]());
    expect(screen.getByRole("button", { name: /crear cuenta/i })).toBeDisabled();
    expect(screen.getByText(/ha caducado/i)).toBeInTheDocument();
  });

  it("error del propio widget: mensaje y botón para reintentar", async () => {
    open(true);
    const t = installFakeTurnstile();
    const user = userEvent.setup();
    renderWithApp(<RegisterScreen />);
    await screen.findByLabelText(/email/i);
    await waitFor(() => expect(t.state.options).not.toBeNull());
    act(() => t.state.options?.["error-callback"]());
    expect(screen.getByText(/la verificación ha fallado/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /reintentar la verificación/i }));
    await waitFor(() => expect(t.api.render).toHaveBeenCalledTimes(2));
    expect(t.api.remove).toHaveBeenCalledTimes(1);
  });

  it("si el script no carga: mensaje accionable, envío bloqueado y reintento", async () => {
    open(true);
    const original = document.head.appendChild.bind(document.head);
    const spy = vi.spyOn(document.head, "appendChild").mockImplementation(<T extends Node>(node: T): T => {
      if (node instanceof HTMLScriptElement && node.src.includes("turnstile")) {
        queueMicrotask(() => node.dispatchEvent(new Event("error")));
        return node;
      }
      return original(node);
    });
    renderWithApp(<RegisterScreen />);
    expect(await screen.findByText(/no se pudo cargar la verificación\. desactiva el bloqueador/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /crear cuenta/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /reintentar la verificación/i })).toBeInTheDocument();
    spy.mockRestore();
  });

  it("al desmontar retira el widget", async () => {
    open(true);
    const t = installFakeTurnstile();
    const view = renderWithApp(<RegisterScreen />);
    await screen.findByLabelText(/email/i);
    await waitFor(() => expect(t.state.options).not.toBeNull());
    view.unmount();
    expect(t.api.remove).toHaveBeenCalledWith("widget-1");
  });

  it("si el servidor responde REGISTRATION_CLOSED (cambio de modo) la pantalla pasa a 'cerrado'", async () => {
    open(true);
    const t = installFakeTurnstile();
    server.use(http.post(REGISTER, () => HttpResponse.json(errorBody("REGISTRATION_CLOSED"), { status: 403 })));
    const user = userEvent.setup();
    renderWithApp(<RegisterScreen />);
    await fill(user);
    await waitFor(() => expect(t.state.options).not.toBeNull());
    await t.solve();
    await user.click(screen.getByRole("button", { name: /crear cuenta/i }));
    expect(await screen.findByText(/el registro está cerrado por ahora/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
  });

  it("muestra el aviso de privacidad del servicio de terceros", async () => {
    open(true);
    installFakeTurnstile();
    renderWithApp(<RegisterScreen />);
    await screen.findByLabelText(/email/i);
    const note = screen.getByText(/servicio de terceros, cloudflare turnstile/i);
    expect(note).toBeInTheDocument();
    expect(within(note.closest("p") as HTMLElement).getByRole("link")).toHaveAttribute(
      "href",
      "https://www.cloudflare.com/privacypolicy/",
    );
  });

  it("es operable solo con teclado: el botón deshabilitado se salta y el resto recibe foco", async () => {
    open(true);
    const t = installFakeTurnstile();
    const user = userEvent.setup();
    renderWithApp(<RegisterScreen />);
    const email = await screen.findByLabelText(/email/i);
    await waitFor(() => expect(t.state.options).not.toBeNull());
    email.focus();
    await user.tab();
    expect(screen.getByLabelText(/contraseña/i)).toHaveFocus();
    await user.tab(); // el grupo es solo foco programático (tabIndex -1); el iframe real es tabulable
    expect(screen.getByRole("link", { name: /cloudflare/i })).toHaveFocus();
    await user.tab(); // el botón «Crear cuenta» está deshabilitado: se salta
    expect(screen.getByRole("link", { name: /iniciar sesión/i })).toHaveFocus();
  });

  it("sin violaciones graves de accesibilidad (axe)", async () => {
    open(true);
    installFakeTurnstile();
    const { container } = renderWithApp(<RegisterScreen />);
    await screen.findByLabelText(/email/i);
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("el estado cerrado tampoco tiene violaciones graves (axe)", async () => {
    closed();
    const { container } = renderWithApp(<RegisterScreen />);
    await screen.findByText(/cerrado por ahora/i);
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("RegisterScreen: presentación (spec 14c)", () => {
  it("14c AC: el aviso de registro cerrado es un estado informativo con el enlace como botón de ≥ 44 px", async () => {
    closed();
    renderWithApp(<RegisterScreen />);
    const link = await screen.findByRole("link", { name: /iniciar sesión/i });
    expect(link).toHaveClass("min-h-12");
    expect(screen.getByRole("status")).toContainElement(link);
  });

  it("14c AC: el error de consulta conserva role=alert, el texto y «Reintentar» (fail-closed)", async () => {
    server.use(http.get(CONFIG, () => HttpResponse.error()));
    renderWithApp(<RegisterScreen />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/no hemos podido comprobar si el registro está disponible/i);
    expect(within(alert).getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
  });
});
