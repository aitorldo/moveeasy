"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";

import { Alert, SubmitButton } from "@/components/form";
import type { MoveProfile, PlannerProfile } from "@/lib/api/types";
import { DEFAULT_PROFILE, ELEVATOR, FLAGS, HOUSING_ORIGINS, MOVING_MODES } from "@/lib/planner/planner";
import { plannerBody } from "@/lib/profile/profile";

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
    <label className="flex min-h-11 items-center gap-2 py-0.5">
      <input type="checkbox" data-help-id={helpId} checked={profile[flag]} onChange={(e) => onChange(flag, e.target.checked)} className="h-5 w-5 shrink-0" />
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
      <legend className="text-sm font-semibold text-blue-950">{legend}</legend>
      {options.map((o) => (
        <label key={o.value} className="flex min-h-11 items-center gap-2 py-0.5">
          <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} className="h-5 w-5 shrink-0" />
          {o.label}
        </label>
      ))}
    </fieldset>
  );
}

/**
 * Cuestionario de contexto del planificador (spec 09 §8, spec 13 §7.3): solo enums y casillas (D4).
 * La fecha, los ascensores, el cambio de municipio y cómo te mudas YA NO se preguntan cuando el
 * perfil de la mudanza los tiene (`shared`); si faltan alguno de ellos (salvo la fecha, sin la que
 * no se crea el planificador), se siguen preguntando aquí y se reenvían al perfil. Conserva sus
 * preguntas propias: vivienda actual, mascotas, niños y trastero.
 */
export function PlannerSettingsForm({
  shared,
  initial,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
}: {
  shared: MoveProfile;
  initial?: Partial<PlannerProfile>;
  submitLabel: string;
  pending: boolean;
  error?: string | null;
  onSubmit: (value: SettingsValue) => void;
  onCancel?: () => void;
}) {
  const uid = useId();
  const [profile, setProfile] = useState<PlannerProfile>({ ...DEFAULT_PROFILE, ...initial });
  const set = <K extends keyof PlannerProfile>(key: K, value: PlannerProfile[K]) => setProfile((p) => ({ ...p, [key]: value }));

  const askMode = shared.effective_moving_mode === null;
  const askElevatorOrigin = shared.origin.elevator === null;
  const askElevatorDestination = shared.destination.elevator === null;
  const askChange = shared.municipality_changed === null;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (shared.move_date === null) return; // sin fecha no se crea (lo explica la pantalla)
    onSubmit(plannerBody(shared, profile, profile));
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Datos del planificador" className="space-y-5 [&_fieldset]:min-w-0">
      {askMode ? (
        <RadioGroup helpId="planner_moving_mode" legend="¿Cómo te vas a mudar?" name={`${uid}-modo`} options={MOVING_MODES} value={profile.moving_mode} onChange={(v) => set("moving_mode", v)} />
      ) : null}
      <RadioGroup helpId="planner_housing_origin" legend="La vivienda actual es…" name={`${uid}-vivienda`} options={HOUSING_ORIGINS} value={profile.housing_origin} onChange={(v) => set("housing_origin", v)} />
      {askElevatorOrigin ? (
        <RadioGroup helpId="planner_elevator_origin" legend="¿Hay ascensor en la vivienda actual?" name={`${uid}-asc-origen`} options={ELEVATOR} value={profile.elevator_origin} onChange={(v) => set("elevator_origin", v)} />
      ) : null}
      {askElevatorDestination ? (
        <RadioGroup helpId="planner_elevator_destination" legend="¿Hay ascensor en la vivienda nueva?" name={`${uid}-asc-destino`} options={ELEVATOR} value={profile.elevator_destination} onChange={(v) => set("elevator_destination", v)} />
      ) : null}

      <fieldset className="space-y-1">
        <legend className="text-sm font-semibold text-blue-950">Otros datos</legend>
        {askChange ? <FlagBox flag="change_municipality" helpId="planner_change_municipality" profile={profile} onChange={set} /> : null}
        <FlagBox flag="has_pets" helpId="planner_has_pets" profile={profile} onChange={set} />
        <FlagBox flag="has_school_children" helpId="planner_has_school_children" profile={profile} onChange={set} />
        <FlagBox flag="needs_storage" helpId="planner_needs_storage" profile={profile} onChange={set} />
      </fieldset>

      <Alert>{error}</Alert>
      <div className="flex flex-wrap gap-3 max-sm:flex-col">
        <div className="[&>button]:inline-flex [&>button]:min-h-11 [&>button]:items-center [&>button]:rounded-xl [&>button]:font-semibold max-sm:[&>button]:w-full max-sm:[&>button]:justify-center">
          <SubmitButton pending={pending}>{pending ? "Guardando…" : submitLabel}</SubmitButton>
        </div>
        {onCancel ? (
          <button type="button" onClick={onCancel} disabled={pending} className="min-h-11 rounded-xl border border-control-border bg-white px-4 py-2 font-semibold text-blue-950 hover:bg-blue-100 disabled:cursor-not-allowed max-sm:w-full">
            Cancelar
          </button>
        ) : null}
      </div>
    </form>
  );
}
