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
    <details open className="group/breakdown">
      <summary className="flex min-h-11 cursor-pointer items-center justify-between gap-2 border-t border-line pt-3 text-sm font-semibold text-blue-950">
        Desglose de «{name}»
        <Icon name="chevron-down" className="h-4 w-4 shrink-0 text-slate-600 group-open/breakdown:rotate-180" />
      </summary>
      <ul aria-label={`Desglose del escenario ${name}, en euros con IVA`} className="mt-1 text-sm">
        {scenario.breakdown.map((line) => (
          <li key={line.key} className="flex items-start justify-between gap-3 border-t border-line py-2 first:border-t-0">
            <span className="min-w-0 text-slate-600">
              {line.label}
              {scenario.main_driver === line.key ? <strong className="font-semibold text-blue-950"> · lo que más pesa</strong> : null}
            </span>
            <span className="shrink-0 text-right tabular-nums">
              {ranged ? (
                <span className="block font-semibold text-blue-950">
                  {line.min !== null && line.max !== null ? formatRange(line.min, line.max) : "—"}
                </span>
              ) : null}
              <span className={ranged ? "block text-xs text-slate-600" : "block font-semibold text-blue-950"}>
                {ranged ? "Caso típico: " : "Caso típico "}
                {formatEuros(line.typical)}
              </span>
            </span>
          </li>
        ))}
      </ul>
      {scenario.rounding_note ? <p className="mt-2 text-sm text-slate-600">Las cifras están redondeadas: la suma de las partidas puede no coincidir exactamente con el total.</p> : null}
      {scenario.id === "diy" ? <p className="mt-2 text-sm text-slate-600">La furgoneta elegida puede cambiar según el caso; el desglose corresponde al caso típico.</p> : null}
      <h4 className="mt-3 text-sm font-semibold text-blue-950">Supuestos</h4>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-600">
        {scenario.assumptions.map((a) => (
          <li key={a.key}>{a.text}</li>
        ))}
      </ul>
    </details>
  );
}

/** Tarjeta de un escenario (spec 14j §3.4): cabecera con icono y «Elegido», rango y total típico, descripción, desglose y acción. */
function ScenarioCard({
  scenario,
  chosen,
  choosing,
  onChoose,
}: {
  scenario: BudgetScenario;
  chosen: boolean;
  choosing: boolean;
  onChoose?: (scenario: ScenarioId | null) => void;
}) {
  const label = SCENARIO_LABELS[scenario.id];
  const name = label?.name ?? scenario.id;
  const available = scenario.available && scenario.total;
  return (
    <li
      className={`flex min-w-0 flex-col gap-4 rounded-[18px] bg-white p-5 shadow-sm lg:p-6 ${
        chosen ? "border-2 border-blue-800" : "border border-line"
      } ${available ? "" : "bg-slate-50"}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <h3 className="flex min-w-0 items-center gap-3 font-semibold text-blue-950">
          <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
            <Icon name={scenario.id === "diy" ? "user" : "truck"} className="h-5 w-5" />
          </span>
          <span className="min-w-0 break-words">{name}</span>
        </h3>
        {chosen ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-ok-soft px-2.5 py-0.5 text-xs font-semibold text-ok">
            <Icon name="check" className="h-3.5 w-3.5" />
            Elegido
          </span>
        ) : null}
      </div>
      {available && scenario.total ? (
        <div className="space-y-1">
          <p className="text-xs text-slate-600">Rango estimado</p>
          <p className="text-2xl font-semibold tabular-nums text-blue-950 max-sm:text-xl">{formatRange(scenario.total.min, scenario.total.max)}</p>
          <p className="text-sm text-slate-600">
            Total típico: <strong className="font-semibold text-blue-950">{formatEuros(scenario.total.typical)}</strong>
          </p>
          <p className="text-sm text-slate-600">{label?.summary}</p>
        </div>
      ) : (
        <div className="space-y-1">
          <p className="text-sm text-slate-600">{label?.summary}</p>
          <p className="text-sm font-medium text-slate-800">
            <Icon name="x" className="mr-1 inline-block h-4 w-4 align-text-bottom" />
            No disponible: {REASON_MESSAGES[scenario.reason ?? ""] ?? "no se puede calcular con estos datos."}
          </p>
        </div>
      )}
      {available ? <ScenarioBreakdown scenario={scenario} /> : null}
      <div className="mt-auto">
        {onChoose && scenario.available ? (
          <button
            type="button"
            disabled={choosing}
            aria-label={chosen ? `Quitar elección: ${name}` : `Elegir este escenario: ${name}`}
            onClick={() => onChoose(chosen ? null : (scenario.id as ScenarioId))}
            className={`inline-flex min-h-11 w-full items-center justify-center rounded-xl px-4 py-2 font-semibold disabled:cursor-not-allowed disabled:opacity-60 ${
              chosen ? "text-blue-900 underline hover:bg-blue-100" : "border border-blue-800 bg-white text-blue-800 hover:bg-blue-100"
            }`}
          >
            {chosen ? "Quitar elección" : "Elegir este escenario"}
          </button>
        ) : null}
      </div>
    </li>
  );
}

/** Resultado (spec 11 §11, spec 14j): escenarios en tarjetas con valores en texto, desglose, supuestos, avisos,
 * aviso legal, fecha de los datos y atribución. */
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
      <h2 id="resultado-titulo" ref={heading} tabIndex={-1} className="text-xl font-bold text-blue-950">
        Resultado del presupuesto
      </h2>
      <p aria-live="polite" className="sr-only">
        {BUDGET_MESSAGES.calculated}
      </p>
      <p className="flex items-start gap-3 rounded-2xl border border-blue-200 bg-blue-100 p-4 text-sm text-blue-950">
        <Icon name="info" className="mt-0.5 h-5 w-5 shrink-0 text-blue-800" />
        <span>{budget.disclaimer}</span>
      </p>
      <p className="text-slate-800">
        Volumen de carga: <strong className="text-blue-950">{formatVolume(budget.context.volume_m3.typical)}</strong> a partir de tus{" "}
        {roomCount} {roomCount === 1 ? "habitación" : "habitaciones"}.{" "}
        <a href={moveHref} className="font-medium text-blue-900 underline">
          Revisar el inventario
        </a>
        . Distancia: <strong className="text-blue-950">{formatKm(budget.context.distance.km_used)}</strong>{" "}
        {budget.context.distance.source === "estimated" ? "(aproximada)" : "(corregida por ti)"}.
      </p>

      <ul className="space-y-2">
        {budget.warnings.map((code) =>
          WARNING_MESSAGES[code] ? (
            <li key={code} className="flex items-start gap-2 rounded-xl bg-warn-soft px-3 py-2 text-sm font-medium text-warn">
              <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />
              {WARNING_MESSAGES[code]}
            </li>
          ) : null,
        )}
      </ul>

      <ul aria-label="Comparación de los tres escenarios (importes en euros con IVA incluido)" className="grid items-stretch gap-4 md:grid-cols-2 xl:grid-cols-3">
        {budget.scenarios.map((s) => (
          <ScenarioCard key={s.id} scenario={s} chosen={chosen === s.id} choosing={choosing} onChoose={onChoose} />
        ))}
      </ul>
      {unpriced ? <p className="text-sm text-slate-600">{unpriced}</p> : null}

      <p className="text-sm text-slate-700">
        Versión del tarifario: {budget.tariff_version}
        {from ? `; datos recogidos ${from === to ? `el ${from}` : `entre el ${from} y el ${to}`}` : ""}.
      </p>
      {budget.geo_attribution ? <p className="text-sm text-slate-600">{budget.geo_attribution}</p> : null}
    </section>
  );
}
