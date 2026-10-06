"use client";

import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { Modal } from "@/components/modal";
import { useApp } from "@/features/auth/session-context";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import type { AddItemBody, CatalogEntry, Item, ItemCategory } from "@/lib/api/types";
import {
  CATEGORY_LABELS,
  DIMENSION_MESSAGE,
  MAX_BULK_QUANTITY,
  MAX_QUANTITY,
  parseDimension,
  parseQuantity,
  parseVolume,
  QUANTITY_MESSAGES,
  VOLUME_MESSAGE,
} from "@/lib/inventory/items";
import { MAX_NOTES, NAME_MESSAGES, validateName } from "@/lib/inventory/text";
import { CatalogPicker } from "./catalog-picker";

type Mode = "catalog" | "custom";
type Size = "volume" | "dimensions";

/** Alta manual de un objeto: del catálogo (con buscador) o personalizado (volumen o medidas). */
export function AddItemDialog({
  roomId,
  onAdded,
  onClose,
}: {
  roomId: string;
  onAdded: (item: Item) => void;
  onClose: () => void;
}) {
  const { api } = useApp();
  const [mode, setMode] = useState<Mode>("catalog");
  const [size, setSize] = useState<Size>("volume");
  const [entry, setEntry] = useState<CatalogEntry | null>(null);
  const [category, setCategory] = useState<ItemCategory>("otro");
  const [fragile, setFragile] = useState<boolean | null>(null); // null = el valor del catálogo
  const [boxable, setBoxable] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const nameRef = useRef<HTMLInputElement>(null);
  const quantityRef = useRef<HTMLInputElement>(null);
  const volumeRef = useRef<HTMLInputElement>(null);
  const widthRef = useRef<HTMLInputElement>(null);
  const depthRef = useRef<HTMLInputElement>(null);
  const heightRef = useRef<HTMLInputElement>(null);
  const notesRef = useRef<HTMLTextAreaElement>(null);

  const fragileValue = fragile ?? (mode === "catalog" ? (entry?.fragile_default ?? false) : false);
  const boxableValue = boxable ?? (mode === "catalog" ? (entry?.boxable ?? false) : false);

  function pick(next: CatalogEntry) {
    setEntry(next);
    setFragile(null);
    setBoxable(null);
  }

  function build(): AddItemBody | string {
    const max = mode === "catalog" && entry?.bulk ? MAX_BULK_QUANTITY : MAX_QUANTITY;
    const quantity = parseQuantity(quantityRef.current?.value ?? "", max);
    if ("problem" in quantity) return QUANTITY_MESSAGES[quantity.problem];
    const notes = notesRef.current?.value ?? "";
    if ([...notes].length > MAX_NOTES) return `Las notas no pueden superar los ${MAX_NOTES} caracteres.`;
    const body: AddItemBody = { quantity: quantity.value, notes };
    if (mode === "catalog") {
      if (!entry) return "Elige un objeto del catálogo.";
      body.catalog_key = entry.key;
      if (fragileValue !== entry.fragile_default) body.fragile = fragileValue;
      if (boxableValue !== entry.boxable) body.boxable = boxableValue;
      return body;
    }
    const name = nameRef.current?.value ?? "";
    const problem = validateName(name);
    if (problem) return NAME_MESSAGES[problem];
    body.name = name.trim();
    body.category = category;
    body.fragile = fragileValue;
    body.boxable = boxableValue;
    if (size === "volume") {
      const volume = parseVolume(volumeRef.current?.value ?? "");
      if (!volume) return VOLUME_MESSAGE;
      body.unit_volume_m3 = volume;
    } else {
      const w = parseDimension(widthRef.current?.value ?? "");
      const d = parseDimension(depthRef.current?.value ?? "");
      const h = parseDimension(heightRef.current?.value ?? "");
      if (!w || !d || !h) return DIMENSION_MESSAGE;
      body.dimensions_cm = { width_cm: w, depth_cm: d, height_cm: h };
    }
    return body;
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const body = build();
    if (typeof body === "string") {
      setError(body);
      return;
    }
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      onAdded(await api.addItem(roomId, body));
    } catch (e) {
      setError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
      submitting.current = false;
      setPending(false);
    }
  }

  return (
    <Modal title="Añadir objeto" onClose={pending ? () => undefined : onClose} wide>
      <form onSubmit={submit} noValidate aria-label="Añadir objeto" className="space-y-4">
        <fieldset className="flex gap-4">
          <legend className="mb-1 text-sm font-medium">Tipo de objeto</legend>
          <label className="flex items-center gap-2">
            <input type="radio" name="mode" data-help-id="item_kind" checked={mode === "catalog"} onChange={() => setMode("catalog")} data-autofocus />
            Del catálogo
          </label>
          <label className="flex items-center gap-2">
            <input type="radio" name="mode" data-help-id="item_kind" checked={mode === "custom"} onChange={() => setMode("custom")} />
            Personalizado
          </label>
        </fieldset>

        {mode === "catalog" ? (
          <CatalogPicker selected={entry} onSelect={pick} />
        ) : (
          <div className="space-y-3">
            <Field label="Nombre" name="name" data-help-id="item_name" inputRef={nameRef} maxLength={200} />
            <div className="space-y-1">
              <label htmlFor="item-category" className="block text-sm font-medium">
                Categoría
              </label>
              <select
                id="item-category"
                data-help-id="item_category"
                value={category}
                onChange={(e) => setCategory(e.target.value as ItemCategory)}
                className="block rounded border border-slate-500 bg-white px-3 py-2"
              >
                {(Object.keys(CATEGORY_LABELS) as ItemCategory[]).map((c) => (
                  <option key={c} value={c}>
                    {CATEGORY_LABELS[c]}
                  </option>
                ))}
              </select>
            </div>
            <fieldset className="flex gap-4">
              <legend className="mb-1 text-sm font-medium">Tamaño por unidad</legend>
              <label className="flex items-center gap-2">
                <input type="radio" name="size" checked={size === "volume"} onChange={() => setSize("volume")} />
                Volumen (m³)
              </label>
              <label className="flex items-center gap-2">
                <input type="radio" name="size" checked={size === "dimensions"} onChange={() => setSize("dimensions")} />
                Medidas (cm)
              </label>
            </fieldset>
            {size === "volume" ? (
              <Field label="Volumen por unidad (m³)" name="volume" data-help-id="item_volume" inputRef={volumeRef} inputMode="decimal" hint="Por ejemplo 0,25" />
            ) : (
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Ancho (cm)" name="width" data-help-id="item_width" inputRef={widthRef} inputMode="decimal" />
                <Field label="Fondo (cm)" name="depth" data-help-id="item_depth" inputRef={depthRef} inputMode="decimal" />
                <Field label="Alto (cm)" name="height" data-help-id="item_height" inputRef={heightRef} inputMode="decimal" />
              </div>
            )}
          </div>
        )}

        <Field
          label={entry?.bulk && mode === "catalog" ? `Cantidad (${entry.unit}s, hasta ${MAX_BULK_QUANTITY})` : "Cantidad"}
          name="quantity"
          data-help-id="item_quantity"
          inputRef={quantityRef}
          inputMode="numeric"
          defaultValue="1"
        />
        <div className="flex flex-wrap gap-6">
          <label className="flex items-center gap-2">
            <input type="checkbox" data-help-id="item_fragile" checked={fragileValue} onChange={(e) => setFragile(e.target.checked)} />
            Delicado
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" data-help-id="item_boxable" checked={boxableValue} onChange={(e) => setBoxable(e.target.checked)} />
            Va en caja
          </label>
        </div>
        <div className="space-y-1">
          <label htmlFor="item-notes" className="block text-sm font-medium">
            Notas (opcional)
          </label>
          <textarea
            id="item-notes"
            data-help-id="item_notes"
            ref={notesRef}
            rows={2}
            maxLength={MAX_NOTES + 50}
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
          <SubmitButton pending={pending}>{pending ? "Añadiendo…" : "Añadir objeto"}</SubmitButton>
        </div>
      </form>
    </Modal>
  );
}
