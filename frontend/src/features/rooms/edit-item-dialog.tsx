"use client";

import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { Modal } from "@/components/modal";
import { useApp } from "@/features/auth/session-context";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import type { CatalogEntry, Item } from "@/lib/api/types";
import {
  editPatch,
  MAX_BULK_QUANTITY,
  MAX_QUANTITY,
  parseQuantity,
  parseVolume,
  QUANTITY_MESSAGES,
  VOLUME_MESSAGE,
} from "@/lib/inventory/items";
import { MAX_NOTES, NAME_MESSAGES, validateName } from "@/lib/inventory/text";

/** Edición de un objeto: solo se envía lo que cambia. Corregir una cantidad aproximada la confirma. */
export function EditItemDialog({
  item,
  entry,
  onSaved,
  onClose,
}: {
  item: Item;
  entry: CatalogEntry | undefined;
  onSaved: (item: Item | null) => void; // null = sin cambios
  onClose: () => void;
}) {
  const { api } = useApp();
  const [fragile, setFragile] = useState(item.fragile);
  const [boxable, setBoxable] = useState(item.boxable);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const name = useRef<HTMLInputElement>(null);
  const quantity = useRef<HTMLInputElement>(null);
  const volume = useRef<HTMLInputElement>(null);
  const notes = useRef<HTMLTextAreaElement>(null);
  const ownVolume = item.volume_source !== "catalog"; // el volumen de un objeto de catálogo no se edita
  const max = entry?.bulk ? MAX_BULK_QUANTITY : MAX_QUANTITY;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const problem = validateName(name.current?.value ?? "");
    if (problem) return setError(NAME_MESSAGES[problem]);
    const q = parseQuantity(quantity.current?.value ?? "", max);
    if ("problem" in q) return setError(QUANTITY_MESSAGES[q.problem]);
    const noteText = notes.current?.value ?? "";
    if ([...noteText].length > MAX_NOTES) return setError(`Las notas no pueden superar los ${MAX_NOTES} caracteres.`);
    let unitVolume: string | undefined;
    if (ownVolume && (volume.current?.value ?? "").trim() !== "") {
      const parsed = parseVolume(volume.current?.value ?? "");
      if (!parsed) return setError(VOLUME_MESSAGE);
      unitVolume = parsed;
    }
    const patch = editPatch(item, {
      name: name.current?.value ?? "",
      quantity: q.value,
      fragile,
      boxable,
      notes: noteText,
      unitVolume,
    });
    if (Object.keys(patch).length === 0) return onSaved(null);
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      onSaved(await api.updateItem(item.id, patch));
    } catch (e) {
      setError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
      submitting.current = false;
      setPending(false);
    }
  }

  return (
    <Modal title="Editar objeto" onClose={pending ? () => undefined : onClose}>
      <form onSubmit={submit} noValidate aria-label="Editar objeto" className="space-y-3">
        <Field label="Nombre" name="name" data-help-id="item_name" defaultValue={item.name} inputRef={name} data-autofocus maxLength={200} />
        <Field
          label={entry?.bulk ? `Cantidad (${entry.unit}s)` : "Cantidad"}
          name="quantity"
          data-help-id="item_quantity"
          defaultValue={String(item.quantity)}
          inputRef={quantity}
          inputMode="numeric"
          hint={
            item.approximate
              ? "Es una cantidad aproximada. Si la cambias, dejará de serlo."
              : undefined
          }
        />
        {ownVolume ? (
          <Field
            label="Volumen por unidad (m³)"
            name="volume"
            data-help-id="item_volume"
            defaultValue={item.unit_volume_m3 ?? ""}
            inputRef={volume}
            inputMode="decimal"
          />
        ) : null}
        <div className="flex flex-wrap gap-6">
          <label className="flex items-center gap-2">
            <input type="checkbox" data-help-id="item_fragile" checked={fragile} onChange={(e) => setFragile(e.target.checked)} />
            Delicado
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" data-help-id="item_boxable" checked={boxable} onChange={(e) => setBoxable(e.target.checked)} />
            Va en caja
          </label>
        </div>
        <div className="space-y-1">
          <label htmlFor="edit-notes" className="block text-sm font-medium">
            Notas
          </label>
          <textarea
            id="edit-notes"
            data-help-id="item_notes"
            ref={notes}
            defaultValue={item.notes}
            rows={2}
            className="block w-full rounded border border-slate-500 bg-white px-3 py-2"
          />
        </div>
        <Alert>{error}</Alert>
        <div className="flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            disabled={pending}
            className="rounded border border-slate-600 px-4 py-2 text-slate-900 hover:bg-slate-100"
          >
            Cancelar
          </button>
          <SubmitButton pending={pending}>{pending ? "Guardando…" : "Guardar"}</SubmitButton>
        </div>
      </form>
    </Modal>
  );
}
