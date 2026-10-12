import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { nextStep, previousStep, stepPath, type StepKey } from "@/lib/navigation/steps";

const BUTTON = "inline-flex min-h-11 items-center justify-center rounded px-4 py-2 font-medium";

/**
 * «← Anterior» y «Siguiente: {nombre} →» (spec 12, R6.1 y R6.2). Son enlaces, no botones: Siguiente
 * nunca se deshabilita y, si falta algo, el paso destino lo explica. El primer paso no tiene
 * Anterior y el último no tiene Siguiente (AC-11).
 */
export function StepActions({ moveId, step }: { moveId: string; step: StepKey }) {
  const previous = previousStep(step);
  const next = nextStep(step);
  const previousHref = previous ? stepPath(moveId, previous.step) : null;
  const nextHref = next ? stepPath(moveId, next.step) : null;
  return (
    <nav aria-label="Acciones del paso" className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-300 pt-4">
      {previous && previousHref ? (
        <Link href={previousHref} className={`${BUTTON} border border-slate-600 text-slate-900 hover:bg-slate-100`}>
          <span aria-hidden="true">← Anterior</span>
          <span className="sr-only">← Anterior: {previous.label}</span>
        </Link>
      ) : (
        <span />
      )}
      {next && nextHref ? (
        <Link href={nextHref} className={`${BUTTON} bg-blue-800 text-white hover:bg-blue-900`}>
          Siguiente: {next.label} →
        </Link>
      ) : null}
    </nav>
  );
}
