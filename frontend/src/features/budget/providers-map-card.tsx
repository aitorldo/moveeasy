"use client";

import { useId, useState } from "react";

import { buildProviderSearch, type ProviderKind } from "@/lib/budget/providers";

export const PROVIDERS_MESSAGES = {
  title: "Empresas cercanas",
  noMunicipality: "Indica el municipio de origen para ver empresas cercanas",
  openMaps: "Abrir en Google Maps",
  notice:
    "Resultados de Google Maps. No son una recomendación ni un presupuesto: confirma precios y disponibilidad con la empresa. Al mostrar el mapa se cargan contenidos de Google.",
} as const;

type KindOption = { kind: ProviderKind; scenario: string; label: string };
const KINDS: readonly [KindOption, KindOption] = [
  { kind: "moving_company", scenario: "company_full", label: "Empresas de mudanzas" },
  { kind: "van_rental", scenario: "diy", label: "Alquiler de furgonetas" },
];

/** Mapa de Google con empresas de la zona de origen (spec 11b §4.2). Informativo: no toca ningún cálculo.
 * El iframe no se carga hasta que el usuario lo pide; sin clave solo hay enlace a Google Maps. */
export function ProvidersMapCard({ municipality, province }: { municipality?: string | null; province?: string | null }) {
  const [kind, setKind] = useState<ProviderKind>("moving_company");
  const [shown, setShown] = useState(false);
  const name = useId();
  const current = KINDS.find((k) => k.kind === kind) ?? KINDS[0];
  const search = buildProviderSearch({ scenario: current.scenario, municipality, province });

  return (
    <section aria-labelledby="empresas-titulo" className="space-y-3 rounded border border-slate-300 p-4">
      <h2 id="empresas-titulo" className="text-xl font-bold">
        {PROVIDERS_MESSAGES.title}
      </h2>
      {!search ? (
        <p>{PROVIDERS_MESSAGES.noMunicipality}</p>
      ) : (
        <>
          <fieldset className="flex flex-wrap gap-x-6 gap-y-1">
            <legend className="sr-only">Qué empresas buscar</legend>
            {KINDS.map((k) => (
              <label key={k.kind} className="flex min-h-11 items-center gap-2">
                <input
                  type="radio"
                  name={name}
                  checked={kind === k.kind}
                  onChange={() => {
                    setKind(k.kind);
                    setShown(false);
                  }}
                />
                {k.label}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-wrap gap-3">
            {search.embedUrl && !shown ? (
              <button type="button" onClick={() => setShown(true)} className="min-h-11 rounded bg-blue-800 px-4 py-2 font-medium text-white">
                {kind === "van_rental" ? `Ver alquiler de furgonetas en ${municipality}` : `Ver empresas de mudanzas en ${municipality}`}
              </button>
            ) : null}
            <a
              href={search.mapsUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-11 items-center rounded border border-blue-800 px-4 py-2 font-medium text-blue-900"
            >
              {PROVIDERS_MESSAGES.openMaps}
              <span className="sr-only"> (se abre en una pestaña nueva)</span>
            </a>
          </div>
          {search.embedUrl && shown ? (
            <iframe
              src={search.embedUrl}
              title={`Mapa de Google con ${current.label.toLowerCase()} en ${municipality}`}
              loading="lazy"
              referrerPolicy="no-referrer-when-downgrade"
              allowFullScreen
              className="h-80 w-full rounded border border-slate-300 sm:h-96"
            />
          ) : null}
          <p className="text-sm text-slate-700">{PROVIDERS_MESSAGES.notice}</p>
        </>
      )}
    </section>
  );
}
