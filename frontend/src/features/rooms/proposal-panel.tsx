"use client";

import { useState } from "react";

import { Alert } from "@/components/form";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { useApp } from "@/features/auth/session-context";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import type { CatalogEntry, ImportMode } from "@/lib/api/types";
import { categoryLabel, parseQuantity, QUANTITY_MESSAGES } from "@/lib/inventory/items";
import {
  acceptCustom,
  assignToCatalog,
  maxQuantityFor,
  needsReview,
  totalVolume,
  withQuantity,
  type Custom,
  type ProposalEntry,
} from "@/lib/inventory/proposal";
import { saveProposal, type SaveResult } from "@/lib/inventory/save";
import { plural } from "@/lib/inventory/text";
import { warningMessage } from "@/lib/inventory/warnings";
import { AssignDialog, CustomDialog } from "./resolve-dialogs";

const MODE_LABELS: Record<ImportMode, string> = {
  add: "Añadir a los objetos que ya hay",
  replace_ai: "Reemplazar los detectados por IA que no hayas editado",
};

function QuantityField({
  entry,
  catalog,
  onChange,
  onInvalid,
}: {
  entry: ProposalEntry;
  catalog: ReadonlyMap<string, CatalogEntry>;
  onChange: (quantity: number) => void;
  onInvalid: (uid: string, message: string | null) => void;
}) {
  const [text, setText] = useState(String(entry.quantity));
  const [error, setError] = useState<string | null>(null);
  const max = maxQuantityFor(entry.catalogKey ? catalog.get(entry.catalogKey) : undefined);
  return (
    <div>
      <label className="sr-only" htmlFor={`qty-${entry.uid}`}>
        Cantidad de {entry.name}
      </label>
      <input
        id={`qty-${entry.uid}`}
        inputMode="numeric"
        value={text}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `qty-${entry.uid}-error` : undefined}
        onChange={(e) => {
          setText(e.target.value);
          const parsed = parseQuantity(e.target.value, max);
          if ("problem" in parsed) {
            setError(QUANTITY_MESSAGES[parsed.problem]);
            onInvalid(entry.uid, QUANTITY_MESSAGES[parsed.problem]);
          } else {
            setError(null);
            onInvalid(entry.uid, null);
            onChange(parsed.value);
          }
        }}
        className="w-24 rounded border border-slate-500 px-2 py-1"
      />
      {entry.approximate ? <span className="ml-2 text-xs text-slate-700">≈ aproximada</span> : null}
      {error ? (
        <p id={`qty-${entry.uid}-error`} className="text-xs text-red-800">
          {error}
        </p>
      ) : null}
    </div>
  );
}

/**
 * Propuesta del análisis, EDITABLE y sin guardar (spec 06 §9). «Sin catalogar» se resuelve aquí
 * (asignar, aceptar como personalizado o descartar) y «Guardar en la habitación» importa todo de
 * una vez en modo añadir o reemplazar. Todos los textos (también los del modelo) son texto.
 */
export function ProposalPanel({
  roomId,
  entries,
  warnings,
  catalog,
  onChange,
  onDiscardAll,
  onSaved,
}: {
  roomId: string;
  entries: ProposalEntry[];
  warnings: string[];
  catalog: ReadonlyMap<string, CatalogEntry>;
  onChange: (change: (entries: ProposalEntry[]) => ProposalEntry[]) => void;
  onDiscardAll: () => void;
  onSaved: (result: SaveResult) => void;
}) {
  const { api } = useApp();
  const [mode, setMode] = useState<ImportMode>("add");
  const [invalid, setInvalid] = useState<Record<string, string>>({});
  const [assigning, setAssigning] = useState<ProposalEntry | null>(null);
  const [customizing, setCustomizing] = useState<ProposalEntry | null>(null);
  const [discarding, setDiscarding] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pending = entries.filter(needsReview);
  const catalogued = entries.filter((e) => !needsReview(e));
  const hasInvalid = Object.keys(invalid).length > 0;

  const replace = (uid: string, change: (e: ProposalEntry) => ProposalEntry) =>
    onChange((list) => list.map((e) => (e.uid === uid ? change(e) : e)));
  const markInvalid = (uid: string, message: string | null) =>
    setInvalid((cur) => {
      const next = { ...cur };
      if (message) next[uid] = message;
      else delete next[uid];
      return next;
    });
  const remove = (uid: string) => {
    markInvalid(uid, null);
    onChange((list) => list.filter((e) => e.uid !== uid));
  };

  async function save() {
    if (saving || hasInvalid) return;
    setSaving(true);
    setError(null);
    try {
      onSaved(await saveProposal({ importItems: api.importItems, updateItem: api.updateItem }, roomId, mode, entries));
    } catch (e) {
      // El import es atómico: si falla, NO se guardó nada y la propuesta sigue intacta
      setError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
      setSaving(false);
    }
  }

  const row = (entry: ProposalEntry) => {
    const total = totalVolume(entry);
    return (
      <tr key={entry.uid} className="border-b border-slate-200 align-top">
        <th scope="row" className="py-2 pr-3 font-medium">
          {entry.name}
          {entry.custom ? <span className="block text-xs font-normal text-slate-700">Aceptado como personalizado</span> : null}
        </th>
        <td className="py-2 pr-3">
          <QuantityField
            entry={entry}
            catalog={catalog}
            onChange={(q) => replace(entry.uid, (e) => withQuantity(e, q))}
            onInvalid={markInvalid}
          />
        </td>
        <td className="py-2 pr-3">{total ? `${total} m³` : "sin volumen"}</td>
        <td className="py-2 pr-3">{entry.category ? categoryLabel(entry.category) : "—"}</td>
        <td className="py-2">
          <div className="flex flex-wrap gap-2">
            {needsReview(entry) ? (
              <>
                <button type="button" onClick={() => setAssigning(entry)} aria-label={`Asignar ${entry.name} al catálogo`} className="rounded border border-slate-600 px-2 py-1 hover:bg-slate-100">
                  Asignar al catálogo
                </button>
                <button type="button" onClick={() => setCustomizing(entry)} aria-label={`Aceptar ${entry.name} como personalizado`} className="rounded border border-slate-600 px-2 py-1 hover:bg-slate-100">
                  Aceptar como personalizado
                </button>
              </>
            ) : null}
            <button type="button" onClick={() => remove(entry.uid)} aria-label={`${needsReview(entry) ? "Descartar" : "Quitar"} ${entry.name}`} className="rounded border border-red-800 px-2 py-1 text-red-900 hover:bg-red-50">
              {needsReview(entry) ? "Descartar" : "Quitar"}
            </button>
          </div>
        </td>
      </tr>
    );
  };

  const table = (title: string, list: ProposalEntry[], id: string, hint?: string) =>
    list.length === 0 ? null : (
      <section aria-labelledby={id} className="space-y-2">
        <h3 id={id} className="font-semibold">
          {title} <span className="text-sm font-normal text-slate-700">({plural(list.length, "objeto", "objetos")})</span>
        </h3>
        {hint ? <p className="text-sm text-slate-700">{hint}</p> : null}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[40rem] border-collapse text-left text-sm">
            <caption className="sr-only">{title}</caption>
            <thead>
              <tr className="border-b border-slate-400">
                <th scope="col" className="py-2 pr-3">Objeto</th>
                <th scope="col" className="py-2 pr-3">Cantidad</th>
                <th scope="col" className="py-2 pr-3">Volumen total</th>
                <th scope="col" className="py-2 pr-3">Categoría</th>
                <th scope="col" className="py-2">Acciones</th>
              </tr>
            </thead>
            <tbody>{list.map(row)}</tbody>
          </table>
        </div>
      </section>
    );

  return (
    <section aria-labelledby="propuesta-titulo" className="space-y-4 rounded border-2 border-amber-700 bg-white p-4">
      <h2 id="propuesta-titulo" className="text-xl font-bold">
        Propuesta del análisis <span className="text-sm font-normal text-amber-900">(sin guardar)</span>
      </h2>
      <p className="text-sm">
        Revisa la propuesta y corrige lo que quieras. No se guarda en la habitación hasta que pulses «Guardar en la
        habitación». Las cantidades con «≈» son aproximadas: puedes corregirlas.
      </p>
      {warnings.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5 text-sm text-amber-900">
          {warnings.map((w) => (
            <li key={w}>Aviso: {warningMessage(w)}</li>
          ))}
        </ul>
      ) : null}

      {table("Objetos detectados", catalogued, "propuesta-catalogados")}
      {table(
        "Sin catalogar",
        pending,
        "propuesta-sin-catalogar",
        "No están en el catálogo. Asígnalos a uno, acéptalos como personalizados o descártalos. Si los guardas sin resolver, quedarán pendientes de revisión.",
      )}
      {entries.length === 0 ? <p>La propuesta está vacía.</p> : null}

      <fieldset className="space-y-1">
        <legend className="text-sm font-medium">Al guardar</legend>
        {(Object.keys(MODE_LABELS) as ImportMode[]).map((m) => (
          <label key={m} className="flex items-center gap-2">
            <input type="radio" name="import-mode" data-help-id="import_mode" checked={mode === m} onChange={() => setMode(m)} />
            {MODE_LABELS[m]}
          </label>
        ))}
      </fieldset>
      <Alert>{error ?? (hasInvalid ? "Corrige las cantidades marcadas antes de guardar." : null)}</Alert>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={() => void save()}
          disabled={saving || hasInvalid || entries.length === 0}
          aria-busy={saving || undefined}
          className="rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900 disabled:cursor-not-allowed disabled:bg-slate-600"
        >
          {saving ? "Guardando…" : "Guardar en la habitación"}
        </button>
        <button
          type="button"
          onClick={() => setDiscarding(true)}
          disabled={saving}
          className="rounded border border-slate-600 px-4 py-2 hover:bg-slate-100"
        >
          Descartar la propuesta
        </button>
      </div>

      {assigning ? (
        <AssignDialog
          name={assigning.name}
          onClose={() => setAssigning(null)}
          onAssign={(cat) => {
            replace(assigning.uid, (e) => assignToCatalog(e, cat));
            setAssigning(null);
          }}
        />
      ) : null}
      {customizing ? (
        <CustomDialog
          initialName={customizing.name}
          onClose={() => setCustomizing(null)}
          onAccept={(custom: Custom) => {
            replace(customizing.uid, (e) => acceptCustom(e, custom));
            setCustomizing(null);
          }}
        />
      ) : null}
      {discarding ? (
        <ConfirmDialog
          title="Descartar la propuesta"
          confirmLabel="Descartar propuesta"
          pending={false}
          onCancel={() => setDiscarding(false)}
          onConfirm={() => {
            setDiscarding(false);
            onDiscardAll();
          }}
        >
          <p>Se perderá la propuesta sin guardar. El análisis ya ha consumido cuota.</p>
        </ConfirmDialog>
      ) : null}
    </section>
  );
}
