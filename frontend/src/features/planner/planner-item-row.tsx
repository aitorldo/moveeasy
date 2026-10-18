"use client";

import { useId, useState } from "react";

import { Icon, type IconName } from "@/components/ui/icons";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import type { PlannerItem, PlannerStatus, PlannerUrgency } from "@/lib/api/types";
import {
  APP_LINKS,
  appLinkHref,
  DUE_DATE_MESSAGES,
  formatDate,
  MAX_NOTE,
  STATUS_LABELS,
  URGENCY_LABELS,
  validateDueDate,
  type DueProblem,
} from "@/lib/planner/planner";

const LINK_ACTION = "inline-flex min-h-11 items-center gap-1 rounded-lg font-semibold text-blue-900 hover:underline";
const SMALL_BTN = "inline-flex min-h-11 items-center rounded-xl border border-control-border bg-white px-3 py-1 text-sm font-semibold text-blue-950 hover:bg-blue-100 disabled:cursor-not-allowed";
const URGENCY_ICONS: Record<PlannerUrgency, IconName> = { overdue: "alert", due_soon: "clock", upcoming: "calendar" };

export interface RowActions {
  setStatus: (status: PlannerStatus) => void;
  saveNote: (note: string) => void;
  reschedule: (date: string) => void;
  resetDate: () => void;
  remove: () => void;
  ask?: (prompt: string) => void;
}

/**
 * Una tarea del checklist (spec 09 §8). La casilla es un `<input type="checkbox">` nativo con su
 * etiqueta; el estado y la urgencia se dicen con texto e icono (nunca solo con el color). Todo el
 * texto de usuario y del catálogo se pinta como texto.
 */
export function PlannerItemRow({
  item,
  moveId,
  moveDate,
  busy,
  error,
  actions,
}: {
  item: PlannerItem;
  moveId: string;
  moveDate: string;
  busy: boolean;
  error?: string | null;
  actions: RowActions;
}) {
  const uid = useId();
  const [note, setNote] = useState(item.note);
  const [due, setDue] = useState(item.due_date);
  const [dueProblem, setDueProblem] = useState<DueProblem | null>(null);
  const done = item.status === "done";
  const urgency = item.urgency ? URGENCY_LABELS[item.urgency] : null;
  const link = appLinkHref(moveId, item.app_link);
  const noteChanged = note !== item.note;

  function reschedule() {
    const problem = validateDueDate(due, moveDate);
    setDueProblem(problem);
    if (!problem) actions.reschedule(due);
  }

  const statusPill = item.status !== "pending" ? STATUS_LABELS[item.status] : null;
  // Un tarea pendiente sin urgencia muestra «Pendiente» (texto de siempre de STATUS_LABELS); con urgencia, la urgencia
  const pendingPill = item.status === "pending" && !urgency ? STATUS_LABELS.pending : null;
  return (
    <li className="border-b border-line py-3 last:border-b-0" aria-busy={busy || undefined}>
      <div className="grid grid-cols-[2.75rem_minmax(0,1fr)_auto] items-center gap-x-1 gap-y-1 md:grid-cols-[2.75rem_minmax(0,1fr)_fit-content(28rem)]">
        <span className="relative col-start-1 row-start-1 grid h-11 w-11 place-items-center md:row-end-3">
          <input
            id={`${uid}-hecha`}
            type="checkbox"
            checked={done}
            disabled={busy}
            onChange={(e) => actions.setStatus(e.target.checked ? "done" : "pending")}
            aria-describedby={`${uid}-info`}
            className="peer absolute inset-0 z-10 m-0 h-full w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
          />
          <span
            aria-hidden="true"
            className="grid h-7 w-7 place-items-center rounded-full border-2 border-slate-300 bg-white text-transparent peer-checked:border-ok peer-checked:bg-ok peer-checked:text-white peer-focus-visible:outline-[3px] peer-focus-visible:outline-offset-2 peer-focus-visible:outline-blue-900"
          >
            <Icon name="check" className="h-4 w-4" />
          </span>
        </span>
        <label
          htmlFor={`${uid}-hecha`}
          className={`col-start-2 col-end-4 row-start-1 min-w-0 break-words font-semibold md:col-end-3 ${done ? "text-slate-600 line-through" : "text-blue-950"}`}
        >
          {item.title}
        </label>
        <p
          id={`${uid}-info`}
          className="col-start-2 row-start-2 flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-slate-600"
        >
          <span>
            <Icon name="calendar" className="mr-1 inline-block h-3.5 w-3.5 align-text-bottom" />
            Fecha límite: <time dateTime={item.due_date}>{formatDate(item.due_date)}</time>
          </span>
          {item.compressed ? <span>Ajustada por poco margen</span> : null}
          {item.due_date_overridden ? <span>Reprogramada</span> : null}
          {item.is_custom ? <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700">Tarea propia</span> : null}
        </p>
        {/* En móvil el contenedor desaparece (display: contents): la píldora va en la línea de la fecha y las acciones en la tercera */}
        <div className="contents md:col-start-3 md:row-start-1 md:row-end-3 md:flex md:flex-wrap md:items-center md:justify-end md:gap-x-4 md:gap-y-1 md:self-center">
        <div className="col-start-3 row-start-2 flex flex-wrap items-center justify-end gap-2 md:col-auto md:row-auto">
          {statusPill ? (
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${done ? "bg-ok-soft text-ok" : "bg-slate-100 text-slate-700"}`}>{statusPill}</span>
          ) : null}
          {pendingPill ? <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">{pendingPill}</span> : null}
          {urgency && item.urgency ? (
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                item.urgency === "overdue" ? "bg-danger-soft text-danger" : item.urgency === "due_soon" ? "bg-warn-soft text-warn" : "bg-blue-100 text-blue-900"
              }`}
            >
              <Icon name={URGENCY_ICONS[item.urgency]} className="h-3.5 w-3.5" />
              {urgency.text}
            </span>
          ) : null}
        </div>
        <div className="col-start-1 col-end-4 row-start-3 flex flex-wrap items-center gap-x-4 gap-y-1 pl-11 text-sm md:col-auto md:row-auto md:justify-end md:pl-0">
          {item.assistant_prompt && actions.ask ? (
            <button
              type="button"
              onClick={() => actions.ask?.(item.assistant_prompt as string)}
              aria-label={`Preguntar al asistente sobre: ${item.title}`}
              className={LINK_ACTION}
            >
              <Icon name="bot" className="h-4 w-4 shrink-0" />
              Preguntar al asistente
            </button>
          ) : null}
          {link && item.app_link ? (
            <Link href={link} className={LINK_ACTION}>
              {APP_LINKS[item.app_link] ?? "Abrir"}
              <Icon name="arrow-right" className="h-4 w-4 shrink-0" />
            </Link>
          ) : null}
          {item.status === "skipped" ? (
            <button type="button" disabled={busy} onClick={() => actions.setStatus("pending")} className={SMALL_BTN}>
              Recuperar tarea
            </button>
          ) : item.status === "pending" ? (
            <button type="button" disabled={busy} onClick={() => actions.setStatus("skipped")} aria-label={`Omitir: ${item.title}`} className={SMALL_BTN}>
              Omitir
            </button>
          ) : null}
          {item.is_custom ? (
            <button type="button" disabled={busy} onClick={actions.remove} aria-label={`Borrar tarea propia: ${item.title}`} className={`${SMALL_BTN} border-danger text-danger hover:bg-danger-soft`}>
              Borrar
            </button>
          ) : null}
        </div>
        </div>
      </div>
      {item.description ? <p className="mt-1 pl-11 text-sm text-slate-600">{item.description}</p> : null}
      {item.note ? <p className="mt-1 pl-11 text-sm text-slate-900">Nota: {item.note}</p> : null}

      <details className="pl-11">
        <summary className="inline-flex min-h-11 cursor-pointer items-center text-sm font-semibold text-blue-900">Nota y fecha</summary>
        <div className="mt-2 space-y-3">
          <div className="space-y-1">
            <label htmlFor={`${uid}-nota`} className="block text-sm font-medium">
              Nota
            </label>
            <textarea
              id={`${uid}-nota`}
              data-help-id="planner_item_note"
              value={note}
              rows={2}
              maxLength={MAX_NOTE}
              onChange={(e) => setNote(e.target.value)}
              aria-describedby={`${uid}-nota-cuenta`}
              className="block w-full rounded-xl border border-control-border bg-white px-3 py-2"
            />
            <div className="flex items-center justify-between gap-2">
              <span id={`${uid}-nota-cuenta`} className="text-xs text-slate-600">
                {[...note].length} de {MAX_NOTE} caracteres
              </span>
              <button
                type="button"
                disabled={busy || !noteChanged}
                onClick={() => actions.saveNote(note)}
                className={`${SMALL_BTN} disabled:text-slate-600`}
              >
                Guardar nota
              </button>
            </div>
          </div>
          <div className="space-y-1">
            <label htmlFor={`${uid}-fecha`} className="block text-sm font-medium">
              Fecha límite
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <input
                id={`${uid}-fecha`}
                data-help-id="planner_item_due_date"
                type="date"
                value={due}
                onChange={(e) => setDue(e.target.value)}
                aria-invalid={dueProblem ? true : undefined}
                aria-describedby={dueProblem ? `${uid}-fecha-error` : undefined}
                className="min-h-11 rounded-xl border border-control-border bg-white px-3 py-2"
              />
              <button type="button" disabled={busy || due === item.due_date} onClick={reschedule} className={`${SMALL_BTN} disabled:text-slate-600`}>
                Cambiar fecha
              </button>
              {item.due_date_overridden ? (
                <button type="button" disabled={busy} onClick={actions.resetDate} className={SMALL_BTN}>
                  Restablecer fecha
                </button>
              ) : null}
            </div>
            {dueProblem ? (
              <p id={`${uid}-fecha-error`} className="text-sm text-danger">
                {DUE_DATE_MESSAGES[dueProblem]}
              </p>
            ) : null}
          </div>
        </div>
      </details>
      {error ? (
        <p role="alert" className="mt-1 pl-11 text-sm font-medium text-danger">
          {error}
        </p>
      ) : null}
    </li>
  );
}
