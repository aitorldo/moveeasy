"use client";

import { useId, useRef, useState } from "react";

import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { stepPath, type StepState } from "@/lib/navigation/steps";
import { Icon } from "@/components/ui/icons";

/** Marcador decorativo del estado de un paso (spec 14m): iconos SVG o puntos CSS en lugar de glifos Unicode. El estado va siempre en texto. */
export function StepGlyph({ status }: { status: StepState["status"] | undefined }) {
  if (status === "completed") return <Icon name="check" className="h-4 w-4" />;
  if (status === "warning") return <Icon name="alert" className="h-4 w-4" />;
  if (status === "current") return <span className="inline-block h-2.5 w-2.5 rounded-full bg-current" />;
  return <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-current" />;
}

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
  completed: "border-ok bg-white text-slate-900",
  warning: "border-warn bg-warn-soft text-slate-900",
  pending: "border-slate-500 bg-white text-slate-900",
};

/**
 * Stepper orientativo (spec 12, §6, D3): los 5 pasos siempre accesibles. `<nav>` con lista
 * ordenada y `aria-current="step"` en el actual (R10.3). Solo pinta lo que calcula `deriveStepStates`.
 *
 * Una sola lista para ambas variantes (§9): en escritorio siempre visible; en móvil plegada tras
 * «Paso N de 5: {nombre}», un desplegable (no hoja inferior) que se abre con teclado, se cierra con
 * Escape devolviendo el foco, al elegir un paso y al sacar el foco de él.
 */
export function Stepper({ moveId, states }: { moveId: string; states: StepState[] }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const root = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const index = states.findIndex((s) => s.current);
  const current = index >= 0 ? states[index] : undefined;

  return (
    <nav
      ref={root}
      aria-label="Pasos de la mudanza"
      onKeyDown={(event) => {
        if (event.key === "Escape" && open) {
          setOpen(false);
          toggle.current?.focus();
        }
      }}
      onBlur={(event) => {
        if (open && !root.current?.contains(event.relatedTarget as Node | null)) setOpen(false);
      }}
      className="space-y-2"
    >
      {current ? (
        <button
          ref={toggle}
          type="button"
          aria-expanded={open}
          aria-controls={listId}
          onClick={() => setOpen((v) => !v)}
          className="flex min-h-11 w-full items-center justify-between gap-2 rounded border-2 border-blue-800 bg-blue-50 px-3 py-2 text-left font-semibold text-slate-900 md:hidden"
        >
          <span className="min-w-0 truncate">
            Paso {index + 1} de {states.length}: {current.label}
          </span>
          <Icon name="chevron-down" className={`h-5 w-5 shrink-0 ${open ? "rotate-180" : ""}`} />
        </button>
      ) : null}
      <ol
        id={listId}
        onClick={() => setOpen(false)}
        className={`${open ? "grid" : "hidden"} gap-2 md:grid md:grid-cols-5`}
      >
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
                  <span aria-hidden="true" className="inline-flex w-4 items-center justify-center"><StepGlyph status={state.status} /></span>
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
