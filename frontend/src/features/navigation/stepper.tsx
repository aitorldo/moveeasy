import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { stepPath, type StepState } from "@/lib/navigation/steps";

const ICONS = { completed: "✔", current: "●", pending: "○", warning: "⚠" } as const;

/** Texto del estado (§6.1): el estado se transmite SIEMPRE con texto, nunca solo con color. */
export function statusText(state: StepState): string {
  switch (state.status) {
    case "current":
      return "En curso";
    case "completed":
      return "Completado";
    case "warning":
      return `Falta: ${state.warning?.reason ?? ""}`;
    default:
      return "Pendiente";
  }
}

const TONES: Record<StepState["status"], string> = {
  current: "border-blue-800 bg-blue-50 text-slate-900",
  completed: "border-green-800 bg-white text-slate-900",
  warning: "border-amber-800 bg-amber-50 text-slate-900",
  pending: "border-slate-500 bg-white text-slate-900",
};

/**
 * Stepper orientativo (spec 12, §6, D3): los 4 pasos siempre accesibles. `<nav>` con lista
 * ordenada y `aria-current="step"` en el actual (R10.3). Solo pinta lo que calcula `deriveStepStates`.
 */
export function Stepper({ moveId, states }: { moveId: string; states: StepState[] }) {
  return (
    <nav aria-label="Pasos de la mudanza">
      <ol className="grid gap-2 md:grid-cols-4">
        {states.map((state) => {
          const href = stepPath(moveId, state.step);
          return (
            <li key={state.step} className="min-w-0">
              <Link
                href={href ?? "/moves"}
                aria-current={state.current ? "step" : undefined}
                className={`block min-h-11 rounded border-2 p-2 hover:bg-slate-100 ${TONES[state.status]}`}
              >
                <span className="flex items-center gap-2 font-semibold">
                  <span aria-hidden="true">{ICONS[state.status]}</span>
                  <span className="truncate">{state.label}</span>
                </span>
                <span className="block text-sm">{statusText(state)}</span>
              </Link>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
