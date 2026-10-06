"use client";

import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { Modal } from "@/components/modal";
import type { CatalogEntry } from "@/lib/api/types";
import { DIMENSION_MESSAGE, parseDimension, parseVolume, VOLUME_MESSAGE } from "@/lib/inventory/items";
import type { Custom } from "@/lib/inventory/proposal";
import { NAME_MESSAGES, validateName } from "@/lib/inventory/text";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import { CatalogPicker } from "./catalog-picker";

/** Cierra el diálogo con un error de la API visible (la acción pudo fallar en el servidor). */
function useAction(run: () => Promise<void>) {
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const busy = useRef(false);
  return {
    error,
    setError,
    pending,
    async go() {
      if (busy.current) return;
      busy.current = true;
      setPending(true);
      setError(null);
      try {
        await run();
      } catch (e) {
        setError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
        busy.current = false;
        setPending(false);
      }
    },
  };
}

/** Asignar un objeto sin catalogar a una entrada del catálogo (RN-8 a). */
export function AssignDialog({
  name,
  onAssign,
  onClose,
}: {
  name: string;
  onAssign: (entry: CatalogEntry) => Promise<void> | void;
  onClose: () => void;
}) {
  const [selected, setSelected] = useState<CatalogEntry | null>(null);
  const action = useAction(async () => {
    if (selected) await onAssign(selected);
  });
  return (
    <Modal title="Asignar al catálogo" onClose={action.pending ? () => undefined : onClose} wide>
      <form
        noValidate
        aria-label="Asignar al catálogo"
        className="space-y-3"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          if (!selected) return action.setError("Elige un objeto del catálogo.");
          void action.go();
        }}
      >
        <p>
          Elige a qué objeto del catálogo corresponde <strong>{name}</strong>. Adoptará su volumen y sus atributos.
        </p>
        <CatalogPicker selected={selected} onSelect={setSelected} />
        <Alert>{action.error}</Alert>
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} disabled={action.pending} className="rounded border border-slate-600 px-4 py-2 hover:bg-slate-100">
            Cancelar
          </button>
          <SubmitButton pending={action.pending}>{action.pending ? "Asignando…" : "Asignar"}</SubmitButton>
        </div>
      </form>
    </Modal>
  );
}

/** Aceptar un objeto sin catalogar como personalizado: nombre, volumen o medidas, delicado y caja (RN-8 b). */
export function CustomDialog({
  initialName,
  onAccept,
  onClose,
}: {
  initialName: string;
  onAccept: (custom: Custom) => Promise<void> | void;
  onClose: () => void;
}) {
  const [size, setSize] = useState<"volume" | "dimensions">("volume");
  const [fragile, setFragile] = useState(false);
  const [boxable, setBoxable] = useState(false);
  const nameRef = useRef<HTMLInputElement>(null);
  const volumeRef = useRef<HTMLInputElement>(null);
  const widthRef = useRef<HTMLInputElement>(null);
  const depthRef = useRef<HTMLInputElement>(null);
  const heightRef = useRef<HTMLInputElement>(null);
  const pendingCustom = useRef<Custom | null>(null);
  const action = useAction(async () => {
    if (pendingCustom.current) await onAccept(pendingCustom.current);
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    const name = nameRef.current?.value ?? "";
    const problem = validateName(name);
    if (problem) return action.setError(NAME_MESSAGES[problem]);
    const custom: Custom = { name: name.trim(), unitVolume: null, dimensions: null, fragile, boxable };
    if (size === "volume") {
      const volume = parseVolume(volumeRef.current?.value ?? "");
      if (!volume) return action.setError(VOLUME_MESSAGE);
      custom.unitVolume = volume;
    } else {
      const w = parseDimension(widthRef.current?.value ?? "");
      const d = parseDimension(depthRef.current?.value ?? "");
      const h = parseDimension(heightRef.current?.value ?? "");
      if (!w || !d || !h) return action.setError(DIMENSION_MESSAGE);
      custom.dimensions = { width_cm: w, depth_cm: d, height_cm: h };
    }
    pendingCustom.current = custom;
    void action.go();
  }

  return (
    <Modal title="Aceptar como personalizado" onClose={action.pending ? () => undefined : onClose}>
      <form onSubmit={submit} noValidate aria-label="Aceptar como personalizado" className="space-y-3">
        <Field label="Nombre" name="name" data-help-id="item_name" defaultValue={initialName} inputRef={nameRef} data-autofocus maxLength={200} />
        <fieldset className="flex gap-4">
          <legend className="mb-1 text-sm font-medium">Tamaño por unidad</legend>
          <label className="flex items-center gap-2">
            <input type="radio" name="size" data-help-id="item_kind" checked={size === "volume"} onChange={() => setSize("volume")} />
            Volumen (m³)
          </label>
          <label className="flex items-center gap-2">
            <input type="radio" name="size" data-help-id="item_kind" checked={size === "dimensions"} onChange={() => setSize("dimensions")} />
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
        <Alert>{action.error}</Alert>
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} disabled={action.pending} className="rounded border border-slate-600 px-4 py-2 hover:bg-slate-100">
            Cancelar
          </button>
          <SubmitButton pending={action.pending}>{action.pending ? "Aceptando…" : "Aceptar"}</SubmitButton>
        </div>
      </form>
    </Modal>
  );
}
