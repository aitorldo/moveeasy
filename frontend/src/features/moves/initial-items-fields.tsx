"use client";

import { CATALOG } from "@/lib/catalog/catalog.generated";
import { INITIAL_ITEMS_MAX, OTHER_KEY, type RowInput } from "@/lib/inventory/initial-items";

const CONTROL = "block min-h-11 w-full rounded border border-slate-500 bg-white px-2 py-2";

export const emptyRow = (): RowInput => ({ catalogKey: "", quantity: "1", volume: "" });

/**
 * Objetos iniciales (opcional) del alta de una habitación: filas de catálogo/cantidad y, solo para
 * «Otro objeto», su volumen. Sin filas no se importa nada. Cada campo con su etiqueta asociada.
 */
export function InitialItemsFields({ rows, onChange }: { rows: RowInput[]; onChange: (rows: RowInput[]) => void }) {
  const update = (index: number, patch: Partial<RowInput>) =>
    onChange(rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));

  return (
    <fieldset className="space-y-3 rounded border border-slate-300 p-3">
      <legend className="px-1 text-sm font-medium">Objetos iniciales (opcional)</legend>
      <p className="text-sm text-slate-700">Si ya sabes qué hay en la habitación, añádelo ahora. También puedes hacerlo después.</p>
      {rows.map((row, index) => (
        <div key={index} className="grid items-end gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]">
          <div className="min-w-0 space-y-1">
            <label htmlFor={`init-key-${index}`} className="block text-sm">
              Objeto {index + 1}
            </label>
            <select
              id={`init-key-${index}`}
              value={row.catalogKey}
              onChange={(e) => update(index, { catalogKey: e.target.value })}
              className={`${CONTROL} min-h-11`}
            >
              <option value="">Elige un objeto…</option>
              {CATALOG.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor={`init-qty-${index}`} className="block text-sm">
              Cantidad del objeto {index + 1}
            </label>
            <input
              id={`init-qty-${index}`}
              inputMode="numeric"
              value={row.quantity}
              onChange={(e) => update(index, { quantity: e.target.value })}
              className={CONTROL}
            />
          </div>
          {row.catalogKey === OTHER_KEY ? (
            <div className="space-y-1">
              <label htmlFor={`init-vol-${index}`} className="block text-sm">
                Volumen estimado del objeto {index + 1} (m³)
              </label>
              <input
                id={`init-vol-${index}`}
                inputMode="decimal"
                value={row.volume}
                onChange={(e) => update(index, { volume: e.target.value })}
                className={CONTROL}
              />
            </div>
          ) : (
            <div />
          )}
          <button
            type="button"
            aria-label={`Quitar el objeto ${index + 1}`}
            onClick={() => onChange(rows.filter((_, i) => i !== index))}
            className="min-h-11 min-w-11 rounded border border-slate-600 px-3 py-2 text-sm hover:bg-slate-100"
          >
            Quitar
          </button>
        </div>
      ))}
      <button
        type="button"
        onClick={() => onChange([...rows, emptyRow()])}
        disabled={rows.length >= INITIAL_ITEMS_MAX}
        className="min-h-11 rounded border border-blue-800 px-3 py-1 text-sm text-blue-900 hover:bg-blue-50 disabled:cursor-not-allowed disabled:text-slate-600"
      >
        Añadir objeto inicial
      </button>
    </fieldset>
  );
}
