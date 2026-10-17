"use client";

import type { ReactNode } from "react";

import { ELEVATOR_OPTIONS, type Elevator } from "@/lib/budget/budget";
import { SegmentedRadios } from "./segmented-radios";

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
    <fieldset className="space-y-1.5" data-help-id={helpId}>
      <legend className="text-sm font-medium text-slate-900">{legend}</legend>
      <SegmentedRadios name={name} options={options} value={value} onChange={onChange} />
    </fieldset>
  );
}
