"use client";

import { Fragment, useId } from "react";

import { Icon } from "@/components/ui/icons";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { formatDate } from "@/lib/planner/planner";
import type { MoveProfile } from "@/lib/api/types";
import { detailsPath, type StepKey } from "@/lib/navigation/steps";
import { modeText, municipalityChangedText, placeSummary } from "@/lib/profile/profile";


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
  if (show === "budget") {
    // Spec 14j §3.3: tarjeta con dos bloques de solo lectura unidos por una flecha decorativa (mismos textos y datos)
    return (
      <section aria-labelledby={titleId} className="space-y-4 rounded-[18px] border border-line bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id={titleId} className="flex items-center gap-3 text-lg font-bold text-blue-950">
            <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
              <Icon name="pin" className="h-5 w-5" />
            </span>
            Datos de la mudanza
          </h2>
          {href ? (
            <Link href={href} className="inline-flex min-h-11 items-center gap-1.5 rounded-lg px-2 font-semibold text-blue-900 hover:underline">
              <Icon name="pencil" className="h-4 w-4" />
              Editar datos
            </Link>
          ) : null}
        </div>
        <div className="grid items-center gap-2 sm:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
          {rows.map(([label, value], i) => (
            <Fragment key={label}>
              {i === 1 ? (
                <div aria-hidden="true" className="grid place-items-center text-slate-600">
                  <Icon name="arrow-right" className="h-5 w-5 max-sm:rotate-90" />
                </div>
              ) : null}
              <dl className="min-w-0 rounded-xl border border-line bg-white px-4 py-3">
                <dt className="text-xs text-slate-600">{label}</dt>
                <dd className="break-words font-semibold text-blue-950">{value}</dd>
              </dl>
            </Fragment>
          ))}
        </div>
      </section>
    );
  }
  // Planificador (spec 14k §3.4): tarjeta lateral con etiqueta pequeña y valor en cada dato, y «Editar datos» al final
  return (
    <section aria-labelledby={titleId} className="space-y-4 rounded-[18px] border border-line bg-white p-5 shadow-sm">
      <h2 id={titleId} className="flex items-center gap-3 text-lg font-bold text-blue-950">
        <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
          <Icon name="pin" className="h-5 w-5" />
        </span>
        Datos de la mudanza
      </h2>
      <dl className="space-y-3 text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="min-w-0">
            <dt className="text-xs text-slate-600">{label}</dt>
            <dd className="break-words font-semibold text-blue-950">{value}</dd>
          </div>
        ))}
      </dl>
      {href ? (
        <Link href={href} className="inline-flex min-h-11 items-center gap-1.5 rounded-lg font-semibold text-blue-900 hover:underline">
          <Icon name="pencil" className="h-4 w-4" />
          Editar datos
        </Link>
      ) : null}
    </section>
  );
}
