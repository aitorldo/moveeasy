"use client";

import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";

import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { parseRoute, STEP_LABELS } from "@/lib/navigation/breadcrumbs";
import type { MoveRef } from "@/lib/navigation/last-move";
import { deriveStepStates, STEP_ORDER, stepPath } from "@/lib/navigation/steps";
import { formatMoveDate } from "@/lib/inventory/text";
import { useMoveFlow } from "./move-flow-provider";
import { StepGlyph, statusText } from "./stepper";
import { Icon } from "@/components/ui/icons";

const ITEM = "flex min-h-11 items-center gap-2 px-3 py-2 text-blue-900 hover:bg-slate-100";

/**
 * Selector de mudanza activa y acceso directo a sus pasos (spec 12, R5.2, R5.8, R5.13, R5.14).
 *
 * Botón de disclosure (`aria-expanded`, `aria-controls`) con listas de enlaces; no es `role="menu"`.
 * Contenido: (a) los 4 pasos de la mudanza activa, siempre accesibles (D3), con su estado en texto
 * e icono; (b) las otras mudanzas (nombre y fecha); (c) «Todas mis mudanzas»; (d) «Nueva mudanza».
 * El estado de los pasos sale del punto único de carga (`MoveFlowProvider`): fuera de una mudanza se
 * pide al abrir y solo de la activa. Escape cierra y devuelve el foco; clic fuera y salir con Tab
 * también cierran. Los nombres se pintan como texto y se truncan con elipsis y tooltip.
 */
export function MoveSelector({
  moves,
  active,
  failed,
  onOpen,
}: {
  moves: MoveRef[] | null;
  active: MoveRef | null;
  /** El listado no se pudo cargar (CL13) */
  failed: boolean;
  /** Pide de nuevo el listado (al abrir, o al pulsar «Reintentar») */
  onOpen: () => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const panelId = useId();
  const pathname = usePathname();
  const flow = useMoveFlow();

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [open]);

  if (failed) {
    return (
      <button
        type="button"
        onClick={onOpen}
        className="min-h-11 rounded border border-slate-600 px-3 py-2 text-sm font-medium text-slate-900 hover:bg-slate-100 lg:border-white/40 lg:text-white lg:hover:bg-white/10"
      >
        Reintentar mudanzas
      </button>
    );
  }
  if (moves === null) {
    return <span className="min-h-11 px-3 py-2 text-sm text-slate-700 lg:text-blue-100">Cargando mudanzas…</span>;
  }
  if (moves.length === 0) {
    return (
      <Link href="/moves" className="inline-flex min-h-11 items-center px-3 text-sm font-medium text-blue-900 underline lg:text-white">
        Crear mi primera mudanza
      </Link>
    );
  }

  const route = parseRoute(pathname);
  const states =
    active && flow.data ? deriveStepStates(flow.data, route.moveId === active.id ? route.step : null) : null;
  const others = moves.filter((m) => m.id !== active?.id);
  const label = active?.name ?? "Elegir mudanza";

  return (
    <div
      ref={root}
      className="min-w-0 md:relative"
      onKeyDown={(event) => {
        if (event.key === "Escape" && open) {
          event.stopPropagation();
          setOpen(false);
          button.current?.focus();
        }
      }}
      onBlur={(event) => {
        if (open && !root.current?.contains(event.relatedTarget as Node | null)) setOpen(false);
      }}
    >
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        aria-label={active ? `Mudanza activa: ${active.name}` : "Elegir mudanza"}
        title={active?.name}
        onClick={() => {
          if (!open) {
            onOpen();
            flow.ensure(); // fuera de una mudanza: pide el estado de los pasos solo ahora
          }
          setOpen((v) => !v);
        }}
        className="flex min-h-11 w-full max-w-full items-center gap-2 rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-sm font-bold text-slate-900 hover:bg-slate-100 lg:border-white/20 lg:bg-white/10 lg:text-white lg:hover:bg-white/15"
      >
        <Icon name="house-pin" className="hidden h-5 w-5 shrink-0 lg:block" />
        <span className="min-w-0 flex-1 text-left">
          <span className="block truncate">{label}</span>
          {active ? (
            <span className="hidden truncate text-xs font-medium text-blue-300 lg:block">{formatMoveDate(active.moveDate) ?? "Sin fecha"}</span>
          ) : null}
        </span>
        <Icon name="chevron-down" className="h-5 w-5 shrink-0" />
      </button>
      {open ? (
        <div
          id={panelId}
          onClick={() => setOpen(false)}
          className="absolute left-4 right-4 top-full z-40 mt-1 max-h-[80vh] overflow-y-auto rounded-xl border border-slate-300 bg-white py-1 text-sm text-slate-900 shadow-lg md:left-0 md:right-auto md:top-auto md:w-80"
        >
          {active ? (
            <section aria-label={`Pasos de ${active.name}`}>
              <ol aria-label="Pasos de la mudanza activa" aria-busy={flow.status === "loading"}>
                {STEP_ORDER.map((step) => {
                  const state = states?.find((s) => s.step === step) ?? null;
                  const href = stepPath(active.id, step);
                  const current = route.moveId === active.id && route.step === step;
                  return (
                    <li key={step}>
                      <Link
                        href={href ?? "/moves"}
                        aria-current={current ? "page" : undefined}
                        className={`${ITEM} aria-[current=page]:font-bold`}
                      >
                        <span aria-hidden="true" className="inline-flex w-4 items-center justify-center">
                          <StepGlyph status={state?.status} />
                        </span>
                        <span className="min-w-0 flex-1 truncate">{STEP_LABELS[step]}</span>
                        {state ? <span className="shrink-0 text-xs text-slate-800">{statusText(state)}</span> : null}
                      </Link>
                    </li>
                  );
                })}
              </ol>
            </section>
          ) : null}
          {others.length > 0 ? (
            <ul aria-label="Otras mudanzas" className="border-t border-slate-300">
              {others.map((move) => (
                <li key={move.id}>
                  <Link href={`/moves/${move.id}`} title={move.name} className={ITEM}>
                    <span className="min-w-0 flex-1 truncate">{move.name}</span>
                    <span className="shrink-0 text-xs text-slate-700">{formatMoveDate(move.moveDate) ?? "Sin fecha"}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : null}
          <ul aria-label="Más opciones" className="border-t border-slate-300">
            <li>
              <Link href="/moves" className={ITEM}>
                Todas mis mudanzas
              </Link>
            </li>
            <li>
              <Link href="/moves" className={ITEM}>
                Nueva mudanza
              </Link>
            </li>
          </ul>
        </div>
      ) : null}
    </div>
  );
}
