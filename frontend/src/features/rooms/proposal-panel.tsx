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
import { Icon } from "@/components/ui/icons";
import { AssignDialog, CustomDialog } from "./resolve-dialogs";

const CELL = "px-3 py-3 [overflow-wrap:anywhere] max-md:block max-md:px-0 max-md:py-1 max-md:before:block max-md:before:text-xs max-md:before:font-medium max-md:before:text-slate-600 max-md:before:content-[attr(data-label)]";
const HEAD = "px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-600";
const RESOLVE = "min-h-11 rounded-xl border px-3 py-2 text-sm font-semibold";
const PROPOSAL_COLUMN_WIDTHS = ["", "md:w-[18%]", "md:w-[14%]", "md:w-[20%]", "md:w-[13%]"] as const;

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
        className="min-h-11 w-24 rounded-xl border border-control-border bg-white px-2 py-1 text-center"
      />
      {entry.approximate ? <span className="ml-2 text-xs text-slate-600">≈ aproximada</span> : null}
      {error ? (
        <p id={`qty-${entry.uid}-error`} className="text-xs text-danger">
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
      <tr key={entry.uid} className="border-b border-line align-middle max-md:mb-3 max-md:block max-md:rounded-2xl max-md:border max-md:border-line max-md:bg-white max-md:p-3">
        <th scope="row" className="min-w-0 break-words px-3 py-3 font-semibold text-blue-950 max-md:block max-md:px-0 max-md:py-0 max-md:text-base">
          {entry.name}
          {entry.custom ? <span className="block text-xs font-normal text-slate-600">Aceptado como personalizado</span> : null}
          {needsReview(entry) ? (
            <span className="mt-2 flex flex-wrap gap-2 font-normal">
              <button type="button" onClick={() => setAssigning(entry)} aria-label={`Asignar ${entry.name} al catálogo`} className={`${RESOLVE} border-warn text-warn hover:bg-warn-soft`}>
                Asignar al catálogo
              </button>
              <button type="button" onClick={() => setCustomizing(entry)} aria-label={`Aceptar ${entry.name} como personalizado`} className={`${RESOLVE} border-warn text-warn hover:bg-warn-soft`}>
                Aceptar como personalizado
              </button>
            </span>
          ) : null}
        </th>
        <td data-label="Cantidad" className={CELL}>
          <QuantityField
            entry={entry}
            catalog={catalog}
            onChange={(q) => replace(entry.uid, (e) => withQuantity(e, q))}
            onInvalid={markInvalid}
          />
        </td>
        <td data-label="Volumen total" className={CELL}>{total ? `${total} m³` : "sin volumen"}</td>
        <td data-label="Categoría" className={CELL}>{entry.category ? categoryLabel(entry.category) : "—"}</td>
        <td data-label="Acciones" className="px-3 py-1 max-md:block max-md:px-0 max-md:pb-0 md:text-right">
          <div className="flex gap-1 md:justify-end">
            <button
              type="button"
              onClick={() => remove(entry.uid)}
              aria-label={`${needsReview(entry) ? "Descartar" : "Quitar"} ${entry.name}`}
              className="inline-grid h-11 min-h-11 w-11 min-w-11 place-items-center rounded-xl text-slate-600 hover:bg-danger-soft hover:text-danger"
            >
              <Icon name="trash" className="h-5 w-5" />
            </button>
          </div>
        </td>
      </tr>
    );
  };

  const table = (title: string, list: ProposalEntry[], id: string, hint?: string, warn = false) =>
    list.length === 0 ? null : (
      <section aria-labelledby={id} className="space-y-2">
        <h3 id={id} className={`flex flex-wrap items-center gap-x-2 font-semibold ${warn ? "text-warn" : "text-blue-950"}`}>
          <Icon name={warn ? "alert" : "box"} className={`h-5 w-5 shrink-0 ${warn ? "" : "text-blue-800"}`} />
          {title} <span className="text-sm font-normal text-slate-600">({plural(list.length, "objeto", "objetos")})</span>
        </h3>
        {hint ? <p className="text-sm text-slate-600">{hint}</p> : null}
        <div>
          <table className="w-full border-collapse text-left text-sm md:table-fixed">
            <caption className="sr-only">{title}</caption>
            <colgroup className="max-md:hidden">
              {PROPOSAL_COLUMN_WIDTHS.map((w, i) => (
                <col key={i} className={w} />
              ))}
            </colgroup>
            <thead className="max-md:sr-only">
              <tr className="border-b border-line">
                <th scope="col" className={HEAD}>Objeto</th>
                <th scope="col" className={HEAD}>Cantidad</th>
                <th scope="col" className={HEAD}>Volumen total</th>
                <th scope="col" className={HEAD}>Categoría</th>
                <th scope="col" className={`${HEAD} md:px-1 md:text-right`}>Acciones</th>
              </tr>
            </thead>
            <tbody className="max-md:block">{list.map(row)}</tbody>
          </table>
        </div>
      </section>
    );

  return (
    <section aria-labelledby="propuesta-titulo" className="space-y-4 rounded-[18px] border border-line bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="propuesta-titulo" className="flex items-center gap-3 text-lg font-bold text-blue-950">
          <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
            <Icon name="sparkles" className="h-5 w-5" />
          </span>
          Propuesta del análisis
        </h2>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-warn-soft px-3 py-1 text-xs font-semibold text-warn">
          <span aria-hidden="true" className="h-2 w-2 rounded-full bg-warn" />
          (sin guardar)
        </span>
      </div>
      <p className="text-sm text-slate-600">
        Revisa la propuesta y corrige lo que quieras. No se guarda en la habitación hasta que pulses «Guardar en la
        habitación». Las cantidades con «≈» son aproximadas: puedes corregirlas.
      </p>
      {warnings.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5 text-sm text-warn">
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
        true,
      )}
      {entries.length === 0 ? <p>La propuesta está vacía.</p> : null}

      <fieldset className="space-y-1">
        <legend className="text-sm font-medium">Al guardar</legend>
        {(Object.keys(MODE_LABELS) as ImportMode[]).map((m) => (
          <label key={m} className="flex min-h-11 items-center gap-2">
            <input type="radio" name="import-mode" data-help-id="import_mode" checked={mode === m} onChange={() => setMode(m)} />
            {MODE_LABELS[m]}
          </label>
        ))}
      </fieldset>
      <Alert>{error ?? (hasInvalid ? "Corrige las cantidades marcadas antes de guardar." : null)}</Alert>
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
        <button
          type="button"
          onClick={() => void save()}
          disabled={saving || hasInvalid || entries.length === 0}
          aria-busy={saving || undefined}
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-blue-800 px-4 py-2 font-semibold text-white hover:bg-blue-900 disabled:cursor-not-allowed disabled:bg-slate-600"
        >
          <Icon name="check" className="h-5 w-5 shrink-0" />
          {saving ? "Guardando…" : "Guardar en la habitación"}
        </button>
        <button
          type="button"
          onClick={() => setDiscarding(true)}
          disabled={saving}
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-control-border bg-white px-4 py-2 font-semibold text-blue-950 hover:bg-blue-100"
        >
          <Icon name="x" className="h-5 w-5 shrink-0" />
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
