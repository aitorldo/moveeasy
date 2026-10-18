import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { NavigationGuardProvider } from "@/features/navigation/navigation-guard";
import { createApp } from "@/lib/app";
import { seriousViolations } from "@/test/axe";
import { anonymous, errorBody, loggedIn, nav, renderWithApp, resetNav, TOKEN } from "@/test/helpers";
import { ORIGIN, server } from "@/test/server";
import { AssistantProvider } from "./assistant-context";
import { AssistantWidget } from "./assistant-widget";

const CHAT = `${ORIGIN}/api/v1/assistant/chat`;
const FEEDBACK = `${ORIGIN}/api/v1/assistant/feedback`;
const MOVE = "6f0c2a8e-5f4b-4a53-9b43-2d8f6f7a1111";
const ROOM = "11111111-2222-4333-8444-555555555555";

const encoder = new TextEncoder();
const token = (text: string) => `event: token\ndata: ${JSON.stringify({ text })}\n\n`;
const citation = (id = "vajilla", title = "Vajilla y cristalería") =>
  `event: citation\ndata: ${JSON.stringify({ document_id: id, title, source_ref: `${id}.md` })}\n\n`;
const done = (id = "6f0c2a8e-5f4b-4a53-9b43-2d8f6f7a2222") =>
  `event: done\ndata: ${JSON.stringify({ message_id: id, usage: { input_tokens: 5, output_tokens: 3 } })}\n\n`;

function sse(...parts: string[]) {
  return new HttpResponse(encoder.encode(parts.join("")), {
    headers: { "content-type": "text/event-stream", "cache-control": "no-store" },
  });
}

/** Respuesta SSE que el test va alimentando a mano (para ver el estado a mitad del stream). */
function controlled() {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c;
    },
  });
  return {
    response: new HttpResponse(body, { headers: { "content-type": "text/event-stream" } }),
    push: (text: string) => controller.enqueue(encoder.encode(text)),
    close: () => controller.close(),
  };
}

let bodies: Array<{
  messages: { role: string; content: string }[];
  screen_context: { route: string; field_id: string | null; move_id: string | null };
}>;
let authorizations: Array<string | null>;

function chatReturns(make: () => Response | Promise<Response>) {
  server.use(
    http.post(CHAT, async ({ request }) => {
      bodies.push((await request.json()) as (typeof bodies)[number]);
      authorizations.push(request.headers.get("authorization"));
      return make();
    }),
  );
}

function renderChat(page: React.ReactNode = <p>Pantalla</p>, app = createApp()) {
  loggedIn();
  return renderWithApp(
    <NavigationGuardProvider>
      <AssistantProvider>
        {page}
        <AssistantWidget />
      </AssistantProvider>
    </NavigationGuardProvider>,
    app,
  );
}

async function openPanel(user = userEvent.setup()) {
  await user.click(await screen.findByRole("button", { name: "Abrir asistente" }));
  return { user, panel: await screen.findByRole("dialog", { name: "Asistente de MoveEasy" }) };
}

async function ask(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(screen.getByLabelText("Tu mensaje"), text);
  await user.click(screen.getByRole("button", { name: "Enviar" }));
}

/** Solo la conversación: la región aria-live repite la respuesta completa (a propósito). */
const inChat = () => within(screen.getByRole("list", { name: "Conversación" }));
const announcement = () =>
  [...document.querySelectorAll('[role="status"][aria-live="polite"]')].map((n) => n.textContent).join("|");

beforeEach(() => {
  resetNav();
  bodies = [];
  authorizations = [];
});
afterEach(() => vi.restoreAllMocks());

describe("posición en el flujo guiado (spec 12 §9, AC-22)", () => {
  it("AC-22: dentro de /moves/[id]/<paso> el botón y el panel se elevan sobre la barra Anterior/Siguiente en móvil", async () => {
    nav.pathname = "/moves/11111111-1111-4111-8111-111111111111/budget";
    renderChat();
    const user = userEvent.setup();
    const button = await screen.findByRole("button", { name: "Abrir asistente" });
    expect(button.className).toContain("bottom-[calc(var(--step-actions-h,5rem)+1rem)]"); // sobre la barra, midiéndola
    expect(button).toHaveClass("md:bottom-4");
    expect(button).not.toHaveClass("bottom-4");
    await user.click(button);
    const panel = await screen.findByRole("dialog", { name: "Asistente de MoveEasy" });
    expect(panel.className).toContain("bottom-[calc(var(--step-actions-h,5rem)+4.5rem)]");
    expect(panel).toHaveClass("md:bottom-20");
  });

  it("fuera del flujo (Inicio, Cuenta, lista) conserva su posición de siempre", async () => {
    nav.pathname = "/account";
    renderChat();
    const button = await screen.findByRole("button", { name: "Abrir asistente" });
    expect(button).toHaveClass("bottom-4");
    expect(button.className).not.toContain("--step-actions-h");
  });
});

describe("visibilidad", () => {
  it("sin sesión no hay botón ni panel", async () => {
    anonymous();
    renderWithApp(
      <AssistantProvider>
        <AssistantWidget />
      </AssistantProvider>,
    );
    await waitFor(() => expect(screen.queryByRole("button", { name: /asistente/i })).toBeNull());
  });

  it("con sesión aparece el botón «Abrir asistente»", async () => {
    renderChat();
    const button = await screen.findByRole("button", { name: "Abrir asistente" });
    expect(button).toHaveAttribute("aria-expanded", "false");
  });
});

describe("teclado y foco (AC-14)", () => {
  it("abre un diálogo con nombre, la línea fija de privacidad y el foco en el mensaje", async () => {
    renderChat();
    const { panel } = await openPanel();
    expect(within(panel).getByText("No incluyas datos personales")).toBeInTheDocument();
    expect(screen.getByLabelText("Tu mensaje")).toHaveFocus();
    expect(screen.getByLabelText("Tu mensaje")).toHaveAttribute("maxlength", "1000");
    expect(screen.getByLabelText("Tu mensaje")).toHaveAccessibleDescription("No incluyas datos personales");
    expect(screen.getByRole("button", { name: "Cerrar asistente" })).toHaveAttribute("aria-expanded", "true");
  });

  it("Escape cierra el panel y devuelve el foco al botón que lo abrió", async () => {
    renderChat();
    const { user } = await openPanel();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("button", { name: "Abrir asistente" })).toHaveFocus();
  });

  it("el botón Cerrar también devuelve el foco", async () => {
    renderChat();
    const { user, panel } = await openPanel();
    await user.click(within(panel).getByRole("button", { name: "Cerrar" }));
    expect(screen.getByRole("button", { name: "Abrir asistente" })).toHaveFocus();
  });

  it("Enter envía y Mayús+Enter inserta un salto de línea", async () => {
    chatReturns(() => sse(token("Hola"), done()));
    renderChat();
    const { user } = await openPanel();
    const box = screen.getByLabelText("Tu mensaje");
    await user.type(box, "línea 1{Shift>}{Enter}{/Shift}línea 2");
    expect(bodies).toHaveLength(0);
    expect(box).toHaveValue("línea 1\nlínea 2");
    await user.keyboard("{Enter}");
    await inChat().findByText("Hola");
    expect(bodies[0]?.messages.at(-1)?.content).toBe("línea 1\nlínea 2");
  });

  it("no envía un mensaje vacío y el botón está deshabilitado", async () => {
    renderChat();
    const { user } = await openPanel();
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    await user.type(screen.getByLabelText("Tu mensaje"), "   {Enter}");
    expect(bodies).toHaveLength(0);
  });

  it("pasa la comprobación automática de accesibilidad con una conversación", async () => {
    chatReturns(() => sse(token("**Hola**\n\n- uno\n- dos"), citation(), done()));
    const { container } = renderChat();
    const { user } = await openPanel();
    await ask(user, "¿Cómo envuelvo la vajilla?");
    await inChat().findByText("Vajilla y cristalería");
    expect(await seriousViolations(container)).toEqual([]);
    expect(await seriousViolations(document.body)).toEqual([]);
  });
});

describe("envío y streaming", () => {
  it("envía la conversación con el Bearer y el contexto de pantalla", async () => {
    chatReturns(() => sse(token("Hola"), done()));
    nav.pathname = "/moves";
    renderChat();
    const { user } = await openPanel();
    await ask(user, "  ¿Qué es esto?  ");
    await inChat().findByText("Hola");
    expect(bodies[0]).toEqual({
      messages: [{ role: "user", content: "¿Qué es esto?" }],
      screen_context: { route: "/moves", field_id: null, move_id: null },
    });
    expect(authorizations[0]).toBe("Bearer tok-1");
  });

  it("pinta el texto a medida que llega y anuncia la respuesta COMPLETA solo al terminar", async () => {
    const stream = controlled();
    chatReturns(() => stream.response);
    renderChat();
    const { user } = await openPanel();
    await ask(user, "Hola");
    expect(await inChat().findByText("Escribiendo…", { selector: "p" })).toBeInTheDocument();
    expect(announcement()).toContain("El asistente está escribiendo…");

    stream.push(token("Envuelve "));
    await inChat().findByText("Envuelve");
    expect(announcement()).not.toContain("Envuelve"); // los tokens no se anuncian uno a uno
    expect(screen.getByRole("button", { name: "Escribiendo…" })).toBeDisabled();

    stream.push(token("cada plato."));
    stream.push(citation());
    stream.push(done());
    stream.close();
    await inChat().findByText("Vajilla y cristalería");
    expect(announcement()).toContain("Envuelve cada plato.");
    expect(inChat().getByText("Fuentes")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled(); // borrador vacío
  });

  it("muestra una sola vez cada fuente", async () => {
    chatReturns(() => sse(token("Ok"), citation("a", "Doc A"), citation("a", "Doc A"), citation("b", "Doc B"), done()));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "pregunta");
    await inChat().findByText("Doc B");
    expect(inChat().getAllByText("Doc A")).toHaveLength(1);
  });

  it("mientras responde no admite otro envío", async () => {
    const stream = controlled();
    chatReturns(() => stream.response);
    renderChat();
    const { user } = await openPanel();
    await ask(user, "primera");
    await user.type(screen.getByLabelText("Tu mensaje"), "segunda{Enter}");
    expect(bodies).toHaveLength(1);
    stream.close();
  });

  it("la segunda pregunta reenvía el historial y recorta las respuestas largas a 1000 caracteres", async () => {
    const long = "x".repeat(2500);
    chatReturns(() => sse(token(long), done()));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "primera");
    await screen.findByRole("group", { name: "Valorar la respuesta" });
    await ask(user, "segunda");
    await waitFor(() => expect(bodies).toHaveLength(2));
    const sent = bodies[1]?.messages ?? [];
    expect(sent.map((m) => m.role)).toEqual(["user", "assistant", "user"]);
    expect(sent[1]?.content).toHaveLength(1000);
    expect(sent.every((m) => m.content.length <= 1000)).toBe(true);
  });

  it("limita el historial a 20 mensajes", async () => {
    chatReturns(() => sse(token("r"), done()));
    renderChat();
    const { user } = await openPanel();
    for (let n = 0; n < 12; n++) {
      await ask(user, `pregunta ${n}`);
      await waitFor(() => expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled());
      await waitFor(() => expect(bodies).toHaveLength(n + 1));
      await screen.findAllByRole("group", { name: "Valorar la respuesta" });
    }
    expect(bodies.at(-1)?.messages).toHaveLength(20);
    expect(bodies.at(-1)?.messages.at(-1)?.content).toBe("pregunta 11");
  });
});

describe("contexto de pantalla", () => {
  const Field = ({ id = "move_date", label = "Fecha (opcional)" }: { id?: string; label?: string }) => (
    <label>
      {label}
      <input data-help-id={id} />
    </label>
  );

  it("envía el campo enfocado por última vez y lo muestra para poder quitarlo", async () => {
    chatReturns(() => sse(token("ok"), done()));
    nav.pathname = "/moves";
    renderChat(<Field />);
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "Abrir asistente" });
    await user.click(screen.getByLabelText("Fecha (opcional)"));
    await openPanel(user);
    expect(screen.getByText(/Pregunta sobre el campo/)).toHaveTextContent("Fecha (opcional)");
    await ask(user, "¿Qué pongo aquí?");
    await inChat().findByText("ok");
    expect(bodies[0]?.screen_context).toEqual({ route: "/moves", field_id: "move_date", move_id: null });
  });

  it("el usuario puede quitar el campo seleccionado", async () => {
    chatReturns(() => sse(token("ok"), done()));
    nav.pathname = "/moves";
    renderChat(<Field />);
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "Abrir asistente" });
    await user.click(screen.getByLabelText("Fecha (opcional)"));
    await openPanel(user);
    await user.click(screen.getByRole("button", { name: "Quitar el campo seleccionado" }));
    expect(screen.queryByText(/Pregunta sobre el campo/)).toBeNull();
    await ask(user, "hola");
    await inChat().findByText("ok");
    expect(bodies[0]?.screen_context.field_id).toBeNull();
  });

  it("un id que la ruta no conoce no se envía (el desfase se detecta en tests, no con un 422)", async () => {
    chatReturns(() => sse(token("ok"), done()));
    nav.pathname = "/moves";
    renderChat(<Field id="login_email" />);
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "Abrir asistente" });
    await user.click(screen.getByLabelText("Fecha (opcional)"));
    await openPanel(user);
    await ask(user, "hola");
    await inChat().findByText("ok");
    expect(bodies[0]?.screen_context.field_id).toBeNull();
  });

  it("enfocar un control sin ayuda olvida el campo anterior", async () => {
    nav.pathname = "/moves";
    renderChat(
      <>
        <Field />
        <label>
          Otro
          <input />
        </label>
      </>,
    );
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "Abrir asistente" });
    await user.click(screen.getByLabelText("Fecha (opcional)"));
    await user.click(screen.getByLabelText("Otro"));
    await openPanel(user);
    expect(screen.queryByText(/Pregunta sobre el campo/)).toBeNull();
  });

  it("convierte la ruta real en plantilla sin ids y envía el move_id aparte", async () => {
    chatReturns(() => sse(token("ok"), done()));
    nav.pathname = `/moves/${MOVE}/rooms/${ROOM}`;
    renderChat();
    const { user } = await openPanel();
    await ask(user, "¿Qué hay aquí?");
    await inChat().findByText("ok");
    expect(bodies[0]?.screen_context).toEqual({
      route: "/moves/[id]/rooms/[roomId]",
      field_id: null,
      move_id: MOVE,
    });
    expect(JSON.stringify(bodies[0])).not.toContain(ROOM);
  });
});

describe("feedback", () => {
  it("el 👍 envía solo valoración, ruta y message_id, y queda marcado", async () => {
    chatReturns(() => sse(token("ok"), done("6f0c2a8e-5f4b-4a53-9b43-2d8f6f7a3333")));
    let sent: unknown;
    server.use(
      http.post(FEEDBACK, async ({ request }) => {
        sent = await request.json();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    nav.pathname = "/moves";
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    const up = await screen.findByRole("button", { name: "Respuesta útil" });
    await user.click(up);
    await waitFor(() => expect(up).toHaveAttribute("aria-pressed", "true"));
    expect(sent).toEqual({ message_id: "6f0c2a8e-5f4b-4a53-9b43-2d8f6f7a3333", rating: "up", route: "/moves" });
    expect(screen.getByRole("button", { name: "Respuesta no útil" })).toHaveAttribute("aria-pressed", "false");
    expect(announcement()).toContain("Gracias por tu valoración.");
  });

  it("si el servidor falla, la valoración se deshace y se avisa", async () => {
    chatReturns(() => sse(token("ok"), done()));
    server.use(http.post(FEEDBACK, () => HttpResponse.json(errorBody("INTERNAL_ERROR"), { status: 500 })));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    const down = await screen.findByRole("button", { name: "Respuesta no útil" });
    await user.click(down);
    await waitFor(() => expect(announcement()).toContain("No se ha podido enviar la valoración."));
    expect(down).toHaveAttribute("aria-pressed", "false");
  });

  it("no hay botones de valoración en una respuesta con error", async () => {
    chatReturns(() => HttpResponse.json(errorBody("ASSISTANT_UNAVAILABLE"), { status: 503 }));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText(/no está disponible ahora mismo/);
    expect(screen.queryByRole("group", { name: "Valorar la respuesta" })).toBeNull();
  });
});

describe("errores y límites (mensajes propios, nunca el texto del servidor)", () => {
  const cases: Array<[string, number, string, RegExp]> = [
    ["ASSISTANT_UNAVAILABLE", 503, "", /no está disponible ahora mismo/],
    ["ASSISTANT_CAPACITY_REACHED", 429, "", /al máximo por hoy/],
    ["VALIDATION_ERROR", 422, "", /no sea demasiado largo/],
  ];
  it.each(cases)("%s", async (code, status, _h, message) => {
    chatReturns(() => HttpResponse.json(errorBody(code), { status }));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText(message);
    expect(screen.queryByText("texto crudo del servidor")).toBeNull();
    expect(announcement()).toMatch(message);
    expect(screen.getByLabelText("Tu mensaje")).toBeEnabled();
  });

  it("el límite por minuto indica la espera y bloquea el envío hasta que pasa", async () => {
    chatReturns(() => HttpResponse.json(errorBody("ASSISTANT_RATE_LIMITED"), { status: 429, headers: { "retry-after": "2" } }));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText(/Estás enviando mensajes muy rápido/);
    expect(await screen.findByText(/Espera [12] s para enviar otro mensaje/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Tu mensaje"), "otra");
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    await waitFor(() => expect(screen.queryByText(/Espera \d s/)).toBeNull(), { timeout: 4000 });
    expect(screen.getByRole("button", { name: "Enviar" })).toBeEnabled();
  });

  it("la cuota diaria agotada deshabilita el chat con un aviso claro", async () => {
    chatReturns(() =>
      HttpResponse.json(
        { error: { code: "QUOTA_EXCEEDED", message: "x", details: { limit: 30, used: 30, resets_at: "2026-10-07T00:00:00Z" } } },
        { status: 429 },
      ),
    );
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    expect((await screen.findAllByText(/Has agotado tus mensajes de hoy/)).length).toBeGreaterThan(0);
    expect(screen.getByLabelText("Tu mensaje")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
  });

  it("un asistente no habilitado deshabilita el chat", async () => {
    chatReturns(() => HttpResponse.json(errorBody("ASSISTANT_NOT_ENABLED"), { status: 403 }));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    expect((await screen.findAllByText(/no está habilitado para tu cuenta/)).length).toBeGreaterThan(0);
    expect(screen.getByLabelText("Tu mensaje")).toBeDisabled();
  });

  it("sin conexión muestra el aviso de red", async () => {
    server.use(http.post(CHAT, () => HttpResponse.error()));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText(/No se puede conectar con el servidor/);
  });

  it("un error en mitad del stream conserva el texto recibido y avisa", async () => {
    chatReturns(() =>
      sse(token("Empiezo a respon"), 'event: error\ndata: {"code":"ASSISTANT_UNAVAILABLE","message":"crudo"}\n\n'),
    );
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText(/no está disponible ahora mismo/);
    expect(inChat().getByText("Empiezo a respon")).toBeInTheDocument();
    expect(screen.queryByText("crudo")).toBeNull();
  });

  it("una conexión cortada sin evento final se avisa como interrumpida", async () => {
    chatReturns(() => sse(token("a medias")));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText(/La respuesta se ha interrumpido/);
    expect(inChat().getByText("a medias")).toBeInTheDocument();
  });

  it("tras un error se puede volver a preguntar y el historial no incluye la respuesta fallida", async () => {
    let calls = 0;
    chatReturns(() => (++calls === 1 ? HttpResponse.json(errorBody("ASSISTANT_UNAVAILABLE"), { status: 503 }) : sse(token("ya sí"), done())));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "primera");
    await inChat().findByText(/no está disponible ahora mismo/);
    await ask(user, "segunda");
    await inChat().findByText("ya sí");
    expect(bodies[1]?.messages.map((m) => m.content)).toEqual(["primera", "segunda"]);
  });
});

describe("conversación efímera (AC-10)", () => {
  it("«Nueva conversación» vacía el historial y cancela lo que esté en curso", async () => {
    const stream = controlled();
    let aborted = false;
    server.use(
      http.post(CHAT, ({ request }) => {
        request.signal.addEventListener("abort", () => (aborted = true));
        return stream.response;
      }),
    );
    renderChat();
    const { user } = await openPanel();
    await ask(user, "primera");
    stream.push(token("a medias"));
    await inChat().findByText("a medias");
    await user.click(screen.getByRole("button", { name: "Nueva conversación" }));
    expect(screen.queryByText("a medias")).toBeNull();
    expect(inChat().getByText(/Pregúntame sobre tu mudanza/)).toBeInTheDocument();
    expect(screen.getByLabelText("Tu mensaje")).toBeEnabled();
    await waitFor(() => expect(aborted).toBe(true));
  });

  it("al cerrar sesión se borra la conversación y al volver a entrar está vacía", async () => {
    chatReturns(() => sse(token("secreto"), done()));
    server.use(http.post(`${ORIGIN}/api/v1/auth/login`, () => HttpResponse.json(TOKEN)));
    const { app } = renderChat();
    const { user } = await openPanel();
    await ask(user, "mi pregunta");
    await inChat().findByText("secreto");

    await act(async () => app.session.expire());
    await waitFor(() => expect(screen.queryByRole("button", { name: /asistente/i })).toBeNull());
    expect(screen.queryByText("secreto")).toBeNull();

    await act(async () => {
      await app.session.login("ana@example.com", "contraseña-larga-123");
    });
    await user.click(await screen.findByRole("button", { name: "Abrir asistente" }));
    expect(screen.queryByText("secreto")).toBeNull();
    expect(screen.queryByText("mi pregunta")).toBeNull();
    expect(inChat().getByText(/Pregúntame sobre tu mudanza/)).toBeInTheDocument();
  });

  it("no escribe en localStorage, sessionStorage ni cookies", async () => {
    chatReturns(() => sse(token("hola"), done()));
    const local = vi.spyOn(Storage.prototype, "setItem");
    const cookies = vi.spyOn(document, "cookie", "set");
    renderChat();
    const { user } = await openPanel();
    await ask(user, "pregunta con datos");
    await inChat().findByText("hola");
    expect(local).not.toHaveBeenCalled();
    expect(cookies).not.toHaveBeenCalled();
    expect(JSON.stringify({ ...window.localStorage, ...window.sessionStorage })).not.toContain("pregunta con datos");
  });
});

describe("la respuesta del modelo nunca ejecuta HTML", () => {
  it("muestra como texto las etiquetas y no crea enlaces peligrosos", async () => {
    chatReturns(() =>
      sse(
        token('<img src=x onerror="alert(1)"> [pulsa](javascript:alert(1)) <script>alert(2)</script> **negrita**'),
        done(),
      ),
    );
    const { container } = renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText("negrita");
    expect(container.ownerDocument.querySelector("img, script, a[href^='javascript']")).toBeNull();
    expect(inChat().getByText(/<img src=x onerror/)).toBeInTheDocument();
  });
});

// --- Herramientas de lectura (spec 07b §10.6, §11, AC-09, AC-14) ---

const status = (tool: string, label: string, state: "running" | "done" | "failed") =>
  `event: tool_status\ndata: ${JSON.stringify({ tool, label, state })}\n\n`;
const running = (label = "Consultando tus habitaciones…", tool = "list_rooms") =>
  status(tool, label, "running");
const consulted = (label = "Habitaciones consultadas", tool = "list_rooms") =>
  status(tool, label, "done");

describe("estado de las consultas a los datos", () => {
  it("muestra TEXTO visible mientras consulta, y lo resume al terminar", async () => {
    const stream = controlled();
    chatReturns(() => stream.response);
    renderChat();
    const { user } = await openPanel();
    await ask(user, "¿Qué tengo en el salón?");
    stream.push(running());
    expect(await inChat().findByText("Consultando tus habitaciones…")).toBeVisible();
    // no es solo un indicador: el texto está en el DOM y el punto decorativo se oculta a los lectores
    expect(document.querySelector('[aria-hidden="true"].motion-safe\\:animate-pulse')).not.toBeNull();
    expect(inChat().queryByText("Escribiendo…")).toBeNull();

    stream.push(consulted());
    stream.push(token("Tienes un salón."));
    stream.push(done());
    stream.close();
    await inChat().findByText("Tienes un salón.");
    expect(inChat().queryByText("Consultando tus habitaciones…")).toBeNull();
    expect(inChat().getByText(/Consultado en tus datos: Habitaciones consultadas/)).toBeVisible();
  });

  it("anuncia solo los cambios de estado, sin repetirlos ni saturar", async () => {
    const stream = controlled();
    chatReturns(() => stream.response);
    renderChat();
    const { user } = await openPanel();
    await ask(user, "resumen");
    const heard: string[] = [];
    const watcher = new MutationObserver(() => {
      const text = announcement().replace(/^\|/, "");
      if (text && heard.at(-1) !== text) heard.push(text);
    });
    watcher.observe(document.body, { subtree: true, childList: true, characterData: true });

    stream.push(running());
    await inChat().findByText("Consultando tus habitaciones…");
    stream.push(running()); // el mismo estado otra vez: no se vuelve a anunciar
    stream.push(consulted()); // terminar bien no se anuncia: lo cubre la respuesta
    stream.push(running("Consultando tus cajas…", "list_boxes"));
    await inChat().findByText("Consultando tus cajas…");
    stream.push(token("Dos habitaciones y una caja."));
    stream.push(done());
    stream.close();
    await inChat().findByText("Dos habitaciones y una caja.");
    watcher.disconnect();

    expect(heard.filter((t) => t === "Consultando tus habitaciones…")).toHaveLength(1);
    expect(heard).not.toContain("Habitaciones consultadas");
    expect(heard).toContain("Consultando tus cajas…");
    expect(announcement()).toContain("Dos habitaciones y una caja."); // al final, la respuesta entera
  });

  it.each([
    ["get_move_overview", "Consultando tu panorama de mudanza…", "Panorama de mudanza consultado"],
    ["list_checklist_tasks", "Revisando tu checklist…", "Checklist consultado"],
    ["get_upcoming_tasks", "Buscando tareas próximas…", "Tareas próximas consultadas"],
    ["get_task_details", "Consultando el detalle de la tarea…", "Detalle de la tarea consultado"],
    ["search_checklist_tasks", "Buscando en tu checklist…", "Búsqueda en tu checklist realizada"],
  ])("test_ac15_%s: la etiqueta en español es texto visible y se anuncia con aria-live", async (tool, label, doneLabel) => {
    const stream = controlled();
    chatReturns(() => stream.response);
    renderChat();
    const { user } = await openPanel();
    await ask(user, "¿Qué me toca esta semana?");
    const heard: string[] = [];
    const watcher = new MutationObserver(() => {
      const text = announcement().replace(/^\|/, "");
      if (text && heard.at(-1) !== text) heard.push(text);
    });
    watcher.observe(document.body, { subtree: true, childList: true, characterData: true });
    stream.push(running(label, tool));
    expect(await inChat().findByText(label)).toBeVisible();
    stream.push(consulted(doneLabel, tool));
    stream.push(token("Te toca esto."));
    stream.push(done());
    stream.close();
    await inChat().findByText("Te toca esto.");
    watcher.disconnect();
    expect(heard).toContain(label);
    expect(inChat().getByText(new RegExp(`Consultado en tus datos: ${doneLabel}`))).toBeVisible();
  });

  it("una consulta fallida se anuncia y se muestra, y la respuesta sigue", async () => {
    chatReturns(() =>
      sse(
        running("Consultando tus cajas…", "list_boxes"),
        status("list_boxes", "No se pudieron consultar tus cajas", "failed"),
        token("No he podido ver tus cajas ahora."),
        done(),
      ),
    );
    renderChat();
    const { user } = await openPanel();
    await ask(user, "¿qué cajas tengo?");
    await inChat().findByText("No he podido ver tus cajas ahora.");
    expect(inChat().getByText("No se pudieron consultar tus cajas")).toBeVisible();
    expect(inChat().queryByText(/Consultado en tus datos/)).toBeNull();
  });

  it("varias herramientas se resumen una vez cada una, en el orden en que se consultaron", async () => {
    chatReturns(() =>
      sse(
        running(),
        consulted(),
        running("Consultando tus cajas…", "list_boxes"),
        status("list_boxes", "Cajas consultadas", "done"),
        running(),
        consulted(),
        token("Listo."),
        done(),
      ),
    );
    renderChat();
    const { user } = await openPanel();
    await ask(user, "resumen");
    expect(
      await inChat().findByText("Consultado en tus datos: Habitaciones consultadas · Cajas consultadas"),
    ).toBeVisible();
  });

  it("nunca muestra argumentos ni resultados: solo el texto de la etiqueta fija", async () => {
    chatReturns(() =>
      sse(
        // aunque el servidor enviara campos de más, el cliente solo conserva tool/label/state
        `event: tool_status\ndata: ${JSON.stringify({ tool: "list_rooms", label: "Consultando tus habitaciones…", state: "running", args: { room_id: "SECRETO" }, result: "SECRETO" })}\n\n`,
        consulted(),
        token("Hecho."),
        done(),
      ),
    );
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText("Hecho.");
    expect(document.body.textContent).not.toContain("SECRETO");
  });

  it("ignora un tool_status con un estado inventado", async () => {
    chatReturns(() => sse(status("list_rooms", "Hackeado", "raro" as never), token("Normal."), done()));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    await inChat().findByText("Normal.");
    expect(document.body.textContent).not.toContain("Hackeado");
  });
});

describe("preguntas sugeridas", () => {
  it("son botones reales con nombre, visibles solo con el panel vacío", async () => {
    chatReturns(() => sse(token("ok"), done()));
    renderChat();
    await openPanel();
    const chips = within(screen.getByRole("list", { name: "Preguntas sugeridas" })).getAllByRole("button");
    expect(chips.map((c) => c.textContent)).toEqual([
      "¿Qué habitaciones tengo?",
      "¿Por qué salen tantas cajas?",
      "¿Qué tengo de frágil?",
      "¿Cómo empaqueto la vajilla?",
      "¿Qué me toca hacer esta semana?",
      "¿Cuánto llevo hecho de mi checklist?",
    ]);
    expect(chips.every((c) => c.tagName === "BUTTON" && c.getAttribute("type") === "button")).toBe(true);
  });

  it("test_ac15_six_chips_have_unique_accessible_names_a_logical_tab_order_and_wrap_on_small_screens", async () => {
    chatReturns(() => sse(token("ok"), done()));
    renderChat();
    const { user } = await openPanel();
    const list = screen.getByRole("list", { name: "Preguntas sugeridas" });
    const chips = within(list).getAllByRole("button");
    expect(chips).toHaveLength(6);
    expect(new Set(chips.map((c) => c.getAttribute("aria-label") ?? c.textContent)).size).toBe(6);
    // 14l: las sugerencias van en columna (antes flex-wrap); ningún chip desborda el panel: el texto largo salta de línea
    expect(list.className).toContain("flex-col");
    for (const chip of chips) expect(chip.closest("li")).toHaveClass("max-w-full");
    expect(screen.getByRole("list", { name: "Conversación" }).className).toContain("overflow-y-auto");
    // orden de tabulación = orden visual: de la última sugerida hacia atrás con Mayús+Tab
    screen.getByRole("textbox", { name: "Tu mensaje" }).focus();
    const seen: (string | null)[] = [];
    for (let n = 0; n < 6; n++) {
      await user.tab({ shift: true });
      seen.unshift(document.activeElement?.textContent ?? null);
    }
    expect(seen).toEqual(chips.map((c) => c.textContent));
  });

  it("test_ac15_the_checklist_chips_are_sent_as_ordinary_messages_with_the_current_screen", async () => {
    chatReturns(() => sse(token("Te toca esto."), done()));
    renderChat();
    const { user } = await openPanel();
    await user.click(screen.getByRole("button", { name: "¿Qué me toca hacer esta semana?" }));
    await inChat().findByText("Te toca esto.");
    expect(bodies[0]?.messages).toEqual([{ role: "user", content: "¿Qué me toca hacer esta semana?" }]);
    expect(bodies[0]?.screen_context.route).toBeTruthy();
  });

  it("al pulsar una se envía como un mensaje normal y desaparecen", async () => {
    chatReturns(() => sse(token("Tienes dos."), done()));
    renderChat();
    const { user } = await openPanel();
    await user.click(screen.getByRole("button", { name: "¿Por qué salen tantas cajas?" }));
    await inChat().findByText("Tienes dos.");
    expect(bodies[0]?.messages).toEqual([{ role: "user", content: "¿Por qué salen tantas cajas?" }]);
    expect(screen.queryByRole("list", { name: "Preguntas sugeridas" })).toBeNull();
  });

  it("se manejan solo con teclado: Tab hasta ellas y Enter o Espacio", async () => {
    chatReturns(() => sse(token("Respuesta."), done()));
    renderChat();
    const { user } = await openPanel();
    const first = screen.getByRole("button", { name: "¿Qué habitaciones tengo?" });
    // desde el campo de mensaje, Tab atrás recorre el orden lógico del panel hasta llegar a las sugeridas
    for (let n = 0; n < 12 && document.activeElement !== first; n++) await user.tab({ shift: true });
    expect(first).toHaveFocus();
    await user.keyboard("{Enter}");
    await inChat().findByText("Respuesta.");
    expect(bodies[0]?.messages[0]?.content).toBe("¿Qué habitaciones tengo?");
  });

  it("con el chat bloqueado (cuota agotada) las sugerencias no se pueden usar", async () => {
    chatReturns(() => HttpResponse.json(errorBody("ASSISTANT_NOT_ENABLED"), { status: 403 }));
    renderChat();
    const { user } = await openPanel();
    await user.click(screen.getByRole("button", { name: "¿Qué tengo de frágil?" }));
    await screen.findAllByText(/no está habilitado para tu cuenta/);
    await user.click(screen.getByRole("button", { name: "Nueva conversación" }));
    for (const chip of within(screen.getByRole("list", { name: "Preguntas sugeridas" })).getAllByRole("button")) {
      expect(chip).toBeDisabled();
    }
  });

  it("el panel con las sugerencias y una consulta en curso pasa axe", async () => {
    const stream = controlled();
    chatReturns(() => stream.response);
    renderChat();
    const { user } = await openPanel();
    expect(await seriousViolations(document.body)).toEqual([]);
    await user.click(screen.getByRole("button", { name: "¿Qué habitaciones tengo?" }));
    stream.push(running());
    await inChat().findByText("Consultando tus habitaciones…");
    expect(await seriousViolations(document.body)).toEqual([]);
    stream.push(consulted());
    stream.push(token("Fin."));
    stream.push(done());
    stream.close();
    await inChat().findByText("Fin.");
    expect(await seriousViolations(document.body)).toEqual([]);
  });
});

describe("rediseño 14l: lanzador, panel y estados", () => {
  it("14l §4.1: el lanzador usa el icono nuevo como fondo CSS decorativo (sin <img>) y conserva su nombre", async () => {
    const { container } = renderChat();
    const launcher = await screen.findByRole("button", { name: "Abrir asistente" });
    const avatar = launcher.querySelector(".assistant-avatar");
    expect(avatar).toHaveAttribute("aria-hidden", "true");
    expect(container.ownerDocument.querySelector("img")).toBeNull();
    expect(launcher).toHaveClass("min-h-11", "rounded-full", "bg-white");
  });

  it("14l §4.2: cabecera con acciones de icono (Nueva conversación y Cerrar) con sus nombres de siempre y ≥ 44 px", async () => {
    renderChat();
    const { panel } = await openPanel();
    for (const name of ["Nueva conversación", "Cerrar"]) {
      const button = within(panel).getByRole("button", { name });
      expect(button.textContent).toBe("");
      expect(button.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
      expect(button).toHaveClass("h-11", "w-11");
    }
    expect(within(panel).getByRole("heading", { level: 2, name: "Asistente de MoveEasy" })).toHaveClass("min-w-0");
    expect(panel).toHaveAttribute("aria-modal", "false"); // la modalidad no cambia
  });

  it("14l §4.2: la valoración usa iconos thumb-up/thumb-down con aria-pressed y no quedan emojis ni «●» en el panel", async () => {
    server.use(http.post(FEEDBACK, () => new HttpResponse(null, { status: 204 })));
    chatReturns(() => sse(token("Hola"), done()));
    renderChat();
    const { user, panel } = await openPanel();
    await ask(user, "hola");
    const up = await screen.findByRole("button", { name: "Respuesta útil" });
    const down = screen.getByRole("button", { name: "Respuesta no útil" });
    for (const b of [up, down]) {
      expect(b.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
      expect(b.textContent).toBe("");
      expect(b).toHaveClass("h-11", "w-11");
    }
    await user.click(down);
    await waitFor(() => expect(down).toHaveAttribute("aria-pressed", "true"));
    expect(down).toHaveClass("aria-pressed:bg-blue-100");
    expect(panel.textContent).not.toMatch(/👍|👎|●/);
  });

  it("14l §4.2: las fuentes son píldoras con icono (mismo contenido) y la burbuja del usuario va a la derecha en azul", async () => {
    chatReturns(() => sse(token("Envuelve"), citation(), done()));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "vajilla");
    await inChat().findByText("Vajilla y cristalería");
    const chip = inChat().getByText("Vajilla y cristalería").closest("li") as HTMLElement;
    expect(chip).toHaveClass("rounded-full", "bg-blue-100");
    expect(chip.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
    const mine = inChat().getByText("vajilla", { selector: "p" }).closest("li") as HTMLElement;
    expect(mine).toHaveClass("ml-auto", "bg-blue-800", "text-white");
  });

  it("14l §4.3: «Escribiendo…» con puntos CSS decorativos y envío con su nombre «Escribiendo…» deshabilitado", async () => {
    const stream = controlled();
    chatReturns(() => stream.response);
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    const typing = await inChat().findByText("Escribiendo…", { selector: "p" });
    expect(typing).toHaveAttribute("aria-hidden", "true");
    expect(typing.querySelectorAll("span.rounded-full")).toHaveLength(3);
    expect(typing.querySelector(".motion-safe\\:animate-pulse")).not.toBeNull(); // respeta prefers-reduced-motion
    expect(screen.getByRole("button", { name: "Escribiendo…" })).toBeDisabled();
    stream.push(token("ok"));
    stream.push(done());
    stream.close();
    await inChat().findByText("ok");
  });

  it("14l §4.3: el error por código y la espera por límite llevan icono y color de aviso, sin depender solo del color", async () => {
    chatReturns(() => HttpResponse.json(errorBody("ASSISTANT_RATE_LIMITED"), { status: 429, headers: { "retry-after": "2" } }));
    renderChat();
    const { user } = await openPanel();
    await ask(user, "hola");
    const error = (await inChat().findByText(/Estás enviando mensajes muy rápido/)).closest("p") as HTMLElement;
    expect(error).toHaveClass("bg-danger-soft", "text-danger");
    expect(error.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
    const wait = (await screen.findByText(/Espera [12] s para enviar otro mensaje/)).closest("p") as HTMLElement;
    expect(wait).toHaveClass("bg-warn-soft", "text-warn");
    expect(wait.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
    expect(screen.queryByRole("button", { name: /reintentar/i })).toBeNull(); // no existe hoy
  });

  it("14l §4.2: la entrada conserva su etiqueta «Tu mensaje» (solo para lectores), el campo y el botón de enviar de icono de 48 px", async () => {
    renderChat();
    const { panel } = await openPanel();
    const field = within(panel).getByLabelText("Tu mensaje");
    expect(field).toHaveClass("min-h-12", "rounded-xl");
    expect(within(panel).getByText("Tu mensaje", { selector: "label" })).toHaveClass("sr-only");
    const send = within(panel).getByRole("button", { name: "Enviar" });
    expect(send).toHaveClass("h-12", "w-12", "bg-blue-800");
    expect(send.textContent).toBe("");
    expect(within(panel).getByText("No incluyas datos personales")).toBeInTheDocument();
  });
});
