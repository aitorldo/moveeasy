"use client";

import { usePathname } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { useApp, useSession } from "@/features/auth/session-context";
import { ApiError } from "@/lib/api/errors";
import {
  assistantErrorMessage,
  assistantMessage,
  INTERRUPTED_MESSAGE,
  isBlockingCode,
  MAX_HISTORY_MESSAGES,
  MAX_MESSAGE_CHARS,
} from "@/lib/assistant/messages";
import { knownFieldId, screenFromPath } from "@/lib/assistant/route";
import { readAssistantEvents } from "@/lib/assistant/sse";

export type Rating = "up" | "down";

export interface Citation {
  documentId: string;
  title: string;
}

/** Consulta del asistente a los datos del usuario (spec 07b §8): solo etiqueta fija y estado. */
export interface ToolStep {
  tool: string;
  label: string;
  state: "running" | "done" | "failed";
}

export interface Turn {
  id: number;
  role: "user" | "assistant";
  content: string;
  /** Solo respuestas: en curso, terminada, con error o cancelada. */
  status: "streaming" | "done" | "error";
  citations: Citation[];
  /** Herramientas consultadas en esta respuesta (una entrada por herramienta; gana el último estado). */
  tools: ToolStep[];
  messageId?: string;
  rating?: Rating;
  /** Texto de aviso (error) en lugar de, o además de, el contenido. */
  notice?: string;
}

export interface FocusedField {
  id: string;
  label: string;
}

type Action =
  | { type: "reset" }
  | { type: "add"; turns: Turn[] }
  | { type: "patch"; id: number; change: (turn: Turn) => Turn };

function reducer(turns: Turn[], action: Action): Turn[] {
  switch (action.type) {
    case "reset":
      return [];
    case "add":
      return [...turns, ...action.turns];
    case "patch":
      return turns.map((t) => (t.id === action.id ? action.change(t) : t));
  }
}

export interface AssistantValue {
  turns: Turn[];
  open: boolean;
  pending: boolean;
  /** Mensaje si el envío está bloqueado (cuota agotada, asistente no habilitado). */
  blocked: string | null;
  /** Epoch ms hasta el que hay que esperar por el límite por minuto, o `null`. */
  waitUntil: number | null;
  /** Texto para la región `aria-live` (la respuesta completa al terminar, no cada token). */
  announcement: string;
  field: FocusedField | null;
  /** Texto escrito en el campo del chat (el borrador vive aquí para poder precargarlo). */
  draft: string;
  setDraft: (text: string) => void;
  openPanel: () => void;
  /** Abre el panel con una pregunta ya escrita y SIN enviarla: la persona decide si la manda. */
  openWith: (text: string) => void;
  closePanel: () => void;
  send: (text: string) => Promise<void>;
  newConversation: () => void;
  clearField: () => void;
  rate: (turnId: number, rating: Rating) => Promise<void>;
}

const AssistantContext = createContext<AssistantValue | null>(null);

function upsertStep(steps: ToolStep[], step: ToolStep): ToolStep[] {
  const index = steps.findIndex((s) => s.tool === step.tool);
  return index === -1 ? [...steps, step] : steps.map((s, i) => (i === index ? step : s));
}

/** Lo que el servidor admite por mensaje: se recorta el texto de las respuestas largas del modelo. */
function clip(text: string): string {
  return text.length > MAX_MESSAGE_CHARS ? `${text.slice(0, MAX_MESSAGE_CHARS - 1)}…` : text;
}

function describeField(element: Element): FocusedField | null {
  const holder = element.closest("[data-help-id]");
  const id = holder?.getAttribute("data-help-id");
  if (!holder || !id) return null;
  const labels = (holder as HTMLInputElement).labels;
  // Un grupo de opciones (fieldset) se nombra por su leyenda
  const legend = holder.tagName === "FIELDSET" ? holder.querySelector("legend")?.textContent?.trim() : undefined;
  const label = labels?.[0]?.textContent?.trim() || legend || holder.getAttribute("aria-label") || "este campo";
  return { id, label };
}

/**
 * Chat del asistente (spec 07a §10). El historial vive SOLO en memoria: no se escribe en storage ni
 * cookies, se pierde al recargar y se vacía (cancelando lo que esté en curso) al salir del estado
 * «autenticado». El servidor no conserva ningún mensaje.
 */
export function AssistantProvider({ children }: { children: ReactNode }) {
  const { api } = useApp();
  const { state } = useSession();
  const pathname = usePathname();
  const [turns, dispatch] = useReducer(reducer, []);
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const [blocked, setBlocked] = useState<string | null>(null);
  const [waitUntil, setWaitUntil] = useState<number | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [field, setField] = useState<FocusedField | null>(null);
  const abort = useRef<AbortController | null>(null);
  const nextId = useRef(1);
  const turnsRef = useRef<Turn[]>(turns);
  useEffect(() => {
    turnsRef.current = turns;
  });

  const authenticated = state.status === "authenticated";

  const cancel = useCallback(() => {
    abort.current?.abort();
    abort.current = null;
  }, []);

  // Cualquier salida del estado «autenticado» (cierre de sesión, caducidad, otra pestaña) borra la
  // conversación y cancela lo que esté en curso. Se ajusta durante el render, como ProposalProvider.
  const [wasAuthenticated, setWasAuthenticated] = useState(authenticated);
  if (authenticated !== wasAuthenticated) {
    setWasAuthenticated(authenticated);
    if (!authenticated) {
      dispatch({ type: "reset" });
      setOpen(false);
      setPending(false);
      setBlocked(null);
      setWaitUntil(null);
      setAnnouncement("");
      setField(null);
    }
  }
  useEffect(() => {
    if (!authenticated) cancel();
  }, [authenticated, cancel]);
  useEffect(() => cancel, [cancel]);

  // Campo enfocado: el último control con `data-help-id` de ESTA pantalla (se olvida al navegar o
  // al enfocar un control sin ayuda).
  const [fieldPath, setFieldPath] = useState(pathname);
  if (fieldPath !== pathname) {
    setFieldPath(pathname);
    setField(null);
  }
  useEffect(() => {
    function onFocusIn(event: FocusEvent) {
      const target = event.target;
      if (!(target instanceof Element) || target.closest("[data-assistant-panel]")) return;
      const described = describeField(target);
      if (described) setField(described);
      else if (target.matches("input, select, textarea")) setField(null);
    }
    document.addEventListener("focusin", onFocusIn);
    return () => document.removeEventListener("focusin", onFocusIn);
  }, []);

  const send = useCallback(
    async (raw: string) => {
      const text = raw.trim();
      if (!text || pending || blocked || !authenticated) return;
      const screen = screenFromPath(pathname);
      const fieldId = knownFieldId(screen.route, field?.id ?? null);
      const history = turnsRef.current
        .filter((t) => t.content.trim() !== "" && (t.role === "user" || t.status === "done"))
        .map((t) => ({ role: t.role, content: clip(t.content) }));
      const messages = [...history, { role: "user" as const, content: text }].slice(-MAX_HISTORY_MESSAGES);

      const userId = nextId.current++;
      const answerId = nextId.current++;
      dispatch({
        type: "add",
        turns: [
          { id: userId, role: "user", content: text, status: "done", citations: [], tools: [] },
          {
            id: answerId,
            role: "assistant",
            content: "",
            status: "streaming",
            citations: [],
            tools: [],
          },
        ],
      });
      setPending(true);
      setWaitUntil(null);
      setAnnouncement("El asistente está escribiendo…");
      const controller = new AbortController();
      abort.current = controller;
      const patch = (change: (t: Turn) => Turn) => dispatch({ type: "patch", id: answerId, change });
      const fail = (message: string) => {
        patch((t) => ({ ...t, status: "error", notice: message }));
        setAnnouncement(message);
      };

      try {
        const response = await api.assistantChat(
          {
            messages,
            screen_context: { route: screen.route, field_id: fieldId, move_id: screen.moveId },
          },
          controller.signal,
        );
        if (!response.body) throw new ApiError(response.status, "HTTP_ERROR");
        let finished = false;
        let content = "";
        for await (const event of readAssistantEvents(response.body)) {
          if (event.type === "token") {
            content += event.text;
            patch((t) => ({ ...t, content: t.content + event.text }));
          } else if (event.type === "citation") {
            patch((t) =>
              t.citations.some((c) => c.documentId === event.documentId)
                ? t
                : { ...t, citations: [...t.citations, { documentId: event.documentId, title: event.title }] },
            );
          } else if (event.type === "tool_status") {
            const step: ToolStep = { tool: event.tool, label: event.label, state: event.state };
            patch((t) => ({ ...t, tools: upsertStep(t.tools, step) }));
            // Solo cambios de estado, sin repetir: se anuncia al empezar o al fallar, nunca al
            // terminar bien (eso lo cubre la respuesta). Un mismo texto seguido no se vuelve a leer.
            if (step.state !== "done") setAnnouncement(step.label);
          } else if (event.type === "done") {
            finished = true;
            patch((t) => ({ ...t, status: "done", messageId: event.messageId }));
            setAnnouncement(content); // la respuesta completa, una sola vez
          } else if (event.type === "error") {
            finished = true;
            fail(assistantMessage(event.code));
          }
        }
        if (!finished && !controller.signal.aborted) fail(INTERRUPTED_MESSAGE);
      } catch (error) {
        if (controller.signal.aborted) return; // nueva conversación o fin de sesión: nada que mostrar
        fail(assistantErrorMessage(error));
        if (error instanceof ApiError) {
          if (isBlockingCode(error.code)) setBlocked(assistantMessage(error.code));
          if (error.code === "ASSISTANT_RATE_LIMITED" && error.retryAfterSeconds) {
            setWaitUntil(Date.now() + error.retryAfterSeconds * 1000);
          }
        }
      } finally {
        if (abort.current === controller) abort.current = null;
        if (!controller.signal.aborted) setPending(false);
      }
    },
    [api, authenticated, blocked, field, pathname, pending],
  );

  const newConversation = useCallback(() => {
    cancel();
    dispatch({ type: "reset" });
    setPending(false);
    setAnnouncement("");
  }, [cancel]);

  const rate = useCallback(
    async (turnId: number, rating: Rating) => {
      const turn = turnsRef.current.find((t) => t.id === turnId);
      if (!turn?.messageId || turn.rating === rating) return;
      const previous = turn.rating;
      dispatch({ type: "patch", id: turnId, change: (t) => ({ ...t, rating }) });
      try {
        await api.assistantFeedback({
          message_id: turn.messageId,
          rating,
          route: screenFromPath(pathname).route,
        });
        setAnnouncement("Gracias por tu valoración.");
      } catch {
        dispatch({ type: "patch", id: turnId, change: (t) => ({ ...t, rating: previous }) });
        setAnnouncement("No se ha podido enviar la valoración.");
      }
    },
    [api, pathname],
  );

  const value = useMemo<AssistantValue>(
    () => ({
      turns,
      open,
      pending,
      blocked,
      waitUntil,
      announcement,
      field,
      draft,
      setDraft,
      openPanel: () => setOpen(true),
      openWith: (text: string) => {
        setDraft(text.slice(0, MAX_MESSAGE_CHARS));
        setOpen(true);
      },
      closePanel: () => setOpen(false),
      send,
      newConversation,
      clearField: () => setField(null),
      rate,
    }),
    [turns, open, draft, pending, blocked, waitUntil, announcement, field, send, newConversation, rate],
  );
  return <AssistantContext value={value}>{children}</AssistantContext>;
}

/** El chat si hay proveedor (las pantallas pueden usarse sin él, p. ej. en tests aislados). */
export function useOptionalAssistant(): AssistantValue | null {
  return useContext(AssistantContext);
}

export function useAssistant(): AssistantValue {
  const value = useContext(AssistantContext);
  if (!value) throw new Error("useAssistant debe usarse dentro de <AssistantProvider>");
  return value;
}
