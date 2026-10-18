"use client";

import { useId, useRef, useState, type FormEvent } from "react";

import { Alert, SubmitButton } from "@/components/form";
import {
  DUE_DATE_MESSAGES,
  MAX_NOTE,
  MAX_TITLE,
  todayIso,
  validateDueDate,
  type DueProblem,
} from "@/lib/planner/planner";

/** «Añadir tarea propia»: título, fecha límite y nota opcional. El servidor sanea y valida. */
export function CustomItemForm({
  moveDate,
  pending,
  error,
  onSubmit,
}: {
  moveDate: string;
  pending: boolean;
  error?: string | null;
  onSubmit: (value: { title: string; due_date: string; note: string }) => Promise<boolean>;
}) {
  const uid = useId();
  const [title, setTitle] = useState("");
  const [due, setDue] = useState(todayIso());
  const [note, setNote] = useState("");
  const [titleError, setTitleError] = useState<string | null>(null);
  const [dueProblem, setDueProblem] = useState<DueProblem | null>(null);
  const titleRef = useRef<HTMLInputElement>(null);
  const dueRef = useRef<HTMLInputElement>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = title.trim();
    const titleProblem = trimmed === "" ? "Escribe el título de la tarea." : [...trimmed].length > MAX_TITLE ? `El título no puede superar los ${MAX_TITLE} caracteres.` : /\p{Cc}/u.test(trimmed) ? "El título contiene caracteres no permitidos." : null;
    const dateProblem = validateDueDate(due, moveDate);
    setTitleError(titleProblem);
    setDueProblem(dateProblem);
    if (titleProblem) return titleRef.current?.focus();
    if (dateProblem) return dueRef.current?.focus();
    if (await onSubmit({ title: trimmed, due_date: due, note })) {
      setTitle("");
      setNote("");
      titleRef.current?.focus();
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Añadir tarea propia" className="space-y-3">
      <div className="space-y-1">
        <label htmlFor={`${uid}-titulo`} className="block text-sm font-medium text-blue-950">
          Título de la tarea
        </label>
        <input
          id={`${uid}-titulo`}
          ref={titleRef}
          data-help-id="planner_custom_title"
          value={title}
          maxLength={MAX_TITLE}
          onChange={(e) => setTitle(e.target.value)}
          aria-invalid={titleError ? true : undefined}
          aria-describedby={titleError ? `${uid}-titulo-error` : undefined}
          className="block min-h-11 w-full rounded-xl border border-control-border bg-white px-3 py-2"
        />
        {titleError ? (
          <p id={`${uid}-titulo-error`} className="text-sm text-danger">
            {titleError}
          </p>
        ) : null}
      </div>
      <div className="space-y-1">
        <label htmlFor={`${uid}-fecha`} className="block text-sm font-medium text-blue-950">
          Fecha límite
        </label>
        <input
          id={`${uid}-fecha`}
          ref={dueRef}
          data-help-id="planner_custom_due_date"
          type="date"
          value={due}
          onChange={(e) => setDue(e.target.value)}
          aria-invalid={dueProblem ? true : undefined}
          aria-describedby={dueProblem ? `${uid}-fecha-error` : undefined}
          className="block min-h-11 rounded-xl border border-control-border bg-white px-3 py-2"
        />
        {dueProblem ? (
          <p id={`${uid}-fecha-error`} className="text-sm text-danger">
            {DUE_DATE_MESSAGES[dueProblem]}
          </p>
        ) : null}
      </div>
      <div className="space-y-1">
        <label htmlFor={`${uid}-nota`} className="block text-sm font-medium text-blue-950">
          Nota (opcional)
        </label>
        <textarea
          id={`${uid}-nota`}
          data-help-id="planner_custom_note"
          value={note}
          rows={2}
          maxLength={MAX_NOTE}
          onChange={(e) => setNote(e.target.value)}
          aria-describedby={`${uid}-nota-cuenta`}
          className="block min-h-11 w-full rounded-xl border border-control-border bg-white px-3 py-2"
        />
        <p id={`${uid}-nota-cuenta`} className="text-xs text-slate-600">
          {[...note].length} de {MAX_NOTE} caracteres
        </p>
      </div>
      <Alert>{error}</Alert>
      <div className="[&>button]:inline-flex [&>button]:min-h-11 [&>button]:items-center [&>button]:gap-2 [&>button]:rounded-xl [&>button]:font-semibold max-sm:[&>button]:w-full max-sm:[&>button]:justify-center">
        <SubmitButton pending={pending}>{pending ? "Añadiendo…" : "Añadir tarea"}</SubmitButton>
      </div>
    </form>
  );
}
