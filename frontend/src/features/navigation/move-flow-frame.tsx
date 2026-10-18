"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { parseRoute } from "@/lib/navigation/breadcrumbs";
import { deriveStepStates } from "@/lib/navigation/steps";
import { useMoveFlow } from "./move-flow-provider";
import { StepActions } from "./step-actions";
import { StepNotice } from "./step-notice";
import { Stepper } from "./stepper";
import { useFocusHeadingOnStep } from "./use-focus-heading";

/**
 * Marco de los pasos de una mudanza (spec 12, §6): stepper, aviso del paso, contenido y
 * Anterior/Siguiente. Con la mudanza inexistente o ajena (404) no pinta nada del flujo: ni
 * estados ni botones (A01). Un fallo de red conserva el último estado y ofrece reintentar (CL12).
 */
export function MoveFlowFrame({ children }: { children: ReactNode }) {
  const flow = useMoveFlow();
  const route = parseRoute(usePathname());
  useFocusHeadingOnStep();

  const { moveId, step } = route;
  if (moveId === null || step === null || flow.status === "notFound") return <>{children}</>;

  const states = flow.data ? deriveStepStates(flow.data, step) : null;
  const current = states?.find((s) => s.current) ?? null;
  return (
    <div className="space-y-6">
      {states ? <Stepper key={step} moveId={moveId} states={states} /> : null}
      {flow.status === "error" ? (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded border-2 border-danger bg-danger-soft p-3 text-sm text-danger">
          <p>No se ha podido cargar el estado de los pasos. Comprueba tu conexión.</p>
          <button type="button" onClick={flow.reload} className="min-h-11 rounded border border-danger px-3 py-1 font-medium hover:bg-danger-soft">
            Reintentar
          </button>
        </div>
      ) : null}
      {current ? <StepNotice moveId={moveId} state={current} /> : null}
      {children}
      <StepActions moveId={moveId} step={step} />
    </div>
  );
}
