"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Field } from "@/components/form";
import { usePlan } from "@/features/plan/plan-context";
import type { RoomAnalysis } from "@/lib/api/types";
import { EXCLUDED_MESSAGES, LABEL_MESSAGES, MAX_ROOMS, splitForPacking, suggestLabel, validateLabel } from "@/lib/plan";

/** Añade el resultado a las habitaciones de la mudanza (en memoria) para estimar las cajas. */
export function AddToPlan({ analysis }: { analysis: RoomAnalysis }) {
  const { rooms, addRoom, full } = usePlan();
  const labels = rooms.map((r) => r.label);
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const split = splitForPacking(analysis);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const label = input.current?.value ?? "";
    const problem = validateLabel(label, labels);
    if (problem) {
      setError(LABEL_MESSAGES[problem]);
      input.current?.focus();
      return;
    }
    addRoom({ label: label.trim(), roomType: analysis.room_type, items: split.items });
    setError(null);
    setAdded(label.trim());
  }

  if (added) {
    return (
      <p role="status" className="rounded border border-green-800 bg-green-50 p-3 text-sm">
        «{added}» añadida a tu mudanza.{" "}
        <Link href="/packing" className="font-medium text-blue-900 underline">
          Calcular cajas y materiales
        </Link>
      </p>
    );
  }
  return (
    <form onSubmit={onSubmit} noValidate className="space-y-3 rounded border border-slate-300 bg-white p-4" aria-label="Añadir a mi mudanza">
      <Field
        label="Nombre de la habitación"
        name="label"
        data-help-id="analyze_room_name"
        defaultValue={suggestLabel(analysis.room_type, labels)}
        inputRef={input}
        hint="Debe ser único entre tus habitaciones."
        maxLength={200}
      />
      {split.excluded.length > 0 ? (
        <div role="note" className="rounded border border-amber-800 bg-amber-50 p-3 text-sm">
          <p className="font-medium">Estos objetos no se enviarán a esta herramienta:</p>
          <ul className="list-disc pl-5">
            {split.excluded.map((e, i) => (
              <li key={`${e.name}-${i}`}>
                {e.name}: {EXCLUDED_MESSAGES[e.reason]}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <Alert>{error}</Alert>
      <button
        type="submit"
        disabled={full}
        className="rounded border border-blue-800 px-4 py-2 font-medium text-blue-900 hover:bg-blue-50 disabled:cursor-not-allowed disabled:text-slate-600"
      >
        {full ? `Máximo ${MAX_ROOMS} habitaciones` : "Añadir a mi mudanza"}
      </button>
    </form>
  );
}
