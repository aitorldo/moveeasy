"use client";

import { Icon, type IconName } from "@/components/ui/icons";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { useShellStepStates } from "@/features/navigation/sidebar-steps";
import { statusText } from "@/features/navigation/stepper";
import { STEP_LABELS } from "@/lib/navigation/breadcrumbs";
import { STEP_ORDER, stepPath, type StepKey, type StepState } from "@/lib/navigation/steps";

const STEP_ICONS: Record<StepKey, IconName> = {
  details: "house-pin",
  rooms: "door",
  packing: "box",
  budget: "euro",
  planner: "checklist",
};

function Circle({ step, state }: { step: StepKey; state: StepState | undefined }) {
  const base = "flex h-10 w-10 shrink-0 items-center justify-center rounded-full";
  if (state?.status === "completed") {
    return (
      <span aria-hidden="true" className={`${base} bg-ok text-white`}>
        <Icon name="check" />
      </span>
    );
  }
  if (state?.status === "current") {
    return (
      <span aria-hidden="true" className={`${base} bg-blue-800 text-white`}>
        <Icon name={STEP_ICONS[step]} />
      </span>
    );
  }
  return (
    <span aria-hidden="true" className={`${base} bg-slate-100 text-slate-600`}>
      <Icon name={STEP_ICONS[step]} />
    </span>
  );
}

/**
 * «Tu mudanza en 5 pasos» (spec 14e §3.2, §3.4): 5 enlaces con el estado de `deriveStepStates` en texto
 * (nunca solo color). Escritorio: tarjetas; móvil: filas verticales de ≥ 56 px. El paso en curso va con
 * borde `blue-800` y fondo suave. Sin datos de estado (cargando, error o 429) los pasos siguen siendo
 * enlaces, sin estado (D3: orientativos, nunca bloqueantes).
 */
export function HomeSteps({ moveId }: { moveId: string }) {
  const states = useShellStepStates(moveId);
  return (
    <section aria-labelledby="pasos-titulo" className="space-y-3">
      <h2 id="pasos-titulo" className="text-lg font-extrabold text-blue-950">
        Tu mudanza en 5 pasos
      </h2>
      <ol className="divide-y divide-slate-200 overflow-hidden rounded-[18px] border border-slate-200 bg-white lg:grid lg:grid-cols-5 lg:gap-2.5 lg:divide-y-0 lg:overflow-visible lg:rounded-none lg:border-0 lg:bg-transparent">
        {STEP_ORDER.map((step, index) => {
          const state = states?.find((s) => s.step === step);
          const current = state?.status === "current";
          return (
            <li key={step} className="lg:min-w-0">
              <Link
                href={stepPath(moveId, step) ?? "/moves"}
                className={`flex min-h-14 items-center gap-3 px-4 py-2.5 hover:bg-blue-50 lg:min-h-0 lg:h-full lg:flex-col lg:items-start lg:gap-2.5 lg:rounded-2xl lg:border-[1.5px] lg:p-3.5 lg:hover:border-blue-800 ${
                  current ? "bg-blue-50 lg:border-blue-800 lg:bg-blue-50" : "lg:border-slate-200 lg:bg-white"
                }`}
              >
                <Circle step={step} state={state} />
                <span className="min-w-0 flex-1 break-words text-sm font-bold text-slate-900 lg:text-[0.8125rem] lg:leading-snug">
                  {index + 1}. {STEP_LABELS[step]}
                  {state ? <small className="mt-0.5 block text-xs font-semibold text-slate-600">{statusText(state)}</small> : null}
                </span>
                <Icon name="chevron-right" className="h-5 w-5 shrink-0 text-slate-600 lg:hidden" />
              </Link>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
