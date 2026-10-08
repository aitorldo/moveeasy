"use client";

import { useId } from "react";

import type { PlannerItem } from "@/lib/api/types";
import { computeCounts, formatDate, phaseProgress, PHASE_LABELS, progressText } from "@/lib/planner/planner";

/** Barra de progreso (spec 09 §8): `role="progressbar"` con valores y texto equivalente. */
export function PlannerProgress({ items }: { items: readonly PlannerItem[] }) {
  const titleId = useId();
  const counts = computeCounts(items);
  const text = progressText(counts);
  const upcoming = items.filter((i) => i.status === "pending").slice(0, 5);
  return (
    <section aria-labelledby={titleId} className="space-y-3">
      <h2 id={titleId} className="text-xl font-bold">
        Progreso
      </h2>
      <div
        role="progressbar"
        aria-label="Progreso del planificador"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={counts.percent}
        aria-valuetext={text}
        className="h-4 w-full overflow-hidden rounded border border-slate-600 bg-white"
      >
        <div className="h-full bg-blue-800" style={{ width: `${counts.percent}%` }} />
      </div>
      <p>
        <strong>{text}</strong>
        {counts.skipped > 0 ? ` · ${counts.skipped} omitidas` : ""}
        {counts.overdue > 0 ? ` · ${counts.overdue} vencidas` : ""}
      </p>
      <ul className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
        {phaseProgress(items).map((p) => (
          <li key={p.phase}>
            {PHASE_LABELS[p.phase]}: {p.done} de {p.total}
          </li>
        ))}
      </ul>
      {upcoming.length > 0 ? (
        <div>
          <p className="text-sm font-medium">Próximas tareas</p>
          <ul className="list-disc pl-5 text-sm">
            {upcoming.map((i) => (
              <li key={i.id}>
                {i.title} ({formatDate(i.due_date)})
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
