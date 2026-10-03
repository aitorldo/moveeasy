import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse, delay } from "msw";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { createApp } from "@/lib/app";
import { seriousViolations } from "@/test/axe";
import { ORIGIN, server } from "@/test/server";
import {
  anonymous,
  apps,
  errorBody,
  loggedIn,
  nav,
  renderWithApp,
  resetNav,
  router,
  TOKEN,
} from "@/test/helpers";
import { AppProvider } from "./session-context";
import { LoginForm } from "./login-form";
import { RegisterForm } from "./register-form";
import { RequireAuth } from "./require-auth";

const LOGIN = `${ORIGIN}/api/v1/auth/login`;
const REGISTER = `${ORIGIN}/api/v1/auth/register`;
const PASSWORD = "una-contraseña-larga";

beforeEach(() => {
  resetNav();
  anonymous();
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

async function fill(user: ReturnType<typeof userEvent.setup>, email: string, password: string) {
  await user.type(await screen.findByLabelText(/email/i), email);
  await user.type(screen.getByLabelText(/contraseña/i), password);
}

describe("LoginForm", () => {
  it("tiene los campos etiquetados y un botón de envío", async () => {
    renderWithApp(<LoginForm next="/" />);
    expect(await screen.findByLabelText(/email/i)).toHaveAttribute("type", "email");
    expect(screen.getByLabelText(/contraseña/i)).toHaveAttribute("type", "password");
    expect(screen.getByLabelText(/contraseña/i)).toHaveAttribute("autocomplete", "current-password");
    expect(screen.getByRole("button", { name: /entrar/i })).toBeEnabled();
  });

  it("login correcto: envía las credenciales y navega a `next` interno", async () => {
    let body: unknown;
    server.use(
      http.post(LOGIN, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(TOKEN);
      }),
    );
    const user = userEvent.setup();
    const { app } = renderWithApp(<LoginForm next="/analyze" />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /entrar/i }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/analyze"));
    expect(body).toEqual({ email: "ana@example.com", password: PASSWORD });
    expect(app.session.getState().status).toBe("authenticated");
  });

  it("un `next` externo se ignora y se va a /", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json(TOKEN)));
    const user = userEvent.setup();
    renderWithApp(<LoginForm next="https://otro-sitio.com" />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /entrar/i }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
  });

  it("INVALID_CREDENTIALS: mensaje en español en una región aria-live, sin texto crudo", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json(errorBody("INVALID_CREDENTIALS"), { status: 401 })));
    const user = userEvent.setup();
    renderWithApp(<LoginForm next="/" />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /entrar/i }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/email o la contraseña no son correctos/i);
    expect(alert).not.toHaveTextContent(/crudo/);
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("validación en cliente: campos vacíos no envían nada", async () => {
    let called = false;
    server.use(http.post(LOGIN, () => ((called = true), HttpResponse.json(TOKEN))));
    const user = userEvent.setup();
    renderWithApp(<LoginForm next="/" />);
    await user.click(await screen.findByRole("button", { name: /entrar/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/email/i);
    expect(called).toBe(false);
    expect(screen.getByLabelText(/email/i)).toHaveAttribute("aria-invalid", "true");
  });

  it("test_429_uses_retry_after_and_disables_action: cuenta atrás y vuelve a habilitar", async () => {
    server.use(
      http.post(LOGIN, () =>
        HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429, headers: { "retry-after": "3" } }),
      ),
    );
    const user = userEvent.setup();
    renderWithApp(<LoginForm next="/" />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /entrar/i }));
    const button = await screen.findByRole("button", { name: /espera 3 s/i });
    expect(button).toBeDisabled();
    expect(await screen.findByRole("alert")).toHaveTextContent(/demasiados intentos/i);
    await waitFor(() => expect(screen.getByRole("button", { name: /espera 2 s/i })).toBeDisabled(), { timeout: 2500 });
    await waitFor(() => expect(screen.getByRole("button", { name: /entrar/i })).toBeEnabled(), { timeout: 4000 });
  });

  it("test_submit_buttons_ignore_double_click: dos clics rápidos = una petición", async () => {
    let calls = 0;
    server.use(
      http.post(LOGIN, async () => {
        calls++;
        await delay(150);
        return HttpResponse.json(TOKEN);
      }),
    );
    const user = userEvent.setup();
    renderWithApp(<LoginForm next="/" />);
    await fill(user, "ana@example.com", PASSWORD);
    const button = screen.getByRole("button", { name: /entrar/i });
    await user.dblClick(button);
    await waitFor(() => expect(router.replace).toHaveBeenCalled());
    expect(calls).toBe(1);
  });

  it("API caída: mensaje de servicio no disponible y se puede reintentar", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.error()));
    const user = userEvent.setup();
    renderWithApp(<LoginForm next="/" />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /entrar/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/no se puede conectar/i);
    expect(screen.getByRole("button", { name: /entrar/i })).toBeEnabled();
  });

  it("la contraseña no acaba en la URL ni en el almacenamiento", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json(TOKEN)));
    const user = userEvent.setup();
    renderWithApp(<LoginForm next="/" />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /entrar/i }));
    await waitFor(() => expect(router.replace).toHaveBeenCalled());
    expect(window.location.href).not.toContain(PASSWORD);
    expect(JSON.stringify(localStorage) + JSON.stringify(sessionStorage)).not.toContain("tok-1");
  });

  it("no tiene violaciones axe serious/critical", async () => {
    const { container } = renderWithApp(<LoginForm next="/" />);
    await screen.findByLabelText(/email/i);
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("RegisterForm", () => {
  it("contraseña corta: mensaje de la política y ninguna petición", async () => {
    let called = false;
    server.use(http.post(REGISTER, () => ((called = true), HttpResponse.json({}, { status: 201 }))));
    const user = userEvent.setup();
    renderWithApp(<RegisterForm />);
    await fill(user, "ana@example.com", "corta");
    await user.click(screen.getByRole("button", { name: /crear cuenta/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/al menos 12 caracteres/i);
    expect(called).toBe(false);
    expect(screen.getByLabelText(/contraseña/i)).toHaveAttribute("aria-invalid", "true");
  });

  it("explica la política junto al campo de contraseña", async () => {
    renderWithApp(<RegisterForm />);
    const field = await screen.findByLabelText(/contraseña/i);
    expect(field).toHaveAttribute("autocomplete", "new-password");
    expect(field).toHaveAccessibleDescription(/12 y 128 caracteres/i);
  });

  it("email duplicado: EMAIL_ALREADY_REGISTERED", async () => {
    server.use(http.post(REGISTER, () => HttpResponse.json(errorBody("EMAIL_ALREADY_REGISTERED"), { status: 409 })));
    const user = userEvent.setup();
    renderWithApp(<RegisterForm />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /crear cuenta/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/ya existe una cuenta/i);
  });

  it("422 del servidor (p. ej. contraseña común): mensaje que cubre la lista de comunes", async () => {
    server.use(http.post(REGISTER, () => HttpResponse.json(errorBody("VALIDATION_ERROR"), { status: 422 })));
    const user = userEvent.setup();
    renderWithApp(<RegisterForm />);
    await fill(user, "ana@example.com", "password1234");
    await user.click(screen.getByRole("button", { name: /crear cuenta/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/contraseña común|demasiado sencilla/i);
  });

  it("alta correcta: registra, inicia sesión y va a /", async () => {
    server.use(
      http.post(REGISTER, () => HttpResponse.json({ id: "1", email: "ana@example.com" }, { status: 201 })),
      http.post(LOGIN, () => HttpResponse.json(TOKEN)),
    );
    const user = userEvent.setup();
    const { app } = renderWithApp(<RegisterForm />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /crear cuenta/i }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
    expect(app.session.getState().status).toBe("authenticated");
  });

  it("alta correcta pero login fallido: avisa y ofrece ir al login", async () => {
    server.use(
      http.post(REGISTER, () => HttpResponse.json({ id: "1", email: "ana@example.com" }, { status: 201 })),
      http.post(LOGIN, () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 })),
    );
    const user = userEvent.setup();
    renderWithApp(<RegisterForm />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.click(screen.getByRole("button", { name: /crear cuenta/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/cuenta creada/i);
    expect(screen.getByRole("link", { name: /iniciar sesión/i })).toHaveAttribute("href", "/login");
  });

  it("doble clic = un solo registro", async () => {
    let calls = 0;
    server.use(
      http.post(REGISTER, async () => {
        calls++;
        await delay(150);
        return HttpResponse.json({ id: "1", email: "ana@example.com" }, { status: 201 });
      }),
      http.post(LOGIN, () => HttpResponse.json(TOKEN)),
    );
    const user = userEvent.setup();
    renderWithApp(<RegisterForm />);
    await fill(user, "ana@example.com", PASSWORD);
    await user.dblClick(screen.getByRole("button", { name: /crear cuenta/i }));
    await waitFor(() => expect(router.replace).toHaveBeenCalled());
    expect(calls).toBe(1);
  });

  it("no tiene violaciones axe serious/critical", async () => {
    const { container } = renderWithApp(<RegisterForm />);
    await screen.findByLabelText(/email/i);
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("RequireAuth (guardia de conveniencia: la autoridad es la API)", () => {
  it("sesión anónima: redirige a /login?next=<ruta actual>", async () => {
    nav.pathname = "/packing";
    nav.search = "?a=1";
    renderWithApp(<RequireAuth><p>secreto</p></RequireAuth>);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fpacking%3Fa%3D1"));
    expect(screen.queryByText("secreto")).not.toBeInTheDocument();
  });

  it("mientras carga muestra un estado de carga y no redirige", async () => {
    server.use(http.post(`${ORIGIN}/api/v1/auth/refresh`, async () => (await delay(200), HttpResponse.json(TOKEN))));
    renderWithApp(<RequireAuth><p>secreto</p></RequireAuth>);
    expect(await screen.findByRole("status")).toHaveTextContent(/cargando/i);
    expect(router.replace).not.toHaveBeenCalled();
    expect(await screen.findByText("secreto")).toBeInTheDocument();
  });

  it("sesión viva: muestra el contenido", async () => {
    loggedIn();
    renderWithApp(<RequireAuth><p>secreto</p></RequireAuth>);
    expect(await screen.findByText("secreto")).toBeInTheDocument();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("si la sesión se cierra (logout en otra pestaña), vuelve a /login", async () => {
    loggedIn();
    nav.pathname = "/account";
    const { app } = renderWithApp(<RequireAuth><p>secreto</p></RequireAuth>);
    await screen.findByText("secreto");
    act(() => app.session.expire());
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Faccount"));
  });
});

describe("arranque de sesión", () => {
  it("test_bootstrap_under_strict_mode_issues_one_refresh", async () => {
    let refreshes = 0;
    server.use(
      http.post(`${ORIGIN}/api/v1/auth/refresh`, async () => {
        refreshes++;
        await delay(50);
        return HttpResponse.json(TOKEN);
      }),
    );
    const app = createApp();
    apps.push(app);
    render(
      <StrictMode>
        <AppProvider app={app}>
          <RequireAuth><p>dentro</p></RequireAuth>
        </AppProvider>
      </StrictMode>,
    );
    expect(await screen.findByText("dentro")).toBeInTheDocument();
    expect(refreshes).toBe(1); // con reutilización estricta, un segundo refresh cerraría la sesión
  });
});
