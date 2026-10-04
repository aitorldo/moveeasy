"use client";

import { useId, useState } from "react";

import { useApp } from "@/features/auth/session-context";
import { useDebouncedValue } from "@/features/common/use-debounced";
import { useResource } from "@/features/common/use-resource";
import type { CatalogEntry } from "@/lib/api/types";
import { categoryLabel } from "@/lib/inventory/items";
import { volumeLabel } from "@/lib/inventory/text";

const SEARCH_DELAY_MS = 250;

/**
 * Buscador del catálogo (GET /catalog?q=). Una petición por pausa de escritura: cada búsqueda
 * cancela la anterior (AbortController) y el navegador revalida con ETag. Los resultados son un
 * grupo de opciones (radio) accesible con teclado; todos los textos se muestran como texto.
 */
export function CatalogPicker({
  selected,
  onSelect,
}: {
  selected: CatalogEntry | null;
  onSelect: (entry: CatalogEntry) => void;
}) {
  const { api } = useApp();
  const [query, setQuery] = useState("");
  const q = useDebouncedValue(query.trim(), SEARCH_DELAY_MS);
  const results = useResource((signal) => api.catalog(q || undefined, signal), `catalog:${q}`);
  const searchId = useId();
  const items = results.data?.items ?? [];

  return (
    <div className="space-y-2">
      <label htmlFor={searchId} className="block text-sm font-medium text-slate-900">
        Buscar en el catálogo
      </label>
      <input
        id={searchId}
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        maxLength={80}
        aria-describedby={`${searchId}-count`}
        className="block w-full rounded border border-slate-500 bg-white px-3 py-2"
      />
      <p id={`${searchId}-count`} role="status" aria-live="polite" className="text-sm text-slate-700">
        {results.error
          ? results.error.userMessage
          : results.loading && !results.data
            ? "Buscando…"
            : items.length === 0
              ? "No hay objetos que coincidan. Prueba con otro nombre o añádelo como personalizado."
              : `${items.length} ${items.length === 1 ? "resultado" : "resultados"}`}
      </p>
      <fieldset className="max-h-56 space-y-1 overflow-y-auto rounded border border-slate-300 p-2">
        <legend className="px-1 text-sm font-medium">Resultados</legend>
        {items.map((entry) => (
          <label key={entry.key} className="flex cursor-pointer items-start gap-2 rounded p-1 hover:bg-slate-100">
            <input
              type="radio"
              name="catalog-entry"
              value={entry.key}
              checked={selected?.key === entry.key}
              onChange={() => onSelect(entry)}
              className="mt-1"
            />
            <span className="text-sm">
              <span className="font-medium">{entry.name}</span>
              <span className="block text-slate-700">
                {categoryLabel(entry.category)} · {volumeLabel(entry.volume_m3)} por {entry.unit}
                {entry.fragile_default ? " · delicado" : ""}
                {entry.bulk ? " · a granel" : ""}
              </span>
            </span>
          </label>
        ))}
      </fieldset>
    </div>
  );
}
