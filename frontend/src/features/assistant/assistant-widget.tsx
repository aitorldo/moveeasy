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

/** Botón de icono (spec 14l §4.2): objetivo de 44 px; el nombre accesible es el de siempre (aria-label). */
const ICON_BUTTON = "grid h-11 w-11 place-items-center rounded-xl";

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
      <li className="ml-auto max-w-[82%] rounded-[18px_18px_4px_18px] bg-blue-800 px-4 py-2.5 text-sm font-semibold text-white">
        <span className="sr-only">Tú: </span>
        <p className="whitespace-pre-wrap break-words">{turn.content}</p>
      </li>
    );
  }
  const running = turn.tools.find((t) => t.state === "running");
  const consulted = turn.tools.filter((t) => t.state === "done");
  const failed = turn.tools.filter((t) => t.state === "failed");
  return (
    <li className="mr-auto max-w-[92%] space-y-2 rounded-[18px_18px_18px_4px] border border-line bg-white px-4 py-3 text-[14.5px] leading-normal text-slate-900">
      <span className="sr-only">Asistente: </span>
      {/* Estado de la consulta a los datos: TEXTO visible (no solo un indicador); la lectura por
          voz la hace la región aria-live del panel, solo al cambiar de estado */}
      {turn.status === "streaming" && running ? (
        <p className="flex items-center gap-2 text-slate-700">
          <span
            aria-hidden="true"
            className="inline-block h-2 w-2 rounded-full bg-blue-800 motion-safe:animate-pulse"
          />
          {running.label}
        </p>
      ) : null}
      {turn.content ? <SafeMarkdown text={turn.content} /> : null}
      {turn.status === "streaming" && !turn.content && !running ? (
        <p aria-hidden="true" className="flex items-center gap-2 text-slate-700">
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-blue-800 motion-safe:animate-pulse" />
            <span className="h-2 w-2 rounded-full bg-blue-800 motion-safe:animate-pulse [animation-delay:150ms]" />
            <span className="h-2 w-2 rounded-full bg-blue-800 motion-safe:animate-pulse [animation-delay:300ms]" />
          </span>
          Escribiendo…
        </p>
      ) : null}
      {failed.map((step) => (
        <p key={step.tool} className="flex items-start gap-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />
          {step.label}
        </p>
      ))}
      {turn.notice ? (
        <p className="flex items-start gap-2 rounded-xl bg-danger-soft px-3 py-2 text-sm font-medium text-danger">
          <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />
          {turn.notice}
        </p>
      ) : null}
      {turn.status !== "streaming" && consulted.length > 0 ? (
        <p className="text-xs text-slate-600">Consultado en tus datos: {consulted.map((step) => step.label).join(" · ")}</p>
      ) : null}
      {turn.citations.length > 0 ? (
        <div className="space-y-1">
          <p className="text-sm font-medium text-slate-700">Fuentes</p>
          <ul className="flex flex-wrap gap-2">
            {turn.citations.map((c) => (
              <li key={c.documentId} className="inline-flex items-center gap-1 rounded-full bg-blue-100 px-3 py-1 text-xs font-bold text-blue-900">
                <Icon name="file" className="h-3.5 w-3.5 shrink-0" />
                {c.title}
              </li>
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
            className={`${ICON_BUTTON} border border-line bg-white text-blue-900 hover:bg-blue-100 aria-pressed:border-blue-800 aria-pressed:bg-blue-100`}
          >
            <Icon name="thumb-up" className="h-5 w-5" />
          </button>
          <button
            type="button"
            aria-label="Respuesta no útil"
            aria-pressed={turn.rating === "down"}
            onClick={() => onRate("down")}
            className={`${ICON_BUTTON} border border-line bg-white text-blue-900 hover:bg-blue-100 aria-pressed:border-blue-800 aria-pressed:bg-blue-100`}
          >
            <Icon name="thumb-down" className="h-5 w-5" />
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
        className={`fixed ${inFlow ? "bottom-[calc(var(--step-actions-h,5rem)+1rem)] md:bottom-4" : "bottom-4"} right-4 z-30 mb-[var(--bottom-nav-h)] flex min-h-11 items-center gap-2 rounded-full border border-line bg-white p-1 font-semibold text-blue-950 shadow-lg shadow-blue-950/20 hover:bg-slate-50 lg:pr-5`}
      >
        {/* Icono «robot-casa» (spec 14l §3) como fondo CSS: un <img> rompería la comprobación de que la respuesta del
            modelo nunca crea imágenes. Círculo blanco de 56 px en móvil; en escritorio, avatar de 46 px con la etiqueta */}
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full lg:h-[46px] lg:w-[46px] lg:bg-blue-100">
          <span aria-hidden="true" className="assistant-avatar block h-10 w-10 lg:h-[34px] lg:w-[34px]" />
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
          className={`fixed ${inFlow ? "bottom-[calc(var(--step-actions-h,5rem)+4.5rem)] h-[min(34rem,calc(100vh-var(--step-actions-h,5rem)-8rem))] md:bottom-20 md:h-[min(34rem,calc(100vh-7rem))]" : "bottom-20 h-[min(34rem,calc(100vh-7rem))]"} right-4 z-30 mb-[var(--bottom-nav-h)] flex w-[min(26rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-[22px] border border-blue-200 bg-slate-50 shadow-2xl shadow-blue-950/25`}
        >
          <header className="flex items-center justify-between gap-2 bg-blue-950 px-4 py-3 text-white">
            <div className="flex min-w-0 items-center gap-3">
              <span aria-hidden="true" className="grid h-[46px] w-[46px] shrink-0 place-items-center rounded-full bg-white">
                <span className="assistant-avatar block h-[34px] w-[34px]" />
              </span>
              <h2 id={titleId} className="min-w-0 text-base font-bold">
                Asistente de MoveEasy
              </h2>
            </div>
            <div className="flex shrink-0 gap-1">
              <button type="button" onClick={chat.newConversation} aria-label="Nueva conversación" className={`${ICON_BUTTON} hover:bg-white/10`}>
                <Icon name="plus" className="h-6 w-6" />
              </button>
              <button type="button" onClick={chat.closePanel} aria-label="Cerrar" className={`${ICON_BUTTON} hover:bg-white/10`}>
                <Icon name="x" className="h-6 w-6" />
              </button>
            </div>
          </header>
          <p id={hintId} className="flex items-center gap-2 bg-warn-soft px-4 py-1.5 text-sm text-warn">
            <Icon name="info" className="h-4 w-4 shrink-0" />
            No incluyas datos personales
          </p>
          <ul ref={list} aria-label="Conversación" aria-live="off" className="flex-1 space-y-3 overflow-y-auto p-4">
            {chat.turns.length === 0 ? (
              <li className="space-y-3 text-sm text-slate-800">
                <p className="mr-auto max-w-[92%] rounded-[18px_18px_18px_4px] border border-line bg-white px-4 py-3 text-[14.5px] leading-normal">
                  Pregúntame sobre tu mudanza, el embalaje o cómo usar MoveEasy.
                </p>
                <ul aria-label="Preguntas sugeridas" className="flex flex-col items-start gap-2">
                  {SUGGESTED_QUESTIONS.map((question) => (
                    <li key={question} className="max-w-full">
                      <button
                        type="button"
                        disabled={disabled || chat.pending || wait > 0}
                        onClick={() => void chat.send(question)}
                        className="min-h-11 rounded-full border border-line bg-white px-4 py-2 text-left text-[13px] font-bold text-blue-950 hover:bg-blue-100 disabled:cursor-not-allowed disabled:text-slate-600"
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
            className="space-y-2 border-t border-line bg-white p-3"
          >
            {chat.field ? (
              <p className="flex items-center justify-between gap-2 rounded-xl bg-blue-100 px-3 py-1.5 text-sm text-blue-950">
                <span>
                  Pregunta sobre el campo: <strong>{chat.field.label}</strong>
                </span>
                <button
                  type="button"
                  onClick={chat.clearField}
                  aria-label="Quitar el campo seleccionado"
                  className="grid min-h-8 min-w-8 place-items-center rounded-lg text-blue-950 hover:bg-white/60"
                >
                  <Icon name="x" className="h-4 w-4" />
                </button>
              </p>
            ) : null}
            {chat.blocked ? (
              <p className="flex items-start gap-2 rounded-xl bg-danger-soft px-3 py-2 text-sm font-medium text-danger">
                <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />
                {chat.blocked}
              </p>
            ) : null}
            {wait > 0 ? (
              <p className="flex items-start gap-2 rounded-xl bg-warn-soft px-3 py-2 text-sm text-warn">
                <Icon name="clock" className="mt-0.5 h-4 w-4 shrink-0" />
                Espera {wait} s para enviar otro mensaje.
              </p>
            ) : null}
            <label htmlFor={`${panelId}-msg`} className="sr-only">
              Tu mensaje
            </label>
            <div className="flex items-end gap-2">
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
                className="block min-h-12 w-full resize-none rounded-xl border-[1.5px] border-control-border bg-white px-3 py-2 text-slate-900 disabled:bg-slate-100"
              />
              <button
                type="submit"
                disabled={disabled || chat.pending || wait > 0 || draft.trim() === ""}
                aria-busy={chat.pending || undefined}
                aria-label={chat.pending ? "Escribiendo…" : "Enviar"}
                className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-blue-800 text-white hover:bg-blue-900 disabled:cursor-not-allowed disabled:bg-slate-400"
              >
                <Icon name="arrow-right" className="h-6 w-6" />
              </button>
            </div>
            <p className="text-xs text-slate-600">Enter envía · Mayús+Enter salto de línea</p>
          </form>
        </section>
      ) : null}
    </>
  );
}
