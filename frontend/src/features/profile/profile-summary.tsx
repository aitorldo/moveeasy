"use client";

import { useId } from "react";

import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { formatDate } from "@/lib/planner/planner";
import type { MoveProfile } from "@/lib/api/types";
import { detailsPath, type StepKey } from "@/lib/navigation/steps";
import { modeText, municipalityChangedText, placeSummary } from "@/lib/profile/profile";

const CARD = "space-y-3 rounded border border-slate-300 bg-white p-4";

/**
 * Datos compartidos de la mudanza en solo lectura (spec 13 §7.2, §7.3), con «Editar datos»: el
 * presupuesto y el planificador no vuelven a preguntar lo que ya se sabe. `step` es el paso al que
 * se vuelve después de editar (`?next=`, ya validado con `safeNext` en la pantalla de datos).
 */
export function ProfileSummaryCard({
  moveId,
  profile,
  step,
  show,
}: {
  moveId: string;
  profile: MoveProfile;
  step: StepKey;
  show: "budget" | "planner";
}) {
  const titleId = useId();
  const href = detailsPath(moveId, step);
  const rows =
    show === "budget"
      ? [
          ["Origen", placeSummary(profile.origin)],
          ["Destino", placeSummary(profile.destination)],
        ]
      : [
          ["Fecha de la mudanza", profile.move_date ? formatDate(profile.move_date) : "Sin indicar"],
          ["Origen", placeSummary(profile.origin)],
          ["Destino", placeSummary(profile.destination)],
          ["Cambio de municipio", municipalityChangedText(profile.municipality_changed)],
          ["Cómo te mudas", modeText(profile)],
        ];
  return (
    <section aria-labelledby={titleId} className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={titleId} className="text-xl font-bold">
          Datos de la mudanza
        </h2>
        {href ? (
          <Link href={href} className="inline-flex min-h-11 items-center rounded border border-blue-800 px-4 py-2 font-medium text-blue-900 hover:bg-blue-50">
            Editar datos
          </Link>
        ) : null}
      </div>
      <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[max-content_1fr]">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="font-medium text-slate-900">{label}</dt>
            <dd className="min-w-0 break-words text-slate-800">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
