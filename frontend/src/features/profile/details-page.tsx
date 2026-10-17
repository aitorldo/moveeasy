"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useRef, useState, type FormEvent, type ReactNode } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { LiveStatus } from "@/components/live-status";
import { Icon, type IconName } from "@/components/ui/icons";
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
} from "@/lib/profile/profile";
import { ElevatorGroup } from "./elevator-group";
import { SegmentedRadios } from "./segmented-radios";

/** Destino de «volver»: solo páginas de ESTA mudanza (`safeNext` descarta lo demás, A01). */
function returnStep(moveId: string, raw: string | null): { href: string; label: string } | null {
  const next = safeNext(raw);
  if (next === "/" || !next.startsWith(`/moves/${moveId}/`)) return null;
  const path = next.split(/[?#]/)[0] ?? next;
  const step = (["rooms", "packing", "budget", "planner"] as StepKey[]).find((s) => path === stepPath(moveId, s));
  return step ? { href: path, label: STEP_LABELS[step] } : null;
}

/** Tarjeta de una sección (spec 14g §3): el grupo accesible (fieldset + legend) es el mismo de antes; la cabecera lleva un
 * círculo `brand-soft` con el icono decorativo y el título como h2 dentro de la leyenda. */
function Card({ icon, title, children }: { icon: IconName; title: string; children: ReactNode }) {
  return (
    <fieldset className="min-w-0 space-y-4 rounded-[18px] border border-slate-200 bg-white p-5 shadow-sm lg:p-6">
      <legend className="float-left mb-4 w-full p-0">
        <span className="flex items-center gap-3">
          <span aria-hidden="true" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-100 text-blue-800">
            <Icon name={icon} />
          </span>
          <h2 className="text-lg font-extrabold text-blue-950">{title}</h2>
        </span>
      </legend>
      <div className="clear-both space-y-4">{children}</div>
    </fieldset>
  );
}

/** Sección de un lugar (origen o destino): el marco es común y los campos llegan ya montados, cada
 * uno con su `helpId` literal (un test los cruza con el catálogo de ayuda del asistente). */
function PlaceSection({
  legend,
  icon,
  hint,
  municipality,
  floor,
  elevator,
}: {
  legend: string;
  icon: IconName;
  hint: string;
  municipality: ReactNode;
  floor: ReactNode;
  elevator: ReactNode;
}) {
  return (
    <Card icon={icon} title={legend}>
      <p className="text-sm text-slate-700">{hint}</p>
      {municipality}
      {/* Planta y Ascensor en fila solo si la tarjeta lo permite (container query); si no, apilados */}
      <div className="@container">
        <div className="grid items-start gap-4 @min-[34rem]:grid-cols-[minmax(0,1fr)_auto] [&_input[type=text]]:min-h-12 [&_input[type=text]]:rounded-xl">
          {floor}
          {elevator}
        </div>
      </div>
    </Card>
  );
}

const floorHint = `0 = planta baja. Máximo ${MAX_FLOOR}. Opcional.`;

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
    <form onSubmit={submit} noValidate aria-label="Datos de la mudanza" className="space-y-5">
      <Card icon="calendar" title="Fecha">
        <p className="text-sm text-slate-700">Ordena el checklist del planificador y aparece en tus mudanzas.</p>
        <div className="relative max-w-[340px] [&_input]:min-h-12 [&_input]:rounded-xl [&_input]:pl-10">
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
          <Icon name="calendar" className="pointer-events-none absolute left-3 top-[2.375rem] h-5 w-5 text-slate-600" />
        </div>
      </Card>

      {/* Origen y Destino en dos columnas solo si la columna principal mide ≥ 720 px (container query) */}
      <div className="@container">
        <div className="grid gap-5 @min-[45rem]:grid-cols-2">
      <PlaceSection
        legend="Origen"
        icon="pin"
        hint="Calcula el presupuesto y las tareas de acceso del planificador."
        municipality={
          <MunicipalityCombobox
            label="Municipio de origen"
            hint="Escribe al menos 2 letras y elige una sugerencia."
            selected={form.origin.municipality}
            onSelect={(municipality) => setForm({ ...form, origin: { ...form.origin, municipality } })}
            helpId="budget_origin_municipality"
          />
        }
        floor={
          <Field
            label="Planta de origen"
            name="origin_floor"
            inputMode="numeric"
            value={form.origin.floor}
            onChange={(e) => setForm({ ...form, origin: { ...form.origin, floor: e.target.value } })}
            hint={floorHint}
            error={errors.originFloor}
            data-help-id="budget_origin_floor"
          />
        }
        elevator={
          <ElevatorGroup
            legend="¿Hay ascensor en el origen?"
            name="origin_elevator"
            value={form.origin.elevator}
            onChange={(elevator) => setForm({ ...form, origin: { ...form.origin, elevator } })}
            helpId="budget_origin_elevator"
            allowUnset
          />
        }
      />
      <PlaceSection
        legend="Destino"
        icon="house-pin"
        hint="Con el origen decide si cambias de municipio, sin que tengas que indicarlo."
        municipality={
          <MunicipalityCombobox
            label="Municipio de destino"
            selected={form.destination.municipality}
            onSelect={(municipality) => setForm({ ...form, destination: { ...form.destination, municipality } })}
            helpId="budget_destination_municipality"
          />
        }
        floor={
          <Field
            label="Planta de destino"
            name="destination_floor"
            inputMode="numeric"
            value={form.destination.floor}
            onChange={(e) => setForm({ ...form, destination: { ...form.destination, floor: e.target.value } })}
            hint={floorHint}
            error={errors.destinationFloor}
            data-help-id="budget_destination_floor"
          />
        }
        elevator={
          <ElevatorGroup
            legend="¿Hay ascensor en el destino?"
            name="destination_elevator"
            value={form.destination.elevator}
            onChange={(elevator) => setForm({ ...form, destination: { ...form.destination, elevator } })}
            helpId="budget_destination_elevator"
            allowUnset
          />
        }
      />
        </div>
      </div>
      <p className="text-sm text-slate-600">{PROFILE_MESSAGES.privacy}</p>

      <Card icon="truck" title="Cómo te mudas">
        {locked ? (
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-2xl border border-blue-200 bg-blue-100 p-4">
            <p className="min-w-0">
              Escenario elegido en el presupuesto: <strong>{scenarioName(profile.chosen_scenario)}</strong>
              {profile.effective_moving_mode ? ` (${MODE_LABELS[profile.effective_moving_mode]?.toLowerCase()})` : ""}.
            </p>
            <Link href={stepPath(moveId, "budget") ?? "/moves"} className="inline-flex min-h-11 items-center gap-1.5 font-bold text-blue-900 hover:underline">
              Cambiar en Presupuesto
              <Icon name="arrow-right" className="h-4 w-4" />
            </Link>
          </div>
        ) : (
          <>
            <p className="text-sm text-slate-700">Si eliges un escenario en el presupuesto, esta respuesta se deriva de él.</p>
            <SegmentedRadios
              name="moving_mode"
              options={[...MODE_OPTIONS, { value: "" as const, label: "Sin indicar" }]}
              value={form.mode}
              onChange={(mode) => setForm({ ...form, mode })}
            />
            {profile.moving_mode === "mixed" ? (
              <p className="text-sm text-slate-700">Tu planificador indica que combinas empresa y ayuda propia. Si eliges una opción, la sustituirá.</p>
            ) : null}
          </>
        )}
      </Card>

      <Alert>{summary}</Alert>
      {/* Barra de guardado: estática al final del formulario (no sticky) */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-[18px] border border-slate-200 bg-white p-4 shadow-sm lg:px-6 [&_button[type=submit]]:min-h-12 [&_button[type=submit]]:w-full [&_button[type=submit]]:rounded-xl [&_button[type=submit]]:px-8 [&_button[type=submit]]:font-bold sm:[&_button[type=submit]]:w-auto">
        {back ? (
          <Link href={back.href} className="inline-flex min-h-11 items-center font-semibold text-blue-900 hover:underline">
            Volver a {back.label} sin guardar
          </Link>
        ) : (
          <span />
        )}
        <div className="w-full sm:w-auto">
          <SubmitButton pending={pending}>{pending ? PROFILE_MESSAGES.saving : "Guardar"}</SubmitButton>
        </div>
      </div>
    </form>
  );
}

/** «Datos de la mudanza» (spec 13 §7.1): fecha, origen, destino y cómo te mudas, una sola vez.
 * Es el primer paso del flujo (antes de Habitaciones). El perfil sale del `MoveFlowProvider`: esta pantalla no lo pide. */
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
        <div role="alert" className="space-y-3 rounded-2xl border border-danger bg-danger-soft p-5">
          <p className="font-medium text-danger">No se han podido cargar los datos de la mudanza. Comprueba tu conexión.</p>
          <button type="button" onClick={flow.reloadProfile} className="inline-flex min-h-11 items-center rounded-xl bg-blue-800 px-5 font-bold text-white hover:bg-blue-900">
            Reintentar
          </button>
        </div>
      );
    }
    return (
      <p role="status" className="rounded-2xl border border-slate-200 bg-white p-5 text-slate-700">
        {PROFILE_MESSAGES.loading}
      </p>
    );
  }

  return (
    <div className="space-y-5">
      {back ? (
        <p>
          <Link href={back.href} className="inline-flex min-h-11 items-center font-semibold text-blue-900 hover:underline">
            ← Volver a {back.label}
          </Link>
        </p>
      ) : null}
      <header>
        <h1 className="text-[1.75rem] font-extrabold leading-tight text-blue-950 lg:text-3xl">Datos de la mudanza</h1>
      </header>
      <div className="flex items-center gap-4 rounded-[18px] border border-blue-200 bg-blue-100 p-4 lg:px-6">
        <div aria-hidden="true" className="house-art hidden h-[81px] w-[100px] shrink-0 sm:block" />
        <p className="text-slate-800">
          {isProfileEmpty(profile) ? PROFILE_MESSAGES.firstTime : "Estos datos los comparten el presupuesto y el planificador: cámbialos aquí y valen para los dos."}
        </p>
      </div>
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
