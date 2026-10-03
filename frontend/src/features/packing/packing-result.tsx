"use client";

import type { PackingResult } from "@/lib/api/types";

const BOX_LABELS = { pequena: "Pequeñas", mediana: "Medianas", grande: "Grandes" } as const;
const BOX_SIZES = ["pequena", "mediana", "grande"] as const;

export const MATERIAL_LABELS: Record<string, string> = {
  cinta_adhesiva: "Cinta adhesiva",
  rotulador: "Rotuladores",
  etiqueta: "Etiquetas",
  plastico_burbuja: "Plástico de burbuja",
  papel_embalar: "Papel de embalar",
  film_estirable: "Film estirable",
  manta_proteccion: "Mantas de protección",
  cantonera: "Cantoneras",
};
const UNIT_LABELS: Record<string, string> = { rollo: "rollo(s)", unidad: "unidad(es)", kg: "kg" };

/** Etiquetas de habitación y demás textos se pintan SIEMPRE como texto (nada de HTML). */
export function PackingResultView({ result }: { result: PackingResult }) {
  return (
    <section aria-labelledby="resultado-titulo" className="space-y-5">
      <h2 id="resultado-titulo" className="text-xl font-bold">
        Resultado
      </h2>

      <div className="space-y-1">
        <h3 className="font-semibold">Volumen de la mudanza</h3>
        <ul className="space-y-0.5 text-sm">
          <li>
            Volumen total: <strong>{result.total_volume_m3} m³</strong>
          </li>
          <li>Muebles: {result.furniture_volume_m3} m³</li>
          <li>Contenido en cajas: {result.boxed_volume_m3} m³</li>
        </ul>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full max-w-md border-collapse text-left text-sm">
          <caption className="pb-1 text-left font-semibold">Cajas a comprar</caption>
          <thead className="sr-only">
            <tr>
              <th scope="col">Tamaño</th>
              <th scope="col">Cajas</th>
            </tr>
          </thead>
          <tbody>
            {BOX_SIZES.map((size) => (
              <tr key={size} className="border-b border-slate-200">
                <th scope="row" className="py-1 pr-3 font-medium">{BOX_LABELS[size]}</th>
                <td className="py-1">{result.boxes_to_buy[size]}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-1 text-sm">De las cuales frágiles: {result.fragile_boxes}</p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[34rem] border-collapse text-left text-sm">
          <caption className="pb-1 text-left font-semibold">Cajas por habitación</caption>
          <thead>
            <tr className="border-b border-slate-400">
              <th scope="col" className="py-2 pr-3">Habitación</th>
              <th scope="col" className="py-2 pr-3">Pequeñas</th>
              <th scope="col" className="py-2 pr-3">Medianas</th>
              <th scope="col" className="py-2 pr-3">Grandes</th>
              <th scope="col" className="py-2 pr-3">Frágiles</th>
              <th scope="col" className="py-2 pr-3">Contenido (m³)</th>
              <th scope="col" className="py-2">Muebles (m³)</th>
            </tr>
          </thead>
          <tbody>
            {result.rooms.map((room, index) => (
              <tr key={`${room.label}-${index}`} className="border-b border-slate-200">
                <th scope="row" className="py-2 pr-3 font-medium">{room.label}</th>
                <td className="py-2 pr-3">{room.boxes.pequena}</td>
                <td className="py-2 pr-3">{room.boxes.mediana}</td>
                <td className="py-2 pr-3">{room.boxes.grande}</td>
                <td className="py-2 pr-3">{room.fragile_boxes}</td>
                <td className="py-2 pr-3">{room.content_volume_m3}</td>
                <td className="py-2">{room.furniture_volume_m3}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="space-y-1">
        <h3 className="font-semibold">Materiales de embalaje</h3>
        <ul className="list-disc pl-5 text-sm">
          {result.materials.map((m) => (
            <li key={m.material}>
              {MATERIAL_LABELS[m.material] ?? m.material}: {m.quantity} {UNIT_LABELS[m.unit] ?? m.unit}
            </li>
          ))}
        </ul>
      </div>

      {result.warnings.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5 text-sm text-amber-900">
          {result.warnings.map((w) => (
            <li key={w}>Aviso: {w}</li>
          ))}
        </ul>
      ) : null}

      <p className="text-xs text-slate-700">
        Reglas {result.rules_version} · catálogo {result.catalog_version}
      </p>
      <details className="rounded border border-slate-300 bg-white p-3">
        <summary className="cursor-pointer font-medium">Ver respuesta cruda (JSON)</summary>
        <pre className="mt-2 overflow-x-auto text-xs">{JSON.stringify(result, null, 2)}</pre>
      </details>
    </section>
  );
}
