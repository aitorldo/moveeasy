"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { LiveStatus } from "@/components/live-status";
import { useApp } from "@/features/auth/session-context";
import { useResource } from "@/features/common/use-resource";
import { NameDialog } from "@/features/moves/name-dialog";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import { ROOM_TYPES, type CatalogEntry, type Item, type ItemCategory, type RoomType } from "@/lib/api/types";
import {
  categoryLabel,
  FILTER_LABELS,
  filterGroups,
  NO_FILTERS,
  type ItemFilter,
} from "@/lib/inventory/items";
import { plural, volumeLabel } from "@/lib/inventory/text";
import { ROOM_LABELS } from "@/lib/plan";
import { AddItemDialog } from "./add-item-dialog";
import { EditItemDialog } from "./edit-item-dialog";
import { ItemGroups } from "./item-table";

/** Detalle de una habitación: objetos por categoría, filtros, alta, edición y borrado. */
export function RoomPage({ moveId, roomId }: { moveId: string; roomId: string }) {
  const { api } = useApp();
  const router = useRouter();
  const room = useResource((signal) => api.getRoom(roomId, signal), roomId);
  const catalogRes = useResource((signal) => api.catalog(undefined, signal), "catalog");
  const [filters, setFilters] = useState(NO_FILTERS);
  const [status, setStatus] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Item | null>(null);
  const [deleting, setDeleting] = useState<Item | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [roomType, setRoomType] = useState<RoomType>("salon");
  const [deletingRoom, setDeletingRoom] = useState(false);
  const [pending, setPending] = useState(false);
  const [dialogError, setDialogError] = useState<string | null>(null);

  const gone = room.error?.code === "NOT_FOUND";
  useEffect(() => {
    if (gone) router.replace(`/moves/${encodeURIComponent(moveId)}`);
  }, [gone, router, moveId]);

  const catalog = useMemo(
    () => new Map<string, CatalogEntry>((catalogRes.data?.items ?? []).map((e) => [e.key, e])),
    [catalogRes.data],
  );
  const data = room.data;
  const visible = useMemo(() => (data ? filterGroups(data.groups, filters) : []), [data, filters]);

  if (gone) return <p role="status">Esta habitación ya no existe. Volviendo a la mudanza…</p>;
  if (room.loading && !data) {
    return (
      <p role="status" className="text-slate-700">
        Cargando la habitación…
      </p>
    );
  }
  if (!data) {
    return (
      <div className="space-y-2">
        <p role="alert" className="font-medium text-red-800">
          {room.error?.userMessage}
        </p>
        <button type="button" onClick={room.reload} className="rounded border border-slate-600 px-3 py-1">
          Reintentar
        </button>
      </div>
    );
  }

  const shown = visible.reduce((n, g) => n + g.items.length, 0);
  const filtering = filters.text.trim() !== "" || filters.category !== "all" || filters.kind !== "all";
  const { totals } = data;

  async function onDeleteItem() {
    if (!deleting || pending) return;
    setPending(true);
    setDialogError(null);
    try {
      await api.deleteItem(deleting.id);
    } catch (e) {
      if (!(e instanceof ApiError && e.code === "NOT_FOUND")) {
        setDialogError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
        setPending(false);
        return;
      }
    }
    setStatus(`Objeto «${deleting.name}» borrado.`);
    setDeleting(null);
    setPending(false);
    room.reload();
  }

  async function onDeleteRoom() {
    if (pending) return;
    setPending(true);
    setDialogError(null);
    try {
      await api.deleteRoom(roomId);
    } catch (e) {
      if (!(e instanceof ApiError && e.code === "NOT_FOUND")) {
        setDialogError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
        setPending(false);
        return;
      }
    }
    router.push(`/moves/${encodeURIComponent(moveId)}`);
  }

  return (
    <div className="space-y-6">
      <p>
        <Link href={`/moves/${encodeURIComponent(moveId)}`} className="text-blue-900 underline">
          ← Volver a la mudanza
        </Link>
      </p>
      <header className="space-y-2">
        <h1 className="text-2xl font-bold">{data.name}</h1>
        <p className="text-sm text-slate-700">{ROOM_LABELS[data.room_type]}</p>
        <p>
          {plural(totals.item_count, "objeto", "objetos")} · <strong>{volumeLabel(totals.total_volume_m3)}</strong>
          {totals.pending_review > 0 ? (
            <>
              {" "}
              ·{" "}
              <span className="font-medium text-amber-900">
                {plural(totals.pending_review, "objeto pendiente de revisión", "objetos pendientes de revisión")} (
                {volumeLabel(totals.provisional_volume_m3)} provisionales)
              </span>
            </>
          ) : null}
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setAdding(true)}
            className="rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900"
          >
            Añadir objeto
          </button>
          <button
            type="button"
            onClick={() => {
              setRoomType(data.room_type);
              setRenaming(true);
            }}
            className="rounded border border-slate-600 px-3 py-2 hover:bg-slate-100"
          >
            Renombrar habitación
          </button>
          <button
            type="button"
            onClick={() => {
              setDialogError(null);
              setDeletingRoom(true);
            }}
            className="rounded border border-red-800 px-3 py-2 text-red-900 hover:bg-red-50"
          >
            Borrar habitación
          </button>
        </div>
      </header>
      <LiveStatus message={status} />

      <form role="search" aria-label="Filtrar objetos" onSubmit={(e) => e.preventDefault()} className="grid gap-3 sm:grid-cols-3">
        <div className="space-y-1">
          <label htmlFor="filtro-texto" className="block text-sm font-medium">
            Buscar por nombre
          </label>
          <input
            id="filtro-texto"
            type="search"
            value={filters.text}
            onChange={(e) => setFilters({ ...filters, text: e.target.value })}
            className="block w-full rounded border border-slate-500 bg-white px-3 py-2"
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="filtro-categoria" className="block text-sm font-medium">
            Categoría
          </label>
          <select
            id="filtro-categoria"
            value={filters.category}
            onChange={(e) => setFilters({ ...filters, category: e.target.value as ItemCategory | "all" })}
            className="block w-full rounded border border-slate-500 bg-white px-3 py-2"
          >
            <option value="all">Todas</option>
            {data.groups.map((g) => (
              <option key={g.category} value={g.category}>
                {categoryLabel(g.category)}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="filtro-tipo" className="block text-sm font-medium">
            Mostrar
          </label>
          <select
            id="filtro-tipo"
            value={filters.kind}
            onChange={(e) => setFilters({ ...filters, kind: e.target.value as ItemFilter })}
            className="block w-full rounded border border-slate-500 bg-white px-3 py-2"
          >
            {(Object.keys(FILTER_LABELS) as ItemFilter[]).map((k) => (
              <option key={k} value={k}>
                {FILTER_LABELS[k]}
              </option>
            ))}
          </select>
        </div>
      </form>
      <p role="status" aria-live="polite" className="text-sm text-slate-700">
        {filtering ? `${plural(shown, "objeto coincide", "objetos coinciden")} con el filtro.` : ""}
      </p>

      {totals.item_count === 0 ? (
        <p>Esta habitación aún no tiene objetos. Añade el primero.</p>
      ) : shown === 0 ? (
        <p>Ningún objeto coincide con el filtro.</p>
      ) : (
        <ItemGroups groups={visible} catalog={catalog} onEdit={setEditing} onDelete={(i) => { setDialogError(null); setDeleting(i); }} />
      )}

      {adding ? (
        <AddItemDialog
          roomId={roomId}
          onClose={() => setAdding(false)}
          onAdded={(item) => {
            setStatus(`Objeto «${item.name}» añadido.`);
            setAdding(false);
            room.reload();
          }}
        />
      ) : null}
      {editing ? (
        <EditItemDialog
          item={editing}
          entry={editing.catalog_key ? catalog.get(editing.catalog_key) : undefined}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            setStatus(saved ? `Objeto «${saved.name}» guardado.` : "Sin cambios que guardar.");
            setEditing(null);
            if (saved) room.reload();
          }}
        />
      ) : null}
      {deleting ? (
        <ConfirmDialog
          title="Borrar objeto"
          confirmLabel="Borrar objeto"
          pending={pending}
          error={dialogError}
          onConfirm={() => void onDeleteItem()}
          onCancel={() => setDeleting(null)}
        >
          <p>
            Se borrará <strong>{deleting.name}</strong> de esta habitación.
          </p>
        </ConfirmDialog>
      ) : null}
      {renaming ? (
        <NameDialog
          title="Renombrar habitación"
          label="Nombre de la habitación"
          initial={data.name}
          submitLabel="Guardar"
          onClose={() => setRenaming(false)}
          onSubmit={async (name) => {
            await api.updateRoom(roomId, { name, room_type: roomType });
            setStatus(`Habitación guardada como «${name}».`);
            setRenaming(false);
            room.reload();
          }}
        >
          <div className="space-y-1">
            <label htmlFor="edit-room-type" className="block text-sm font-medium">
              Tipo de habitación
            </label>
            <select
              id="edit-room-type"
              value={roomType}
              onChange={(e) => setRoomType(e.target.value as RoomType)}
              className="block rounded border border-slate-500 bg-white px-3 py-2"
            >
              {ROOM_TYPES.map((t) => (
                <option key={t} value={t}>
                  {ROOM_LABELS[t]}
                </option>
              ))}
            </select>
          </div>
        </NameDialog>
      ) : null}
      {deletingRoom ? (
        <ConfirmDialog
          title="Borrar habitación"
          confirmLabel="Borrar habitación"
          pending={pending}
          error={dialogError}
          onConfirm={() => void onDeleteRoom()}
          onCancel={() => setDeletingRoom(false)}
        >
          <p>
            Se borrará la habitación <strong>{data.name}</strong> con todos sus objetos. Esta acción no se puede deshacer.
          </p>
        </ConfirmDialog>
      ) : null}
    </div>
  );
}

