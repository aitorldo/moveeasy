"use client";

import { useState, type FormEvent, type ReactNode } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import type { Municipality } from "@/lib/api/types";
import {
  BUDGET_MESSAGES,
  DEFAULT_FORM,
  ELEVATOR_OPTIONS,
  MAX_FLOOR,
  MAX_HELPERS,
  MAX_KM,
  MIN_KM,
  validateForm,
  type Elevator,
  type FormErrors,
  type FormState,
} from "@/lib/budget/budget";
import { MunicipalityCombobox } from "./municipality-combobox";

function ElevatorGroup({
  legend,
  name,
  value,
  onChange,
  helpId,
}: {
  legend: string;
  name: string;
  value: Elevator;
  onChange: (value: Elevator) => void;
  helpId?: string;
}): ReactNode {
  return (
    <fieldset className="space-y-1" data-help-id={helpId}>
      <legend className="text-sm font-medium text-slate-900">{legend}</legend>
      <div className="flex flex-wrap gap-x-5">
        {ELEVATOR_OPTIONS.map((o) => (
          <label key={o.value} className="flex min-h-11 items-center gap-2">
            <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export interface BudgetFormValue {
  origin: Municipality | null;
  destination: Municipality | null;
  form: FormState;
}

/** Formulario por secciones (spec 11 §11): ubicación, accesos, servicios y distancia. */
export function BudgetForm({
  initial,
  pending,
  waitSeconds,
  onSubmit,
}: {
  initial: BudgetFormValue;
  pending: boolean;
  waitSeconds: number;
  onSubmit: (value: BudgetFormValue) => void;
}) {
  const [origin, setOrigin] = useState(initial.origin);
  const [destination, setDestination] = useState(initial.destination);
  const [form, setForm] = useState<FormState>(initial.form ?? DEFAULT_FORM);
  const [errors, setErrors] = useState<FormErrors>({});
  const [placeError, setPlaceError] = useState<{ origin?: string; destination?: string }>({});
  const [summary, setSummary] = useState<string | null>(null);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || waitSeconds > 0) return;
    const found = validateForm(form);
    const places = {
      origin: origin ? undefined : BUDGET_MESSAGES.needMunicipalities,
      destination: destination ? undefined : BUDGET_MESSAGES.needMunicipalities,
    };
    setErrors(found);
    setPlaceError(places);
    const messages = [places.origin && "Falta el municipio de origen.", places.destination && "Falta el municipio de destino.", ...Object.values(found)].filter(Boolean);
    if (messages.length > 0) {
      setSummary(`Revisa el formulario: ${messages.join(" ")}`);
      return;
    }
    setSummary(null);
    onSubmit({ origin, destination, form });
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Datos del presupuesto" className="space-y-6">
      <fieldset className="space-y-3">
        <legend className="text-lg font-bold">Ubicación</legend>
        <p className="text-sm text-slate-700">{BUDGET_MESSAGES.privacy}</p>
        <MunicipalityCombobox
          label="Municipio de origen"
          hint="Escribe al menos 2 letras y elige una sugerencia."
          selected={origin}
          onSelect={setOrigin}
          error={placeError.origin}
          helpId="budget_origin_municipality"
        />
        <MunicipalityCombobox
          label="Municipio de destino"
          selected={destination}
          onSelect={setDestination}
          error={placeError.destination}
          helpId="budget_destination_municipality"
        />
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="text-lg font-bold">Accesos</legend>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-3">
            <Field
              label="Planta de origen"
              name="origin_floor"
              inputMode="numeric"
              value={form.originFloor}
              onChange={(e) => set("originFloor", e.target.value)}
              hint={`0 = planta baja. Máximo ${MAX_FLOOR}.`}
              error={errors.originFloor}
              data-help-id="budget_origin_floor"
            />
            <ElevatorGroup legend="¿Hay ascensor en el origen?" name="origin_elevator" value={form.originElevator} onChange={(v) => set("originElevator", v)} helpId="budget_origin_elevator" />
          </div>
          <div className="space-y-3">
            <Field
              label="Planta de destino"
              name="destination_floor"
              inputMode="numeric"
              value={form.destinationFloor}
              onChange={(e) => set("destinationFloor", e.target.value)}
              hint={`0 = planta baja. Máximo ${MAX_FLOOR}.`}
              error={errors.destinationFloor}
              data-help-id="budget_destination_floor"
            />
            <ElevatorGroup legend="¿Hay ascensor en el destino?" name="destination_elevator" value={form.destinationElevator} onChange={(v) => set("destinationElevator", v)} helpId="budget_destination_elevator" />
          </div>
        </div>
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="text-lg font-bold">Servicios</legend>
        <label className="flex min-h-11 items-center gap-2">
          <input type="checkbox" checked={form.disassembly} onChange={(e) => set("disassembly", e.target.checked)} data-help-id="budget_disassembly" />
          Necesito desmontar y montar muebles
        </label>
        <Field
          label="Ayudantes (por tu cuenta)"
          name="diy_helpers"
          inputMode="numeric"
          value={form.helpers}
          onChange={(e) => set("helpers", e.target.value)}
          hint={`Personas que te ayudan además de ti, de 0 a ${MAX_HELPERS}. Solo afecta al escenario «por tu cuenta».`}
          error={errors.helpers}
          data-help-id="budget_diy_helpers"
        />
        <label className="flex min-h-11 items-center gap-2">
          <input type="checkbox" checked={form.helpersPaid} onChange={(e) => set("helpersPaid", e.target.checked)} data-help-id="budget_diy_helpers_paid" />
          Los ayudantes son de pago
        </label>
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="text-lg font-bold">Distancia</legend>
        <Field
          label="Corregir la distancia (km, opcional)"
          name="distance_km_override"
          inputMode="numeric"
          value={form.distanceOverride}
          onChange={(e) => set("distanceOverride", e.target.value)}
          hint={`Si lo dejas vacío se estima una distancia aproximada. Si lo sabes, indica los km por carretera (de ${MIN_KM} a ${MAX_KM}).`}
          error={errors.distanceOverride}
          data-help-id="budget_distance_override"
        />
      </fieldset>

      <Alert>{summary}</Alert>
      <SubmitButton pending={pending} disabled={waitSeconds > 0}>
        {waitSeconds > 0 ? `Espera ${waitSeconds} s` : pending ? "Calculando…" : "Guardar y calcular presupuesto"}
      </SubmitButton>
    </form>
  );
}
