"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { usePathname } from "next/navigation";

import { useSession } from "@/features/auth/session-context";
import { parseRoute } from "@/lib/navigation/breadcrumbs";
import { SafeMarkdown } from "@/lib/assistant/markdown";
import { MAX_MESSAGE_CHARS } from "@/lib/assistant/messages";
import { useAssistant, type Turn } from "./assistant-context";
import { SUGGESTED_QUESTIONS } from "./suggestions";
import { Icon } from "@/components/ui/icons";

const BUTTON =
  "min-h-10 rounded border border-slate-600 px-3 py-1 text-sm text-slate-900 hover:bg-slate-100 disabled:cursor-not-allowed disabled:text-slate-600";

/** Segundos que faltan hasta `until` (se actualiza cada segundo mientras haya espera). */
function useCountdown(until: number | null): number {
  const [remaining, setRemaining] = useState(0);
  useEffect(() => {
    const tick = () => setRemaining(until === null ? 0 : Math.max(0, Math.ceil((until - Date.now()) / 1000)));
    tick();
    if (until === null) return;
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [until]);
  return remaining;
}

function TurnView({ turn, onRate }: { turn: Turn; onRate: (rating: "up" | "down") => void }) {
  if (turn.role === "user") {
    return (
      <li className="ml-8 rounded border border-blue-200 bg-blue-50 p-2 text-sm">
        <span className="sr-only">Tú: </span>
        <p className="whitespace-pre-wrap break-words">{turn.content}</p>
      </li>
    );
  }
  const running = turn.tools.find((t) => t.state === "running");
  const consulted = turn.tools.filter((t) => t.state === "done");
  const failed = turn.tools.filter((t) => t.state === "failed");
  return (
    <li className="mr-8 space-y-2 rounded border border-slate-300 bg-white p-2 text-sm">
      <span className="sr-only">Asistente: </span>
      {/* Estado de la consulta a los datos: TEXTO visible (no solo un indicador); la lectura por
          voz la hace la región aria-live del panel, solo al cambiar de estado */}
      {turn.status === "streaming" && running ? (
        <p className="flex items-center gap-2 text-slate-800">
          <span
            aria-hidden="true"
            className="inline-block h-2 w-2 rounded-full bg-blue-800 motion-safe:animate-pulse"
          />
          {running.label}
        </p>
      ) : null}
      {turn.content ? <SafeMarkdown text={turn.content} /> : null}
      {turn.status === "streaming" && !turn.content && !running ? (
        <p aria-hidden="true" className="text-slate-700">
          Escribiendo…
        </p>
      ) : null}
      {failed.map((step) => (
        <p key={step.tool} className="text-red-800">
          {step.label}
        </p>
      ))}
      {turn.notice ? <p className="font-medium text-red-800">{turn.notice}</p> : null}
      {turn.status !== "streaming" && consulted.length > 0 ? (
        <p className="text-xs text-slate-700">
          Consultado en tus datos: {consulted.map((step) => step.label).join(" · ")}
        </p>
      ) : null}
      {turn.citations.length > 0 ? (
        <div>
          <p className="font-medium">Fuentes</p>
          <ul className="list-disc pl-5 text-slate-800">
            {turn.citations.map((c) => (
              <li key={c.documentId}>{c.title}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {turn.status === "done" && turn.messageId ? (
        <div className="flex items-center gap-2" role="group" aria-label="Valorar la respuesta">
          <button
            type="button"
            aria-label="Respuesta útil"
            aria-pressed={turn.rating === "up"}
            onClick={() => onRate("up")}
            className={`${BUTTON} aria-pressed:bg-blue-100`}
          >
            <span aria-hidden="true">👍</span>
          </button>
          <button
            type="button"
            aria-label="Respuesta no útil"
            aria-pressed={turn.rating === "down"}
            onClick={() => onRate("down")}
            className={`${BUTTON} aria-pressed:bg-blue-100`}
          >
            <span aria-hidden="true">👎</span>
          </button>
        </div>
      ) : null}
    </li>
  );
}

export function AssistantWidget() {
  const { state } = useSession();
  const chat = useAssistant();
  // Dentro de un paso de la mudanza hay una barra Anterior/Siguiente fija en móvil (spec 12, §9)
  const inFlow = parseRoute(usePathname()).step !== null;
  const panelId = useId();
  const titleId = useId();
  const hintId = useId();
  const launcher = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const wasOpen = useRef(false);
  const { draft, setDraft } = chat;
  const wait = useCountdown(chat.waitUntil);

  // Foco: al abrir, al campo de mensaje; al cerrar, de vuelta al botón que lo abrió
  useEffect(() => {
    if (chat.open) input.current?.focus();
    else if (wasOpen.current) launcher.current?.focus();
    wasOpen.current = chat.open;
  }, [chat.open]);

  // El panel muestra siempre lo último (sin animación: respeta `prefers-reduced-motion`)
  useEffect(() => {
    if (list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [chat.turns]);

  if (state.status !== "authenticated") return null;

  function submit() {
    const text = draft;
    if (!text.trim() || chat.pending || chat.blocked || wait > 0) return;
    setDraft("");
    void chat.send(text);
    input.current?.focus();
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  const disabled = chat.blocked !== null;
  return (
    <>
      {/* Siempre en el DOM: anuncia la respuesta COMPLETA al terminar, no cada token */}
      <div role="status" aria-live="polite" aria-atomic="true" className="sr-only">
        {chat.announcement}
      </div>
      <button
        ref={launcher}
        type="button"
        aria-expanded={chat.open}
        aria-controls={chat.open ? panelId : undefined}
        onClick={() => (chat.open ? chat.closePanel() : chat.openPanel())}
        className={`fixed ${inFlow ? "bottom-[calc(var(--step-actions-h,5rem)+1rem)] md:bottom-4" : "bottom-4"} right-4 z-30 mb-[var(--bottom-nav-h)] flex min-h-11 items-center gap-2 rounded-full border border-slate-200 bg-white p-1 font-semibold text-blue-950 shadow-lg shadow-blue-950/20 hover:bg-slate-50 lg:pr-5`}
      >
        {/* Avatar decorativo (spec 14d §2.4) como fondo CSS: un <img> rompería la comprobación de que la respuesta del
            modelo nunca crea imágenes. Botón circular en móvil; en escritorio, con la etiqueta */}
        <span className="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-full bg-blue-100">
          <span aria-hidden="true" className="assistant-avatar block h-11 w-11 mix-blend-multiply" />
        </span>
        <span className="sr-only lg:not-sr-only">{chat.open ? "Cerrar asistente" : "Abrir asistente"}</span>
      </button>
      {chat.open ? (
        <section
          id={panelId}
          role="dialog"
          aria-modal="false"
          aria-labelledby={titleId}
          data-assistant-panel
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              chat.closePanel();
            }
          }}
          className={`fixed ${inFlow ? "bottom-[calc(var(--step-actions-h,5rem)+4.5rem)] h-[min(34rem,calc(100vh-var(--step-actions-h,5rem)-8rem))] md:bottom-20 md:h-[min(34rem,calc(100vh-7rem))]" : "bottom-20 h-[min(34rem,calc(100vh-7rem))]"} right-4 z-30 mb-[var(--bottom-nav-h)] flex w-[min(26rem,calc(100vw-2rem))] flex-col rounded border border-slate-400 bg-slate-50 shadow-xl`}
        >
          <header className="flex items-center justify-between gap-2 border-b border-slate-300 p-3">
            <h2 id={titleId} className="text-base font-bold">
              Asistente de MoveEasy
            </h2>
            <div className="flex gap-2">
              <button type="button" onClick={chat.newConversation} className={BUTTON}>
                Nueva conversación
              </button>
              <button type="button" onClick={chat.closePanel} className={BUTTON}>
                Cerrar
              </button>
            </div>
          </header>
          <p id={hintId} className="border-b border-slate-300 bg-amber-50 px-3 py-1 text-sm text-slate-900">
            No incluyas datos personales
          </p>
          <ul ref={list} aria-label="Conversación" aria-live="off" className="flex-1 space-y-3 overflow-y-auto p-3">
            {chat.turns.length === 0 ? (
              <li className="space-y-2 text-sm text-slate-800">
                <p>Pregúntame sobre tu mudanza, el embalaje o cómo usar MoveEasy.</p>
                <ul aria-label="Preguntas sugeridas" className="flex flex-wrap gap-2">
                  {SUGGESTED_QUESTIONS.map((question) => (
                    <li key={question}>
                      <button
                        type="button"
                        disabled={disabled || chat.pending || wait > 0}
                        onClick={() => void chat.send(question)}
                        className="min-h-10 rounded-full border border-blue-800 bg-white px-3 py-1 text-left text-sm text-blue-900 hover:bg-blue-50 disabled:cursor-not-allowed disabled:border-slate-500 disabled:text-slate-600"
                      >
                        {question}
                      </button>
                    </li>
                  ))}
                </ul>
              </li>
            ) : null}
            {chat.turns.map((turn) => (
              <TurnView key={turn.id} turn={turn} onRate={(rating) => void chat.rate(turn.id, rating)} />
            ))}
          </ul>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              submit();
            }}
            className="space-y-2 border-t border-slate-300 p-3"
          >
            {chat.field ? (
              <p className="flex items-center justify-between gap-2 rounded bg-blue-50 px-2 py-1 text-sm">
                <span>
                  Pregunta sobre el campo: <strong>{chat.field.label}</strong>
                </span>
                <button
                  type="button"
                  onClick={chat.clearField}
                  aria-label="Quitar el campo seleccionado"
                  className="min-h-8 min-w-8 rounded text-slate-900 hover:bg-blue-100"
                >
                  <Icon name="x" className="h-4 w-4" />
                </button>
              </p>
            ) : null}
            {chat.blocked ? <p className="text-sm font-medium text-red-800">{chat.blocked}</p> : null}
            {wait > 0 ? <p className="text-sm text-slate-800">Espera {wait} s para enviar otro mensaje.</p> : null}
            <label htmlFor={`${panelId}-msg`} className="block text-sm font-medium">
              Tu mensaje
            </label>
            <textarea
              id={`${panelId}-msg`}
              ref={input}
              value={draft}
              rows={2}
              maxLength={MAX_MESSAGE_CHARS}
              disabled={disabled}
              aria-describedby={hintId}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={onKeyDown}
              className="block w-full resize-none rounded border border-slate-500 bg-white px-3 py-2 text-slate-900 disabled:bg-slate-100"
            />
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs text-slate-700">Enter envía · Mayús+Enter salto de línea</span>
              <button
                type="submit"
                disabled={disabled || chat.pending || wait > 0 || draft.trim() === ""}
                aria-busy={chat.pending || undefined}
                className="min-h-10 rounded bg-blue-800 px-4 py-2 text-sm font-medium text-white hover:bg-blue-900 disabled:cursor-not-allowed disabled:bg-slate-600"
              >
                {chat.pending ? "Escribiendo…" : "Enviar"}
              </button>
            </div>
          </form>
        </section>
      ) : null}
    </>
  );
}
