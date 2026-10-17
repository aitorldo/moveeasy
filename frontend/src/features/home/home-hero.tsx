"use client";

import { Icon } from "@/components/ui/icons";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import type { MoveSummary } from "@/lib/home/summary";

/**
 * Hero «Mudanza activa» de Inicio (spec 14e §3.2). Conserva los textos actuales: nombre, fecha, días
 * restantes y «Continuar: {paso}». La ilustración es un fondo CSS decorativo (`.hero-art`) en su propia
 * capa: nunca queda texto encima de la imagen, y en móvil es una banda bajo el botón.
 */
export function HomeHero({ name, titleId, summary }: { name: string; titleId: string; summary: MoveSummary }) {
  const { date, cta } = summary;
  return (
    <div className="relative isolate overflow-hidden rounded-3xl border border-blue-200 bg-linear-to-r from-blue-50 via-blue-100 to-blue-200">
      <div className="relative z-10 flex flex-col items-start gap-2.5 px-5 pt-5 lg:min-h-[14.5rem] lg:max-w-[55%] xl:max-w-[34rem] lg:justify-center lg:gap-3 lg:px-8 lg:py-8">
        <span className="inline-flex items-center rounded-full bg-blue-100 px-3 py-0.5 text-xs font-bold text-blue-900 ring-1 ring-blue-200">
          Mudanza activa
        </span>
        <h2 id={titleId} title={name} className="max-w-full truncate text-[1.6rem] font-extrabold leading-tight text-blue-950 lg:text-3xl xl:text-4xl">
          {name}
        </h2>
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm font-semibold text-slate-900 lg:text-base">
          <span className="inline-flex items-center gap-2">
            <Icon name="calendar" className="h-4 w-4 lg:h-[18px] lg:w-[18px]" />
            <span>{date.text}</span>
          </span>
          {date.daysText ? (
            <>
              <span aria-hidden="true" className="hidden h-4 w-px bg-blue-300 sm:block" />
              <span className="inline-flex items-center gap-2">
                <Icon name="clock" className="h-4 w-4 lg:h-[18px] lg:w-[18px]" />
                <span>{date.daysText}</span>
              </span>
            </>
          ) : null}
        </p>
        {cta?.href ? (
          <Link
            href={cta.href}
            data-primary
            className="mt-1 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-blue-800 px-6 font-bold text-white hover:bg-blue-900 lg:w-auto"
          >
            {cta.label}
            <Icon name="arrow-right" className="h-5 w-5" />
          </Link>
        ) : null}
      </div>
      <div aria-hidden="true" className="hero-art mt-3 h-28 w-full lg:absolute lg:inset-y-0 lg:right-0 lg:mt-0 lg:h-auto lg:w-[45%] xl:w-[min(62%,56.25rem)]" />
    </div>
  );
}
