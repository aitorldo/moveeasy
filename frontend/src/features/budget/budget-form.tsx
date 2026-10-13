"use client";

import { useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import {
  DEFAULT_FORM,
  MAX_HELPERS,
  MAX_KM,
  MIN_KM,
  validateForm,
  type FormErrors,
  type FormState,
} from "@/lib/budget/budget";

/**
 * Formulario del presupuesto (spec 11 §11, spec 13 §7.2): solo lo que es propio del presupuesto —
 * servicios (montaje y ayudantes) y distancia—. El origen y el destino (municipio, planta y ascensor)
 * se piden una vez en «Datos de la mudanza» y aquí se enseñan en la tarjeta de resumen.
 */
export function BudgetForm({
  initial,
  pending,
  waitSeconds,
  onSubmit,
}: {
  initial: FormState;
  pending: boolean;
  waitSeconds: number;
  onSubmit: (form: FormState) => void;
}) {
  const [form, setForm] = useState<FormState>(initial ?? DEFAULT_FORM);
  const [errors, setErrors] = useState<FormErrors>({});
  const [summary, setSummary] = useState<string | null>(null);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || waitSeconds > 0) return;
    const found = validateForm(form);
    setErrors(found);
    const messages = Object.values(found);
    if (messages.length > 0) {
      setSummary(`Revisa el formulario: ${messages.join(" ")}`);
      return;
    }
    setSummary(null);
    onSubmit(form);
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Datos del presupuesto" className="space-y-6">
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
