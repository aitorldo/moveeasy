"use client";

import type { ReactNode } from "react";

import { ELEVATOR_OPTIONS, type Elevator } from "@/lib/budget/budget";

/** ¿Hay ascensor? Tres respuestas (Sí / No / No lo sé) y, si hace falta, «Sin indicar». */
export function ElevatorGroup({
  legend,
  name,
  value,
  onChange,
  helpId,
  allowUnset = false,
}: {
  legend: string;
  name: string;
  value: Elevator | "";
  onChange: (value: Elevator | "") => void;
  helpId?: string;
  /** Permite volver a «Sin indicar» (el perfil guarda `null`) */
  allowUnset?: boolean;
}): ReactNode {
  const options: readonly { value: Elevator | ""; label: string }[] = allowUnset
    ? [...ELEVATOR_OPTIONS, { value: "", label: "Sin indicar" }]
    : ELEVATOR_OPTIONS;
  return (
    <fieldset className="space-y-1" data-help-id={helpId}>
      <legend className="text-sm font-medium text-slate-900">{legend}</legend>
      <div className="flex flex-wrap gap-x-5">
        {options.map((o) => (
          <label key={o.value || "unset"} className="flex min-h-11 items-center gap-2">
            <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
