"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { Icon } from "@/components/ui/icons";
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
  extraActions,
}: {
  initial: FormState;
  pending: boolean;
  waitSeconds: number;
  onSubmit: (form: FormState) => void;
  /** Acciones secundarias junto al botón de calcular (p. ej. borrar los datos del presupuesto) */
  extraActions?: ReactNode;
}) {
  const titleId = useId();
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
    <form
      onSubmit={submit}
      noValidate
      aria-label="Datos del presupuesto"
      className="space-y-5 rounded-[18px] border border-line bg-white p-5 shadow-sm [&_input:not([type=checkbox])]:min-h-12 [&_input:not([type=checkbox])]:rounded-xl [&_label]:font-semibold [&_label]:text-blue-950"
    >
      <h2 id={titleId} className="flex items-center gap-3 text-lg font-bold text-blue-950">
        <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
          <Icon name="users" className="h-5 w-5" />
        </span>
        Datos del presupuesto
      </h2>
      <div className="grid gap-x-6 gap-y-5 lg:grid-cols-2">
        <fieldset className="min-w-0 space-y-3">
          <legend className="mb-2 text-sm font-bold uppercase tracking-wide text-slate-600">Servicios</legend>
          <label className="flex min-h-11 items-center gap-2">
            <input type="checkbox" checked={form.disassembly} onChange={(e) => set("disassembly", e.target.checked)} data-help-id="budget_disassembly" className="h-5 w-5 shrink-0" />
            <span className="font-normal">Necesito desmontar y montar muebles</span>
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
            <input type="checkbox" checked={form.helpersPaid} onChange={(e) => set("helpersPaid", e.target.checked)} data-help-id="budget_diy_helpers_paid" className="h-5 w-5 shrink-0" />
            <span className="font-normal">Los ayudantes son de pago</span>
          </label>
        </fieldset>

        <fieldset className="min-w-0 space-y-3">
          <legend className="mb-2 text-sm font-bold uppercase tracking-wide text-slate-600">Distancia</legend>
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
      </div>

      <Alert>{summary}</Alert>
      <div className="flex flex-wrap gap-3 max-sm:flex-col [&>*]:max-sm:w-full">
        <div className="[&>button]:inline-flex [&>button]:min-h-11 [&>button]:w-full [&>button]:items-center [&>button]:justify-center [&>button]:gap-2 [&>button]:rounded-xl [&>button]:font-semibold">
          <SubmitButton pending={pending} disabled={waitSeconds > 0}>
            <Icon name="refresh" className="h-5 w-5 shrink-0" />
            {waitSeconds > 0 ? `Espera ${waitSeconds} s` : pending ? "Calculando…" : "Guardar y calcular presupuesto"}
          </SubmitButton>
        </div>
        {extraActions}
      </div>
    </form>
  );
}
