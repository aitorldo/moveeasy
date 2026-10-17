import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { stepPath, type StepState } from "@/lib/navigation/steps";
import { STEP_LABELS } from "@/lib/navigation/breadcrumbs";
import { Icon } from "@/components/ui/icons";

/**
 * Aviso de dependencia del paso actual (spec 12, R10.7; AC-09). Informa y enlaza a lo que falta,
 * pero nunca bloquea el paso (D3). Los textos son constantes de `steps.ts`, nunca datos del usuario.
 */
export function StepNotice({ moveId, state }: { moveId: string; state: StepState }) {
  const { warning } = state;
  if (!warning) return null;
  const fixHref = warning.fixStep ? stepPath(moveId, warning.fixStep) : null;
  return (
    <div role="status" aria-label="Aviso del paso" className="rounded border-2 border-amber-800 bg-amber-50 p-3 text-sm text-slate-900">
      <p>
        <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom" />
        <span className="font-medium">{warning.message}.</span>{" "}
        {fixHref && warning.fixStep ? (
          <Link href={fixHref} className="inline-flex min-h-11 items-center font-medium text-blue-900 underline">
            Ir a {STEP_LABELS[warning.fixStep]}
          </Link>
        ) : null}
      </p>
    </div>
  );
}
