"use client";

import { useId, useState } from "react";

import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import type { PlannerItem, PlannerStatus } from "@/lib/api/types";
import {
  APP_LINKS,
  DUE_DATE_MESSAGES,
  formatDate,
  MAX_NOTE,
  STATUS_LABELS,
  URGENCY_LABELS,
  validateDueDate,
  type DueProblem,
} from "@/lib/planner/planner";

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
  const link = item.app_link ? `/moves/${encodeURIComponent(moveId)}/packing` : null;
  const noteChanged = note !== item.note;

  function reschedule() {
    const problem = validateDueDate(due, moveDate);
    setDueProblem(problem);
    if (!problem) actions.reschedule(due);
  }

  return (
    <li className="space-y-2 rounded border border-slate-300 bg-white p-3" aria-busy={busy || undefined}>
      <div className="flex items-start gap-3">
        <input
          id={`${uid}-hecha`}
          type="checkbox"
          checked={done}
          disabled={busy}
          onChange={(e) => actions.setStatus(e.target.checked ? "done" : "pending")}
          aria-describedby={`${uid}-info`}
          className="mt-1 h-5 w-5 shrink-0"
        />
        <div className="min-w-0 flex-1 space-y-1">
          <label htmlFor={`${uid}-hecha`} className={`block font-medium ${done ? "line-through" : ""}`}>
            {item.title}
          </label>
          <p id={`${uid}-info`} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-800">
            <span>
              Fecha límite: <time dateTime={item.due_date}>{formatDate(item.due_date)}</time>
            </span>
            {item.status !== "pending" ? <strong>{STATUS_LABELS[item.status]}</strong> : null}
            {urgency ? (
              <strong className={item.urgency === "overdue" ? "text-red-800" : undefined}>
                <span aria-hidden="true">{urgency.icon} </span>
                {urgency.text}
              </strong>
            ) : null}
            {item.compressed ? <span>Ajustada por poco margen</span> : null}
            {item.due_date_overridden ? <span>Reprogramada</span> : null}
            {item.is_custom ? <span>Tarea propia</span> : null}
          </p>
          {item.description ? <p className="text-sm text-slate-700">{item.description}</p> : null}
          {item.note ? <p className="text-sm text-slate-900">Nota: {item.note}</p> : null}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 pl-8 text-sm">
        {item.assistant_prompt && actions.ask ? (
          <button
            type="button"
            onClick={() => actions.ask?.(item.assistant_prompt as string)}
            aria-label={`Preguntar al asistente sobre: ${item.title}`}
            className="rounded border border-blue-800 px-3 py-1 text-blue-900 hover:bg-blue-50"
          >
            Preguntar al asistente
          </button>
        ) : null}
        {link && item.app_link ? (
          <Link href={link} className="rounded border border-slate-600 px-3 py-1 text-blue-900 underline hover:bg-slate-100">
            {APP_LINKS[item.app_link] ?? "Abrir"}
          </Link>
        ) : null}
        {item.status === "skipped" ? (
          <button type="button" disabled={busy} onClick={() => actions.setStatus("pending")} className="rounded border border-slate-600 px-3 py-1 hover:bg-slate-100 disabled:cursor-not-allowed">
            Recuperar tarea
          </button>
        ) : item.status === "pending" ? (
          <button type="button" disabled={busy} onClick={() => actions.setStatus("skipped")} aria-label={`Omitir: ${item.title}`} className="rounded border border-slate-600 px-3 py-1 hover:bg-slate-100 disabled:cursor-not-allowed">
            Omitir
          </button>
        ) : null}
        {item.is_custom ? (
          <button type="button" disabled={busy} onClick={actions.remove} aria-label={`Borrar tarea propia: ${item.title}`} className="rounded border border-red-800 px-3 py-1 text-red-900 hover:bg-red-50 disabled:cursor-not-allowed">
            Borrar
          </button>
        ) : null}
      </div>

      <details className="pl-8">
        <summary className="cursor-pointer text-sm font-medium text-blue-900">Nota y fecha</summary>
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
              className="block w-full rounded border border-slate-500 bg-white px-3 py-2"
            />
            <div className="flex items-center justify-between gap-2">
              <span id={`${uid}-nota-cuenta`} className="text-xs text-slate-700">
                {[...note].length} de {MAX_NOTE} caracteres
              </span>
              <button
                type="button"
                disabled={busy || !noteChanged}
                onClick={() => actions.saveNote(note)}
                className="rounded border border-slate-600 px-3 py-1 text-sm hover:bg-slate-100 disabled:cursor-not-allowed disabled:text-slate-600"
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
                className="rounded border border-slate-500 bg-white px-3 py-2"
              />
              <button type="button" disabled={busy || due === item.due_date} onClick={reschedule} className="rounded border border-slate-600 px-3 py-1 text-sm hover:bg-slate-100 disabled:cursor-not-allowed disabled:text-slate-600">
                Cambiar fecha
              </button>
              {item.due_date_overridden ? (
                <button type="button" disabled={busy} onClick={actions.resetDate} className="rounded border border-slate-600 px-3 py-1 text-sm hover:bg-slate-100 disabled:cursor-not-allowed">
                  Restablecer fecha
                </button>
              ) : null}
            </div>
            {dueProblem ? (
              <p id={`${uid}-fecha-error`} className="text-sm text-red-800">
                {DUE_DATE_MESSAGES[dueProblem]}
              </p>
            ) : null}
          </div>
        </div>
      </details>
      {error ? (
        <p role="alert" className="pl-8 text-sm font-medium text-red-800">
          {error}
        </p>
      ) : null}
    </li>
  );
}
