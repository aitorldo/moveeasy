"use client";

import type { RoomAnalysis } from "@/lib/api/types";
import { quantityLabel } from "@/lib/inventory/items";
import { warningMessage } from "@/lib/inventory/warnings";

/** Los textos del modelo (nombres de objetos, avisos) se renderizan SIEMPRE como texto. */
export function AnalysisResult({ analysis }: { analysis: RoomAnalysis }) {
  return (
    <section aria-labelledby="resultado-titulo" className="space-y-3">
      <h2 id="resultado-titulo" className="text-xl font-bold">
        Resultado
      </h2>
      <p>
        Volumen total estimado: <strong>{analysis.total_volume_m3} m³</strong> · {analysis.items.length}{" "}
        {analysis.items.length === 1 ? "tipo de objeto" : "tipos de objeto"}
      </p>
      {analysis.warnings.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5 text-sm text-amber-900">
          {analysis.warnings.map((w) => (
            <li key={w}>Aviso: {warningMessage(w)}</li>
          ))}
        </ul>
      ) : null}
      {analysis.items.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[32rem] border-collapse text-left text-sm">
            <caption className="sr-only">Objetos detectados</caption>
            <thead>
              <tr className="border-b border-slate-400">
                <th scope="col" className="py-2 pr-3">Objeto</th>
                <th scope="col" className="py-2 pr-3">Cantidad</th>
                <th scope="col" className="py-2 pr-3">Volumen unitario</th>
                <th scope="col" className="py-2 pr-3">Volumen total</th>
                <th scope="col" className="py-2 pr-3">Confianza</th>
                <th scope="col" className="py-2">Notas</th>
              </tr>
            </thead>
            <tbody>
              {analysis.items.map((item, index) => (
                <tr key={`${item.catalog_key}-${index}`} className="border-b border-slate-200">
                  <th scope="row" className="py-2 pr-3 font-medium">{item.label ?? item.name}</th>
                  <td className="py-2 pr-3">{quantityLabel(item, undefined)}</td>
                  <td className="py-2 pr-3">{item.unit_volume_known === false ? "sin volumen" : `${item.unit_volume_exact_m3 ?? item.unit_volume_m3} m³`}</td>
                  <td className="py-2 pr-3">{item.total_volume_m3} m³</td>
                  <td className="py-2 pr-3">{item.confidence_level}</td>
                  <td className="py-2">
                    {[item.status === "needs_review" ? "sin catalogar" : null, item.is_estimated ? "volumen estimado" : null, item.fragile ? "frágil" : null]
                      .filter(Boolean)
                      .join(", ") || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No se ha detectado ningún objeto en la foto.</p>
      )}
      <details className="rounded border border-slate-300 bg-white p-3">
        <summary className="cursor-pointer font-medium">Ver respuesta cruda (JSON)</summary>
        <pre className="mt-2 overflow-x-auto text-xs">{JSON.stringify(analysis, null, 2)}</pre>
      </details>
    </section>
  );
}
