"use client";

import { useEffect, useRef } from "react";

import type { Budget, BudgetScenario, ScenarioId } from "@/lib/api/types";
import {
  BUDGET_MESSAGES,
  formatDataDate,
  formatEuros,
  formatKm,
  formatRange,
  formatVolume,
  REASON_MESSAGES,
  SCENARIO_LABELS,
  unavailableMaterialsText,
  WARNING_MESSAGES,
} from "@/lib/budget/budget";
import { Icon } from "@/components/ui/icons";

function ScenarioBreakdown({ scenario }: { scenario: BudgetScenario }) {
  const name = SCENARIO_LABELS[scenario.id]?.name ?? scenario.id;
  const ranged = scenario.breakdown.some((line) => line.min !== null);
  return (
    <details className="rounded border border-slate-300 bg-white p-3">
      <summary className="min-h-11 cursor-pointer py-2 font-medium">Desglose de «{name}»</summary>
      <table className="mt-2 w-full text-left text-sm">
        <caption className="sr-only">Desglose del escenario {name}, en euros con IVA</caption>
        <thead>
          <tr>
            <th scope="col" className="py-1 pr-3">Partida</th>
            {ranged ? <th scope="col" className="py-1 pr-3">Rango</th> : null}
            <th scope="col" className="py-1">Caso típico</th>
          </tr>
        </thead>
        <tbody>
          {scenario.breakdown.map((line) => (
            <tr key={line.key} className="border-t border-slate-200">
              <th scope="row" className="py-1 pr-3 font-normal">
                {line.label}
                {scenario.main_driver === line.key ? <strong> · lo que más pesa</strong> : null}
              </th>
              {ranged ? (
                <td className="py-1 pr-3">{line.min !== null && line.max !== null ? formatRange(line.min, line.max) : "—"}</td>
              ) : null}
              <td className="py-1">{formatEuros(line.typical)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {scenario.rounding_note ? <p className="mt-2 text-sm text-slate-700">Las cifras están redondeadas: la suma de las partidas puede no coincidir exactamente con el total.</p> : null}
      {scenario.id === "diy" ? <p className="mt-2 text-sm text-slate-700">La furgoneta elegida puede cambiar según el caso; el desglose corresponde al caso típico.</p> : null}
      <h4 className="mt-3 font-medium">Supuestos</h4>
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {scenario.assumptions.map((a) => (
          <li key={a.key}>{a.text}</li>
        ))}
      </ul>
    </details>
  );
}

/** Resultado (spec 11 §11): tabla comparativa con `caption` y `scope`, valores en texto, desglose,
 * supuestos, avisos, aviso legal, fecha de los datos y atribución. */
export function BudgetResults({
  budget,
  moveHref,
  roomCount,
  chosen = null,
  choosing = false,
  onChoose,
}: {
  budget: Budget;
  moveHref: string;
  roomCount: number;
  /** Escenario elegido (spec 13): solo se marca; no cambia ningún importe ni aviso */
  chosen?: ScenarioId | null;
  choosing?: boolean;
  /** Elegir un escenario, o `null` para quitar la elección */
  onChoose?: (scenario: ScenarioId | null) => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus(); // el foco pasa al resultado; el aviso `aria-live` lo anuncia
  }, [budget]);

  const from = formatDataDate(budget.tariff_collected_from);
  const to = formatDataDate(budget.tariff_collected_to);
  const unpriced = unavailableMaterialsText(budget.unpriced_materials);
  return (
    <section aria-labelledby="resultado-titulo" className="space-y-4">
      <h2 id="resultado-titulo" ref={heading} tabIndex={-1} className="text-xl font-bold">
        Resultado del presupuesto
      </h2>
      <p aria-live="polite" className="sr-only">
        {BUDGET_MESSAGES.calculated}
      </p>
      <p>
        Volumen de carga: <strong>{formatVolume(budget.context.volume_m3.typical)}</strong> a partir de tus{" "}
        {roomCount} {roomCount === 1 ? "habitación" : "habitaciones"}.{" "}
        <a href={moveHref} className="font-medium text-blue-900 underline">
          Revisar el inventario
        </a>
        . Distancia: <strong>{formatKm(budget.context.distance.km_used)}</strong>{" "}
        {budget.context.distance.source === "estimated" ? "(aproximada)" : "(corregida por ti)"}.
      </p>

      <ul className="space-y-1">
        {budget.warnings.map((code) =>
          WARNING_MESSAGES[code] ? (
            <li key={code} className="text-sm font-medium text-amber-900">
              <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom" />
              {WARNING_MESSAGES[code]}
            </li>
          ) : null,
        )}
      </ul>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[34rem] border-collapse text-left">
          <caption className="pb-2 text-left font-medium">
            Comparación de los tres escenarios (importes en euros con IVA incluido)
          </caption>
          <thead>
            <tr className="border-b border-slate-400">
              <th scope="col" className="py-2 pr-3">Escenario</th>
              <th scope="col" className="py-2 pr-3">Rango estimado</th>
              <th scope="col" className="py-2">Total típico</th>
            </tr>
          </thead>
          <tbody>
            {budget.scenarios.map((s) => {
              const label = SCENARIO_LABELS[s.id];
              return (
                <tr key={s.id} className="border-b border-slate-200 align-top">
                  <th scope="row" className="py-2 pr-3 font-medium">
                    {label?.name ?? s.id}
                    {chosen === s.id ? (
                      <span className="ml-2 inline-block rounded border border-green-800 bg-green-50 px-2 text-sm font-medium text-green-900">
                        <Icon name="check" className="mr-1 inline-block h-4 w-4 align-text-bottom" />Elegido
                      </span>
                    ) : null}
                    <span className="block text-sm font-normal text-slate-700">{label?.summary}</span>
                    {onChoose && s.available ? (
                      <button
                        type="button"
                        disabled={choosing}
                        aria-label={chosen === s.id ? `Quitar elección: ${label?.name ?? s.id}` : `Elegir este escenario: ${label?.name ?? s.id}`}
                        onClick={() => onChoose(chosen === s.id ? null : (s.id as ScenarioId))}
                        className="mt-1 inline-flex min-h-11 items-center rounded border border-blue-800 px-3 py-1 text-sm font-medium text-blue-900 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {chosen === s.id ? "Quitar elección" : "Elegir este escenario"}
                      </button>
                    ) : null}
                  </th>
                  {s.available && s.total ? (
                    <>
                      <td className="py-2 pr-3">{formatRange(s.total.min, s.total.max)}</td>
                      <td className="py-2 text-lg font-bold">{formatEuros(s.total.typical)}</td>
                    </>
                  ) : (
                    <td colSpan={2} className="py-2">
                      <Icon name="x" className="mr-1 inline-block h-4 w-4 align-text-bottom" />
                      No disponible: {REASON_MESSAGES[s.reason ?? ""] ?? "no se puede calcular con estos datos."}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="space-y-2">
        {budget.scenarios
          .filter((s) => s.available)
          .map((s) => (
            <ScenarioBreakdown key={s.id} scenario={s} />
          ))}
      </div>
      {unpriced ? <p className="text-sm text-slate-700">{unpriced}</p> : null}

      <p className="text-sm text-slate-800">
        {budget.disclaimer} Versión del tarifario: {budget.tariff_version}
        {from ? `; datos recogidos ${from === to ? `el ${from}` : `entre el ${from} y el ${to}`}` : ""}.
      </p>
      {budget.geo_attribution ? <p className="text-sm text-slate-700">{budget.geo_attribution}</p> : null}
    </section>
  );
}
