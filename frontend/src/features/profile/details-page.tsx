"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { LiveStatus } from "@/components/live-status";
import { useApp } from "@/features/auth/session-context";
import { safeNext } from "@/features/auth/safe-next";
import { MunicipalityCombobox } from "@/features/budget/municipality-combobox";
import { MoveNotFound } from "@/features/navigation/move-not-found";
import { useMoveFlow } from "@/features/navigation/move-flow-provider";
import { GuardedLink as Link, useUnsavedGuard } from "@/features/navigation/navigation-guard";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import type { MoveProfile } from "@/lib/api/types";
import { MAX_FLOOR } from "@/lib/budget/budget";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import { STEP_LABELS } from "@/lib/navigation/breadcrumbs";
import { stepPath, type StepKey } from "@/lib/navigation/steps";
import { addDays, MAX_DAYS_AHEAD, todayIso } from "@/lib/planner/planner";
import {
  buildPatch,
  formFromProfile,
  isProfileEmpty,
  MODE_LABELS,
  MODE_OPTIONS,
  PROFILE_MESSAGES,
  scenarioName,
  validateDetails,
  type DetailsErrors,
  type DetailsForm,
  type PlaceForm,
} from "@/lib/profile/profile";
import { ElevatorGroup } from "./elevator-group";

const HELP = {
  origin: { municipality: "budget_origin_municipality", floor: "budget_origin_floor", elevator: "budget_origin_elevator" },
  destination: { municipality: "budget_destination_municipality", floor: "budget_destination_floor", elevator: "budget_destination_elevator" },
} as const;

/** Destino de «volver»: solo páginas de ESTA mudanza (`safeNext` descarta lo demás, A01). */
function returnStep(moveId: string, raw: string | null): { href: string; label: string } | null {
  const next = safeNext(raw);
  if (next === "/" || !next.startsWith(`/moves/${moveId}/`)) return null;
  const path = next.split(/[?#]/)[0] ?? next;
  const step = (["rooms", "packing", "budget", "planner"] as StepKey[]).find((s) => path === stepPath(moveId, s));
  return step ? { href: path, label: STEP_LABELS[step] } : null;
}

function PlaceSection({
  side,
  legend,
  hint,
  value,
  onChange,
  floorError,
}: {
  side: "origin" | "destination";
  legend: string;
  hint: string;
  value: PlaceForm;
  onChange: (value: PlaceForm) => void;
  floorError?: string;
}) {
  const word = side === "origin" ? "origen" : "destino";
  return (
    <fieldset className="space-y-3">
      <legend className="text-lg font-bold">{legend}</legend>
      <p className="text-sm text-slate-700">{hint}</p>
      <MunicipalityCombobox
        label={`Municipio de ${word}`}
        hint={side === "origin" ? "Escribe al menos 2 letras y elige una sugerencia." : undefined}
        selected={value.municipality}
        onSelect={(municipality) => onChange({ ...value, municipality })}
        helpId={HELP[side].municipality}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={`Planta de ${word}`}
          name={`${side}_floor`}
          inputMode="numeric"
          value={value.floor}
          onChange={(e) => onChange({ ...value, floor: e.target.value })}
          hint={`0 = planta baja. Máximo ${MAX_FLOOR}. Opcional.`}
          error={floorError}
          data-help-id={HELP[side].floor}
        />
        <ElevatorGroup
          legend={`¿Hay ascensor en el ${word}?`}
          name={`${side}_elevator`}
          value={value.elevator}
          onChange={(elevator) => onChange({ ...value, elevator })}
          helpId={HELP[side].elevator}
          allowUnset
        />
      </div>
    </fieldset>
  );
}

function DetailsFormView({
  moveId,
  profile,
  back,
  onSaved,
}: {
  moveId: string;
  profile: MoveProfile;
  back: { href: string; label: string } | null;
  onSaved: (profile: MoveProfile, message: string) => void;
}) {
  const { api } = useApp();
  const router = useRouter();
  const original = formFromProfile(profile);
  const [form, setForm] = useState<DetailsForm>(original);
  const [errors, setErrors] = useState<DetailsErrors>({});
  const [summary, setSummary] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const busy = useRef(false);
  const dateRef = useRef<HTMLInputElement>(null);
  const locked = profile.chosen_scenario !== null;
  const today = todayIso();

  const dirty = buildPatch(form, original, locked) !== null;
  useUnsavedGuard(dirty && !pending);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy.current) return;
    const found = validateDetails(form, original);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      setSummary(`Revisa el formulario: ${Object.values(found).join(" ")}`);
      if (found.moveDate) dateRef.current?.focus();
      return;
    }
    const patch = buildPatch(form, original, locked);
    if (patch === null) {
      setSummary(null);
      onSaved(profile, PROFILE_MESSAGES.nothingToSave);
      return;
    }
    busy.current = true;
    setPending(true);
    setSummary(null);
    try {
      const updated = await api.patchMoveProfile(moveId, patch);
      if (patch.move_date !== undefined) notifyMovesChanged(); // el selector y la lista enseñan la fecha
      onSaved(updated, PROFILE_MESSAGES.saved);
      if (back) router.push(back.href);
    } catch (error) {
      setSummary(error instanceof ApiError ? error.userMessage : GENERIC_MESSAGE);
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Datos de la mudanza" className="space-y-6">
      <fieldset className="space-y-3">
        <legend className="text-lg font-bold">Fecha</legend>
        <p className="text-sm text-slate-700">Ordena el checklist del planificador y aparece en tus mudanzas.</p>
        <Field
          label="Fecha de la mudanza"
          type="date"
          name="move_date"
          inputRef={dateRef}
          value={form.moveDate}
          min={today}
          max={addDays(today, MAX_DAYS_AHEAD)}
          onChange={(e) => setForm({ ...form, moveDate: e.target.value })}
          hint="Desde hoy hasta dentro de dos años. Puedes dejarla vacía y ponerla más adelante."
          error={errors.moveDate}
          data-help-id="planner_move_date"
        />
      </fieldset>

      <PlaceSection
        side="origin"
        legend="Origen"
        hint="Calcula el presupuesto y las tareas de acceso del planificador."
        value={form.origin}
        onChange={(origin) => setForm({ ...form, origin })}
        floorError={errors.originFloor}
      />
      <PlaceSection
        side="destination"
        legend="Destino"
        hint="Con el origen decide si cambias de municipio, sin que tengas que indicarlo."
        value={form.destination}
        onChange={(destination) => setForm({ ...form, destination })}
        floorError={errors.destinationFloor}
      />
      <p className="text-sm text-slate-700">{PROFILE_MESSAGES.privacy}</p>

      <fieldset className="space-y-2">
        <legend className="text-lg font-bold">Cómo te mudas</legend>
        {locked ? (
          <div className="space-y-1">
            <p>
              Escenario elegido en el presupuesto: <strong>{scenarioName(profile.chosen_scenario)}</strong>
              {profile.effective_moving_mode ? ` (${MODE_LABELS[profile.effective_moving_mode]?.toLowerCase()})` : ""}.
            </p>
            <Link href={stepPath(moveId, "budget") ?? "/moves"} className="inline-flex min-h-11 items-center font-medium text-blue-900 underline">
              Cambiar en Presupuesto
            </Link>
          </div>
        ) : (
          <>
            <p className="text-sm text-slate-700">Si eliges un escenario en el presupuesto, esta respuesta se deriva de él.</p>
            {[...MODE_OPTIONS, { value: "" as const, label: "Sin indicar" }].map((o) => (
              <label key={o.value || "unset"} className="flex min-h-11 items-center gap-2">
                <input type="radio" name="moving_mode" value={o.value} checked={form.mode === o.value} onChange={() => setForm({ ...form, mode: o.value })} />
                {o.label}
              </label>
            ))}
            {profile.moving_mode === "mixed" ? (
              <p className="text-sm text-slate-700">Tu planificador indica que combinas empresa y ayuda propia. Si eliges una opción, la sustituirá.</p>
            ) : null}
          </>
        )}
      </fieldset>

      <Alert>{summary}</Alert>
      <div className="flex flex-wrap items-center gap-3">
        <SubmitButton pending={pending}>{pending ? PROFILE_MESSAGES.saving : "Guardar"}</SubmitButton>
        {back ? (
          <Link href={back.href} className="inline-flex min-h-11 items-center text-blue-900 underline">
            Volver a {back.label} sin guardar
          </Link>
        ) : null}
      </div>
    </form>
  );
}

/** «Datos de la mudanza» (spec 13 §7.1): fecha, origen, destino y cómo te mudas, una sola vez.
 * No es un quinto paso (D6). El perfil sale del `MoveFlowProvider`: esta pantalla no lo pide. */
export function DetailsPage({ moveId }: { moveId: string }) {
  const flow = useMoveFlow();
  const searchParams = useSearchParams();
  const [status, setStatus] = useState<string | null>(null);
  const back = returnStep(moveId, searchParams.get("next"));

  if (flow.status === "notFound") return <MoveNotFound />;
  const profile = flow.profile;
  if (profile === null) {
    if (flow.profileStatus === "error") {
      return (
        <div role="alert" className="space-y-3">
          <p className="font-medium text-red-800">No se han podido cargar los datos de la mudanza. Comprueba tu conexión.</p>
          <button type="button" onClick={flow.reloadProfile} className="min-h-11 rounded bg-blue-800 px-4 py-2 font-medium text-white">
            Reintentar
          </button>
        </div>
      );
    }
    return (
      <p role="status" className="text-slate-700">
        {PROFILE_MESSAGES.loading}
      </p>
    );
  }

  return (
    <div className="space-y-6">
      <p>
        <Link href={back?.href ?? `/moves/${encodeURIComponent(moveId)}/rooms`} className="text-blue-900 underline">
          ← {back ? `Volver a ${back.label}` : "Volver a la mudanza"}
        </Link>
      </p>
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">Datos de la mudanza</h1>
        <p className="text-slate-800">
          {isProfileEmpty(profile) ? PROFILE_MESSAGES.firstTime : "Estos datos los comparten el presupuesto y el planificador: cámbialos aquí y valen para los dos."}
        </p>
      </header>
      <LiveStatus message={status} />
      <DetailsFormView
        key={profile.updated_at ?? "nuevo"}
        moveId={moveId}
        profile={profile}
        back={back}
        onSaved={(updated, message) => {
          flow.setProfile(updated);
          setStatus(message);
        }}
      />
    </div>
  );
}
