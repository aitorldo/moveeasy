"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Icon } from "@/components/ui/icons";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { parseRoute } from "@/lib/navigation/breadcrumbs";
import { STEP_LABELS } from "@/lib/navigation/breadcrumbs";
import { deriveStepStates, recommendedStep, STEP_ORDER, stepPath, type StepState } from "@/lib/navigation/steps";
import { useMoveFlow } from "./move-flow-provider";
import { statusText } from "./stepper";

/**
 * Estado de los 5 pasos para la navegación del shell (spec 14d §2.3). Misma lógica que el stepper
 * (`deriveStepStates`); «En curso» es el paso de la ruta abierta o, fuera de los pasos (Inicio,
 * Cuenta…), el recomendado. Sin datos (cargando, error o 429) devuelve `null`: la navegación sigue
 * funcionando, solo sin insignias de estado.
 */
export function useShellStepStates(moveId: string | null): StepState[] | null {
  const flow = useMoveFlow();
  const route = parseRoute(usePathname());
  if (moveId === null || !flow.data) return null;
  const openStep = route.moveId === moveId ? route.step : null;
  return deriveStepStates(flow.data, openStep ?? recommendedStep(flow.data));
}

function Circle({ number, state }: { number: number; state: StepState | undefined }): ReactNode {
  const base = "flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-extrabold";
  if (state?.status === "current") return <span aria-hidden="true" className={`${base} bg-blue-800 text-white`}>{number}</span>;
  if (state?.status === "completed") {
    return (
      <span aria-hidden="true" className={`${base} bg-ok text-white`}>
        <Icon name="check" className="h-3.5 w-3.5" />
      </span>
    );
  }
  return <span aria-hidden="true" className={`${base} border-[1.5px] border-white/40 text-blue-100`}>{number}</span>;
}

/**
 * Los 5 pasos de la mudanza activa en la barra lateral (escritorio). El estado se anuncia con texto
 * (`sr-only`), no solo con color; `aria-current="page"` en el paso de la ruta abierta.
 */
export function SidebarSteps({ moveId }: { moveId: string }) {
  const flow = useMoveFlow();
  const route = parseRoute(usePathname());
  const states = useShellStepStates(moveId);
  const failed = flow.status === "error" && states === null;
  return (
    <nav aria-label="Pasos en la barra lateral" className="hidden lg:block">
      <ol className="space-y-0.5" aria-busy={flow.status === "loading"}>
        {STEP_ORDER.map((step, index) => {
          const state = states?.find((s) => s.step === step);
          const href = stepPath(moveId, step);
          const open = route.moveId === moveId && route.step === step;
          return (
            <li key={step}>
              <Link
                href={href ?? "/moves"}
                aria-current={open ? "page" : undefined}
                className="flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-semibold text-blue-100 hover:bg-white/10 hover:text-white aria-[current=page]:font-extrabold aria-[current=page]:text-white"
              >
                <Circle number={index + 1} state={state} />
                <span className="min-w-0 flex-1 truncate">{STEP_LABELS[step]}</span>
                {state ? <span className="sr-only">: {statusText(state)}</span> : null}
              </Link>
            </li>
          );
        })}
      </ol>
      {failed ? (
        <p role="status" className="px-3 pt-2 text-xs text-blue-300">
          No se ha podido cargar el estado de los pasos.
        </p>
      ) : null}
    </nav>
  );
}
