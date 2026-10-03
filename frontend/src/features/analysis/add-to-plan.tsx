"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Field } from "@/components/form";
import { usePlan } from "@/features/plan/plan-context";
import type { RoomAnalysis } from "@/lib/api/types";
import { itemsFromAnalysis, LABEL_MESSAGES, MAX_ROOMS, suggestLabel, validateLabel } from "@/lib/plan";

/** Añade el resultado a las habitaciones de la mudanza (en memoria) para estimar las cajas. */
export function AddToPlan({ analysis }: { analysis: RoomAnalysis }) {
  const { rooms, addRoom, full } = usePlan();
  const labels = rooms.map((r) => r.label);
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const label = input.current?.value ?? "";
    const problem = validateLabel(label, labels);
    if (problem) {
      setError(LABEL_MESSAGES[problem]);
      input.current?.focus();
      return;
    }
    addRoom({ label: label.trim(), roomType: analysis.room_type, items: itemsFromAnalysis(analysis) });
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
        defaultValue={suggestLabel(analysis.room_type, labels)}
        inputRef={input}
        hint="Debe ser único entre tus habitaciones."
        maxLength={200}
      />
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
