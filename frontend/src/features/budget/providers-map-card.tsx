"use client";

import { useId, useState } from "react";

import { DecorativeImage } from "@/components/ui/decorative-image";
import { Icon } from "@/components/ui/icons";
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
    <section aria-labelledby="empresas-titulo" className="space-y-3 rounded-[18px] border border-line bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <DecorativeImage name="illustrations/route.svg" width={150} height={60} className="h-14 w-[7.5rem] shrink-0 object-contain max-sm:h-10 max-sm:w-24 sm:w-[9.375rem]" />
        <h2 id="empresas-titulo" className="text-xl font-bold text-blue-950">
          {PROVIDERS_MESSAGES.title}
        </h2>
      </div>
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
                  className="h-5 w-5 shrink-0"
                />
                {k.label}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-wrap gap-3 max-sm:flex-col [&>*]:max-sm:w-full [&>*]:max-sm:justify-center">
            {search.embedUrl && !shown ? (
              <button type="button" onClick={() => setShown(true)} className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-blue-800 bg-white px-4 py-2 font-semibold text-blue-800 hover:bg-blue-100">
                <Icon name="pin" className="h-5 w-5 shrink-0" />
                {kind === "van_rental" ? `Ver alquiler de furgonetas en ${municipality}` : `Ver empresas de mudanzas en ${municipality}`}
              </button>
            ) : null}
            <a
              href={search.mapsUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-11 items-center rounded-xl border border-control-border bg-white px-4 py-2 font-semibold text-blue-950 hover:bg-blue-100"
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
              className="h-80 w-full rounded-xl border border-line sm:h-96"
            />
          ) : null}
          <p className="text-sm text-slate-600">{PROVIDERS_MESSAGES.notice}</p>
        </>
      )}
    </section>
  );
}
