"use client";

import { useState, type FormEvent } from "react";

import { Alert } from "@/components/form";
import { usePlan } from "@/features/plan/plan-context";
import { ROOM_TYPES, type RoomType } from "@/lib/api/types";
import { CATALOG } from "@/lib/catalog/catalog.generated";
import { ITEM_MESSAGES, MAX_ITEMS_PER_ROOM, OTHER_KEY, validateManualRoom, type RoomError, type RowInput } from "@/lib/manual-room";
import { LABEL_MESSAGES, MAX_ROOMS, ROOM_LABELS } from "@/lib/plan";

const emptyRow = (): RowInput => ({ catalogKey: "", quantity: "1", volume: "" });

function messageFor(error: RoomError): string {
  if (error.field === "label") return LABEL_MESSAGES[error.reason];
  if (error.field === "rows") {
    return error.reason === "NO_ITEMS" ? "Añade al menos un objeto." : `Máximo ${MAX_ITEMS_PER_ROOM} objetos por habitación.`;
  }
  return `Objeto ${error.index + 1}: ${ITEM_MESSAGES[error.reason]}`;
}

/** Entrada manual: ayuda de validación; el servidor es la autoridad sobre las claves. */
export function ManualRoomForm() {
  const { rooms, addRoom } = usePlan();
  const [label, setLabel] = useState("");
  const [roomType, setRoomType] = useState<RoomType>("salon");
  const [rows, setRows] = useState<RowInput[]>([emptyRow()]);
  const [error, setError] = useState<string | null>(null);
  const full = rooms.length >= MAX_ROOMS;

  function update(index: number, patch: Partial<RowInput>) {
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const result = validateManualRoom({ label, roomType, rows }, rooms.map((r) => r.label));
    if (!result.ok) {
      setError(messageFor(result.error));
      return;
    }
    addRoom(result.room);
    setError(null);
    setLabel("");
    setRows([emptyRow()]);
  }

  return (
    <form onSubmit={onSubmit} noValidate aria-label="Añadir una habitación a mano" className="space-y-4 rounded border border-slate-300 bg-white p-4">
      <h3 className="font-semibold">Añadir una habitación a mano</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="manual-label" className="block text-sm font-medium">Nombre de la habitación</label>
          <input id="manual-label" data-help-id="packing_room_name" value={label} onChange={(e) => setLabel(e.target.value)} maxLength={200} className="block w-full rounded border border-slate-500 px-3 py-2" />
        </div>
        <div className="space-y-1">
          <label htmlFor="manual-type" className="block text-sm font-medium">Tipo de habitación</label>
          <select id="manual-type" data-help-id="packing_room_type" value={roomType} onChange={(e) => setRoomType(e.target.value as RoomType)} className="block w-full rounded border border-slate-500 bg-white px-3 py-2">
            {ROOM_TYPES.map((t) => (
              <option key={t} value={t}>{ROOM_LABELS[t]}</option>
            ))}
          </select>
        </div>
      </div>
      <fieldset className="space-y-3">
        <legend className="text-sm font-medium">Objetos</legend>
        {rows.map((row, index) => (
          <div key={index} className="grid items-end gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]">
            <div className="space-y-1">
              <label htmlFor={`row-key-${index}`} className="block text-sm">Objeto {index + 1}</label>
              <select id={`row-key-${index}`} data-help-id="packing_item" value={row.catalogKey} onChange={(e) => update(index, { catalogKey: e.target.value })} className="block w-full rounded border border-slate-500 bg-white px-2 py-2">
                <option value="">Elige un objeto…</option>
                {CATALOG.map((item) => (
                  <option key={item.key} value={item.key}>{item.name}</option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor={`row-qty-${index}`} className="block text-sm">Cantidad del objeto {index + 1}</label>
              <input id={`row-qty-${index}`} data-help-id="packing_item_quantity" inputMode="numeric" value={row.quantity} onChange={(e) => update(index, { quantity: e.target.value })} className="block w-full rounded border border-slate-500 px-2 py-2" />
            </div>
            {row.catalogKey === OTHER_KEY ? (
              <div className="space-y-1">
                <label htmlFor={`row-vol-${index}`} className="block text-sm">Volumen estimado del objeto {index + 1} (m³)</label>
                <input id={`row-vol-${index}`} data-help-id="packing_item_volume" inputMode="decimal" value={row.volume} onChange={(e) => update(index, { volume: e.target.value })} className="block w-full rounded border border-slate-500 px-2 py-2" />
              </div>
            ) : (
              <div />
            )}
            {rows.length > 1 ? (
              <button type="button" aria-label={`Quitar el objeto ${index + 1}`} onClick={() => setRows((r) => r.filter((_, i) => i !== index))} className="rounded border border-slate-600 px-3 py-2 text-sm">
                Quitar
              </button>
            ) : (
              <div />
            )}
          </div>
        ))}
        <button type="button" onClick={() => setRows((r) => [...r, emptyRow()])} disabled={rows.length >= MAX_ITEMS_PER_ROOM} className="rounded border border-blue-800 px-3 py-1 text-sm text-blue-900">
          Añadir otro objeto
        </button>
      </fieldset>
      <Alert>{error}</Alert>
      <button type="submit" disabled={full} className="rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900 disabled:bg-slate-600">
        {full ? `Máximo ${MAX_ROOMS} habitaciones` : "Añadir habitación"}
      </button>
    </form>
  );
}
