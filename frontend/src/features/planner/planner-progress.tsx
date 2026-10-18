"use client";

import { useId, type ReactNode } from "react";

import type { PlannerItem } from "@/lib/api/types";
import { computeCounts, formatDate, phaseProgress, PHASE_LABELS, progressText } from "@/lib/planner/planner";

/**
 * Tarjeta de progreso (spec 09 §8, spec 14k §3.3): `<progress>` nativo con valores y texto equivalente, el recuento por fase,
 * las próximas tareas y (como `children`) los filtros.
 */
export function PlannerProgress({ items, children }: { items: readonly PlannerItem[]; children?: ReactNode }) {
  const titleId = useId();
  const counts = computeCounts(items);
  const text = progressText(counts);
  const upcoming = items.filter((i) => i.status === "pending").slice(0, 5);
  return (
    <section aria-labelledby={titleId} className="space-y-4 rounded-[18px] border border-line bg-white p-5 shadow-sm lg:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id={titleId} className="text-lg font-bold text-blue-950">
          Progreso
        </h2>
        <p className="text-sm text-slate-700">
          <strong className="font-semibold text-blue-950">{text}</strong>
          {counts.skipped > 0 ? ` · ${counts.skipped} omitidas` : ""}
          {counts.overdue > 0 ? ` · ${counts.overdue} vencidas` : ""}
        </p>
      </div>
      <progress
        aria-label="Progreso del planificador"
        max={100}
        value={counts.percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={counts.percent}
        aria-valuetext={text}
        className="planner-progress"
      />
      <ul className="flex flex-wrap gap-2 text-sm">
        {phaseProgress(items).map((p) => (
          <li key={p.phase} className="rounded-full bg-slate-100 px-3 py-1 text-slate-700">
            {PHASE_LABELS[p.phase]}: {p.done} de {p.total}
          </li>
        ))}
      </ul>
      {children}
      {upcoming.length > 0 ? (
        <div>
          <p className="text-sm font-semibold text-blue-950">Próximas tareas</p>
          <ul className="list-disc pl-5 text-sm text-slate-700">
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
