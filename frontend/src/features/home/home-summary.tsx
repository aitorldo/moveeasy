"use client";

import type { ReactNode } from "react";

import { Icon, type IconName } from "@/components/ui/icons";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import type { ChecklistField, Field, MoveSummary } from "@/lib/home/summary";
import { stepPath } from "@/lib/navigation/steps";

const LINK = "inline-flex min-h-11 items-center gap-1.5 text-sm font-bold text-blue-900 hover:underline";

function Tile({ icon, label, children }: { icon: IconName; label: string; children: ReactNode }) {
  return (
    <li className={`flex min-w-0 flex-col gap-2 rounded-2xl border border-slate-200 bg-white p-4 sm:flex-row sm:gap-3 lg:flex-col lg:gap-2 2xl:flex-row 2xl:gap-3`}>
      <span aria-hidden="true" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-100 text-blue-900">
        <Icon name={icon} />
      </span>
      <div className="min-w-0 space-y-0.5">
        <p className="text-xs font-semibold text-slate-600">{label}</p>
        {children}
      </div>
    </li>
  );
}

/** Valor de un bloque. El estado va SIEMPRE en texto («Pendiente», «No disponible», «Cargando…»); el icono es decorativo. */
function Value({ field, big = false }: { field: Field; big?: boolean }) {
  if (field.state === "pending") {
    return <span className="inline-flex rounded-full bg-warn-soft px-3 py-0.5 text-xs font-bold text-warn">{field.text}</span>;
  }
  return (
    <p className={`${big ? "text-xl font-extrabold text-blue-950" : "text-sm font-bold text-slate-900"} ${field.state === "ok" ? "" : "text-slate-800"}`}>
      {field.state === "unavailable" ? <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom" /> : null}
      {field.text}
    </p>
  );
}

/**
 * «Resumen de la mudanza» (spec 14e §3.2): volumen, objetos por revisar (con «Ver objetos»), cajas,
 * y presupuesto (el checklist va en «Progreso del planificador»). Solo datos que la app ya tiene; sin desglose de
 * cajas por tamaño.
 */
export function HomeSummary({ moveId, summary, pending }: { moveId: string; summary: MoveSummary; pending: number }) {
  const rooms = stepPath(moveId, "rooms");
  return (
    <section aria-labelledby="resumen-titulo" className="space-y-3">
      <h2 id="resumen-titulo" className="text-lg font-extrabold text-blue-950">
        Resumen de la mudanza
      </h2>
      <ul className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        <Tile icon="cube" label="Volumen total">
          <Value field={summary.volume} big />
        </Tile>
        <Tile icon="alert" label="Revisión">
          <Value field={summary.pending} />
          {pending > 0 && rooms ? (
            <Link href={rooms} className={LINK}>
              Ver objetos
              <Icon name="arrow-right" className="h-3.5 w-3.5" />
            </Link>
          ) : null}
        </Tile>
        <Tile icon="box" label="Cajas estimadas">
          <Value field={summary.boxes} big />
        </Tile>
        <Tile icon="euro" label="Presupuesto orientativo">
          <Value field={summary.budget} />
        </Tile>
      </ul>
    </section>
  );
}

/** Barra y datos del checklist actual: una sola barra (la semántica `progress` con su nombre) y el valor en texto. */
function ChecklistProgress({ checklist }: { checklist: ChecklistField }) {
  if (checklist.percent === null) {
    return checklist.state === "pending" ? (
      <span className="inline-flex rounded-full bg-warn-soft px-3 py-0.5 text-xs font-bold text-warn">{checklist.text}</span>
    ) : (
      <p className="text-sm font-bold text-slate-800">
        {checklist.state === "unavailable" ? <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom" /> : null}
        {checklist.text}
      </p>
    );
  }
  return (
    <div className="max-w-md space-y-1.5">
      <progress
        value={checklist.percent}
        max={100}
        aria-valuenow={checklist.percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Progreso del checklist"
        className="block h-2.5 w-full accent-blue-800"
      />
      <p className="text-sm text-slate-900">
        <span className="mr-2 font-bold">{checklist.percent} %</span>
        <span>{checklist.text}</span>
      </p>
    </div>
  );
}

/**
 * «Progreso del planificador» (spec 14e §3.3, ajuste web). Con objetos por revisar > 0 la misma tarjeta toma la forma de
 * «Siguiente acción recomendada» (ilustración, revisar objetos, «¿Por qué es importante?»); con 0, forma compacta solo
 * con el progreso y un enlace al Planificador. Sin heurística nueva y con una única barra de progreso.
 */
export function PlannerProgress({ moveId, pending, checklist }: { moveId: string; pending: number; checklist: ChecklistField }) {
  const rooms = stepPath(moveId, "rooms");
  const planner = stepPath(moveId, "planner");
  if (pending <= 0 || !rooms) {
    return (
      <section aria-labelledby="progreso-titulo" className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-[18px] border border-slate-200 bg-white p-5">
        <div className="min-w-0 flex-1 basis-64 space-y-2">
          <h2 id="progreso-titulo" className="flex items-center gap-2 text-base font-extrabold text-blue-950">
            <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-100 text-blue-900">
              <Icon name="checklist" className="h-[18px] w-[18px]" />
            </span>
            Progreso del planificador
          </h2>
          <ChecklistProgress checklist={checklist} />
        </div>
        {planner ? (
          <Link href={planner} className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-blue-800 px-5 font-bold text-blue-900 hover:bg-blue-50">
            Ir al planificador
            <Icon name="arrow-right" className="h-4 w-4" />
          </Link>
        ) : null}
      </section>
    );
  }
  return (
    <section aria-labelledby="siguiente-titulo" className="flex flex-wrap items-start gap-x-6 gap-y-4 rounded-[18px] border border-slate-200 bg-white p-5 lg:p-6">
      <div aria-hidden="true" className="next-art hidden h-24 w-24 shrink-0 rounded-full sm:block lg:h-[8.25rem] lg:w-[8.25rem]" />
      <div className="flex min-w-0 flex-1 basis-64 flex-col gap-2.5">
        <p className="inline-flex items-center gap-1.5 text-[0.7rem] font-extrabold uppercase tracking-wider text-blue-900">
          <Icon name="sparkles" className="h-3.5 w-3.5" />
          Siguiente acción recomendada
        </p>
        <h2 id="siguiente-titulo" className="text-xl font-extrabold text-blue-950 lg:text-[1.35rem]">
          Revisa los objetos pendientes
        </h2>
        <p className="text-sm text-slate-600">
          Tienes {pending} {pending === 1 ? "objeto pendiente de revisión" : "objetos pendientes de revisión"}.
        </p>
        <div className="space-y-1">
          <p className="text-xs font-semibold text-slate-600">Progreso del planificador</p>
          <ChecklistProgress checklist={checklist} />
        </div>
        <Link
          href={rooms}
          className="mt-1 inline-flex min-h-12 w-full items-center justify-center gap-2 self-start rounded-xl bg-blue-800 px-6 font-bold text-white hover:bg-blue-900 sm:w-auto"
        >
          Ver objetos pendientes
          <Icon name="arrow-right" className="h-5 w-5" />
        </Link>
      </div>
      <div className="flex-1 basis-64 space-y-1.5 self-start rounded-2xl bg-blue-100 p-4">
        <h3 className="flex items-center gap-2 text-sm font-extrabold text-blue-950">
          <Icon name="lightbulb" className="h-5 w-5 text-blue-900" />
          ¿Por qué es importante?
        </h3>
        <p className="text-sm text-slate-600">
          Los objetos que la IA no ha podido identificar con seguridad pueden cambiar el cálculo de cajas y el presupuesto.
          Revisarlos lo deja más ajustado.
        </p>
      </div>
    </section>
  );
}
