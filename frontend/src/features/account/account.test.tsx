import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse, delay } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { AppProvider } from "@/features/auth/session-context";
import { RequireAuth } from "@/features/auth/require-auth";
import { createApp } from "@/lib/app";
import { seriousViolations } from "@/test/axe";
import { ORIGIN, server } from "@/test/server";
import { apps, errorBody, loggedIn, resetNav, router } from "@/test/helpers";
import { AccountPage } from "./account-page";
import { HomePage } from "./home-page";
import { ProfileProvider } from "./profile-context";
import { QuotaPanel } from "./quota-panel";

const ME = `${ORIGIN}/api/v1/users/me`;
const profile = (used = 3, limit = 20) => ({
  id: "u1",
  email: "ana@example.com",
  created_at: "2026-10-01T10:00:00Z",
  analysis_quota: { limit, used, resets_at: "2026-10-04T00:00:00Z" },
});

beforeEach(() => {
  resetNav();
  loggedIn();
  server.use(http.get(ME, () => HttpResponse.json(profile())));
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
});

function renderPage(ui: React.ReactElement) {
  const app = createApp();
  apps.push(app);
  render(
    <AppProvider app={app}>
      <RequireAuth>
        <ProfileProvider>{ui}</ProfileProvider>
      </RequireAuth>
    </AppProvider>,
  );
  return app;
}

describe("QuotaPanel", () => {
  it("muestra usadas, límite y restantes", () => {
    render(<QuotaPanel quota={{ limit: 20, used: 3, resets_at: "2026-10-04T00:00:00Z" }} />);
    expect(screen.getByText(/3 de 20/)).toBeInTheDocument();
    expect(screen.getByText(/quedan 17/i)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("value", "3");
    expect(screen.getByRole("progressbar")).toHaveAttribute("max", "20");
  });

  it("agotada: lo dice y muestra la hora de reinicio (medianoche UTC)", () => {
    render(<QuotaPanel quota={{ limit: 2, used: 2, resets_at: "2026-10-04T00:00:00Z" }} />);
    expect(screen.getByText(/has agotado/i)).toBeInTheDocument();
    expect(screen.getByText(/00:00 UTC/)).toBeInTheDocument();
  });
});

describe("QuotaPanel con límite efectivo 0 (spec 03b, RN-11)", () => {
  it("dice que el análisis no está habilitado, sin '0 de 0' ni barra de progreso", () => {
    render(<QuotaPanel quota={{ limit: 0, used: 0, resets_at: "2026-10-04T00:00:00Z" }} />);
    expect(screen.getByText(/el análisis no está habilitado para tu cuenta/i)).toBeInTheDocument();
    expect(screen.queryByText(/0 de 0/)).not.toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });
});

describe("HomePage", () => {
  it("muestra el email, la cuota y los accesos que quedan", async () => {
    renderPage(<HomePage />);
    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
    expect(await screen.findByText(/3 de 20/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /mis mudanzas/i })).toHaveAttribute("href", "/moves");
    expect(screen.getByRole("link", { name: /cuenta/i })).toHaveAttribute("href", "/account");
  });

  it("AC-02 (spec 12, fase B): Inicio ya no enlaza a /analyze ni a /packing", async () => {
    renderPage(<HomePage />);
    await screen.findByText("ana@example.com");
    expect(screen.queryByRole("link", { name: /analizar habitación/i })).toBeNull();
    expect(screen.queryByRole("link", { name: /cajas y materiales/i })).toBeNull();
    for (const link of screen.getAllByRole("link")) {
      expect(link.getAttribute("href")).not.toMatch(/^\/(analyze|packing)/);
    }
  });

  it("estado de carga y error con reintento (RN-14)", async () => {
    let calls = 0;
    server.use(
      http.get(ME, async () => {
        calls++;
        if (calls === 1) return HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 });
        return HttpResponse.json(profile());
      }),
    );
    const user = userEvent.setup();
    renderPage(<HomePage />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/no está disponible/i);
    await user.click(screen.getByRole("button", { name: /reintentar/i }));
    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
  });

  it("no tiene violaciones axe serious/critical", async () => {
    renderPage(<HomePage />);
    await screen.findByText("ana@example.com");
    expect(await seriousViolations(document.body)).toEqual([]);
  });
});

describe("AccountPage", () => {
  it("muestra el perfil y la fecha de alta", async () => {
    renderPage(<AccountPage />);
    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
    expect(screen.getByText(/miembro desde/i)).toBeInTheDocument();
  });

  it("cerrar sesión llama al servidor y va a /login", async () => {
    let logouts = 0;
    server.use(http.post(`${ORIGIN}/api/v1/auth/logout`, () => ((logouts++), new HttpResponse(null, { status: 204 }))));
    const user = userEvent.setup();
    const app = renderPage(<AccountPage />);
    await user.click(await screen.findByRole("button", { name: /cerrar sesión/i }));
    await waitFor(() => expect(app.session.getState().status).toBe("anonymous"));
    expect(logouts).toBe(1);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2F"));
  });

  describe("borrado de cuenta", () => {
    async function openDialog() {
      const user = userEvent.setup();
      const app = renderPage(<AccountPage />);
      const opener = await screen.findByRole("button", { name: /borrar mi cuenta/i });
      await user.click(opener);
      const dialog = await screen.findByRole("dialog", { name: /borrar la cuenta/i });
      return { user, app, opener, dialog };
    }

    it("abre un diálogo modal con el foco en la contraseña", async () => {
      const { dialog } = await openDialog();
      expect(dialog).toHaveAttribute("aria-modal", "true");
      expect(within(dialog).getByLabelText(/contraseña/i)).toHaveFocus();
      expect(dialog).toHaveTextContent(/no se puede deshacer/i);
    });

    it("Escape cierra el diálogo y devuelve el foco al botón", async () => {
      const { user, opener } = await openDialog();
      await user.keyboard("{Escape}");
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
      expect(opener).toHaveFocus();
    });

    it("el foco no escapa del diálogo con Tab", async () => {
      const { user, dialog } = await openDialog();
      for (let i = 0; i < 6; i++) await user.tab();
      expect(dialog.contains(document.activeElement)).toBe(true);
    });

    it("sin contraseña no se envía nada", async () => {
      let called = false;
      server.use(http.delete(ME, () => ((called = true), new HttpResponse(null, { status: 204 }))));
      const { user, dialog } = await openDialog();
      await user.click(within(dialog).getByRole("button", { name: /^borrar cuenta$/i }));
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(/contraseña/i);
      expect(called).toBe(false);
    });

    it("contraseña incorrecta (403): mensaje y la cuenta sigue", async () => {
      server.use(http.delete(ME, () => HttpResponse.json(errorBody("FORBIDDEN"), { status: 403 })));
      const { user, app, dialog } = await openDialog();
      await user.type(within(dialog).getByLabelText(/contraseña/i), "otra-contraseña-123");
      await user.click(within(dialog).getByRole("button", { name: /^borrar cuenta$/i }));
      expect(await within(dialog).findByRole("alert")).toHaveTextContent(/contraseña no es correcta|contraseña incorrecta/i);
      expect(app.session.getState().status).toBe("authenticated");
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });

    it("contraseña correcta: DELETE con la contraseña, sesión terminada y a /login", async () => {
      let body: unknown;
      server.use(
        http.delete(ME, async ({ request }) => {
          body = await request.json();
          return new HttpResponse(null, { status: 204 });
        }),
      );
      const { user, app, dialog } = await openDialog();
      await user.type(within(dialog).getByLabelText(/contraseña/i), "una-contraseña-larga");
      await user.click(within(dialog).getByRole("button", { name: /^borrar cuenta$/i }));
      await waitFor(() => expect(app.session.getState().status).toBe("anonymous"));
      expect(body).toEqual({ password: "una-contraseña-larga" });
      await waitFor(() => expect(router.replace).toHaveBeenCalled());
      expect(router.replace.mock.calls[0]?.[0]).toMatch(/^\/login/);
    });

    it("doble clic = una sola petición", async () => {
      let calls = 0;
      server.use(
        http.delete(ME, async () => {
          calls++;
          await delay(150);
          return new HttpResponse(null, { status: 204 });
        }),
      );
      const { user, dialog } = await openDialog();
      await user.type(within(dialog).getByLabelText(/contraseña/i), "una-contraseña-larga");
      await user.dblClick(within(dialog).getByRole("button", { name: /^borrar cuenta$/i }));
      await waitFor(() => expect(router.replace).toHaveBeenCalled());
      expect(calls).toBe(1);
    });

    it("429: cuenta atrás y botón deshabilitado", async () => {
      server.use(
        http.delete(ME, () =>
          HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429, headers: { "retry-after": "5" } }),
        ),
      );
      const { user, dialog } = await openDialog();
      await user.type(within(dialog).getByLabelText(/contraseña/i), "mala-contraseña-123");
      await user.click(within(dialog).getByRole("button", { name: /^borrar cuenta$/i }));
      expect(await within(dialog).findByRole("button", { name: /espera 5 s/i })).toBeDisabled();
    });

    it("no tiene violaciones axe serious/critical con el diálogo abierto", async () => {
      await openDialog();
      expect(await seriousViolations(document.body)).toEqual([]);
    });
  });

  it("otra pestaña cierra la sesión: esta vuelve a /login", async () => {
    const app = renderPage(<AccountPage />);
    await screen.findByText("ana@example.com");
    act(() => app.session.expire());
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2F"));
  });
});
