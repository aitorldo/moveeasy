"use client";

import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Alert, SubmitButton } from "@/components/form";
import type { PlannerProfile } from "@/lib/api/types";
import {
  addDays,
  DEFAULT_PROFILE,
  ELEVATOR,
  FLAGS,
  HOUSING_ORIGINS,
  MOVE_DATE_MESSAGES,
  MOVING_MODES,
  todayIso,
  validateMoveDate,
  type DateProblem,
  MAX_DAYS_AHEAD,
} from "@/lib/planner/planner";

export interface SettingsValue {
  move_date: string;
  profile: PlannerProfile;
}

/** Casilla del cuestionario. `helpId` es un literal en cada uso: un test lo cruza con el catálogo. */
function FlagBox({
  flag,
  helpId,
  profile,
  onChange,
}: {
  flag: (typeof FLAGS)[number]["key"];
  helpId: string;
  profile: PlannerProfile;
  onChange: (flag: (typeof FLAGS)[number]["key"], value: boolean) => void;
}): ReactNode {
  const label = FLAGS.find((f) => f.key === flag)?.label;
  return (
    <label className="flex items-center gap-2 py-0.5">
      <input type="checkbox" data-help-id={helpId} checked={profile[flag]} onChange={(e) => onChange(flag, e.target.checked)} />
      {label}
    </label>
  );
}

function RadioGroup<T extends string>({
  helpId,
  legend,
  name,
  options,
  value,
  onChange,
}: {
  helpId: string;
  legend: string;
  name: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}): ReactNode {
  return (
    <fieldset data-help-id={helpId} className="space-y-1">
      <legend className="text-sm font-medium text-slate-900">{legend}</legend>
      {options.map((o) => (
        <label key={o.value} className="flex items-center gap-2 py-0.5">
          <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} />
          {o.label}
        </label>
      ))}
    </fieldset>
  );
}

/**
 * Fecha de la mudanza y cuestionario de contexto (spec 09 §8): solo enums y casillas (D4).
 * Todo con teclado; el error de la fecha queda asociado con `aria-describedby` y recibe el foco.
 */
export function PlannerSettingsForm({
  initial,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
}: {
  initial?: Partial<SettingsValue>;
  submitLabel: string;
  pending: boolean;
  error?: string | null;
  onSubmit: (value: SettingsValue) => void;
  onCancel?: () => void;
}) {
  const uid = useId();
  const [date, setDate] = useState(initial?.move_date ?? "");
  const [profile, setProfile] = useState<PlannerProfile>(initial?.profile ?? DEFAULT_PROFILE);
  const [problem, setProblem] = useState<DateProblem | null>(null);
  const dateRef = useRef<HTMLInputElement>(null);
  const today = todayIso();
  const set = <K extends keyof PlannerProfile>(key: K, value: PlannerProfile[K]) => setProfile((p) => ({ ...p, [key]: value }));

  function submit(event: FormEvent) {
    event.preventDefault();
    const found = validateMoveDate(date);
    setProblem(found);
    if (found) {
      dateRef.current?.focus();
      return;
    }
    onSubmit({ move_date: date, profile });
  }

  const hintId = `${uid}-fecha-ayuda`;
  const errorId = `${uid}-fecha-error`;
  return (
    <form onSubmit={submit} noValidate aria-label="Datos de la mudanza" className="space-y-5">
      <div className="space-y-1">
        <label htmlFor={`${uid}-fecha`} className="block text-sm font-medium text-slate-900">
          Fecha de la mudanza
        </label>
        <input
          id={`${uid}-fecha`}
          ref={dateRef}
          data-help-id="planner_move_date"
          type="date"
          value={date}
          min={today}
          max={addDays(today, MAX_DAYS_AHEAD)}
          onChange={(e) => setDate(e.target.value)}
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? `${hintId} ${errorId}` : hintId}
          className="block rounded border border-slate-500 bg-white px-3 py-2 text-slate-900"
        />
        <p id={hintId} className="text-sm text-slate-700">
          Desde hoy hasta dentro de dos años. Podrás cambiarla más adelante.
        </p>
        {problem ? (
          <p id={errorId} className="text-sm text-red-800">
            {MOVE_DATE_MESSAGES[problem]}
          </p>
        ) : null}
      </div>

      <RadioGroup helpId="planner_moving_mode" legend="¿Cómo te vas a mudar?" name={`${uid}-modo`} options={MOVING_MODES} value={profile.moving_mode} onChange={(v) => set("moving_mode", v)} />
      <RadioGroup helpId="planner_housing_origin" legend="La vivienda actual es…" name={`${uid}-vivienda`} options={HOUSING_ORIGINS} value={profile.housing_origin} onChange={(v) => set("housing_origin", v)} />
      <RadioGroup helpId="planner_elevator_origin" legend="¿Hay ascensor en la vivienda actual?" name={`${uid}-asc-origen`} options={ELEVATOR} value={profile.elevator_origin} onChange={(v) => set("elevator_origin", v)} />
      <RadioGroup helpId="planner_elevator_destination" legend="¿Hay ascensor en la vivienda nueva?" name={`${uid}-asc-destino`} options={ELEVATOR} value={profile.elevator_destination} onChange={(v) => set("elevator_destination", v)} />

      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-slate-900">Otros datos</legend>
        <FlagBox flag="change_municipality" helpId="planner_change_municipality" profile={profile} onChange={set} />
        <FlagBox flag="has_pets" helpId="planner_has_pets" profile={profile} onChange={set} />
        <FlagBox flag="has_school_children" helpId="planner_has_school_children" profile={profile} onChange={set} />
        <FlagBox flag="needs_storage" helpId="planner_needs_storage" profile={profile} onChange={set} />
      </fieldset>

      <Alert>{error}</Alert>
      <div className="flex flex-wrap gap-3">
        <SubmitButton pending={pending}>{pending ? "Guardando…" : submitLabel}</SubmitButton>
        {onCancel ? (
          <button type="button" onClick={onCancel} disabled={pending} className="rounded border border-slate-600 px-4 py-2 hover:bg-slate-100 disabled:cursor-not-allowed">
            Cancelar
          </button>
        ) : null}
      </div>
    </form>
  );
}
