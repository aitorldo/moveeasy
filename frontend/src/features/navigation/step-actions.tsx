"use client";

import { useEffect, useRef } from "react";

import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { nextStep, previousStep, stepPath, type StepKey } from "@/lib/navigation/steps";

const BUTTON = "inline-flex min-h-11 min-w-11 items-center justify-center rounded px-4 py-2 font-medium";

/**
 * «← Anterior» y «Siguiente: {nombre} →» (spec 12, R6.1 y R6.2). Son enlaces, no botones: Siguiente
 * nunca se deshabilita y, si falta algo, el paso destino lo explica. El primer paso no tiene
 * Anterior y el último no tiene Siguiente (AC-11).
 */
export function StepActions({ moveId, step }: { moveId: string; step: StepKey }) {
  const bar = useRef<HTMLElement>(null);

  // La barra fija de móvil envuelve sus textos según el ancho: publica su altura REAL para que el
  // hueco bajo el contenido y el asistente flotante la esquiven sin números mágicos (AC-22)
  useEffect(() => {
    const element = bar.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const root = document.documentElement;
    const publish = () => root.style.setProperty("--step-actions-h", `${element.offsetHeight}px`);
    publish();
    const observer = new ResizeObserver(publish);
    observer.observe(element);
    return () => {
      observer.disconnect();
      root.style.removeProperty("--step-actions-h");
    };
  }, []);

  const previous = previousStep(step);
  const next = nextStep(step);
  const previousHref = previous ? stepPath(moveId, previous.step) : null;
  const nextHref = next ? stepPath(moveId, next.step) : null;
  return (
    <>
      <nav
        ref={bar}
        aria-label="Acciones del paso"
        className="fixed inset-x-0 bottom-0 z-30 mb-[var(--bottom-nav-h)] border-t border-slate-300 bg-white md:static md:z-auto md:mb-0 md:bg-transparent"
      >
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-3 px-4 py-2 md:px-0 md:pt-4">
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
        </div>
      </nav>
      {/* Hueco bajo las acciones: la barra fija de móvil no debe tapar el contenido y, en escritorio,
          el lanzador flotante del asistente no debe tapar «Siguiente» */}
      <div data-step-actions-spacer aria-hidden="true" className="h-[calc(var(--step-actions-h,5rem)+1rem)] md:h-16" />
    </>
  );
}
