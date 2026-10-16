"use client";

import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { LiveStatus } from "@/components/live-status";
import { MoveNotFound } from "@/features/navigation/move-not-found";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { useApp } from "@/features/auth/session-context";
import { useResource } from "@/features/common/use-resource";
import { ROOM_TYPES, type RoomCard, type RoomType } from "@/lib/api/types";
import { messageFor, validateInitialItems, type RowInput } from "@/lib/inventory/initial-items";
import { createLastRoom, resolveLastRoom } from "@/lib/rooms/last-room";
import { roomHref } from "@/lib/rooms/tab";
import { saveProposal } from "@/lib/inventory/save";
import { formatMoveDate, plural, ROOM_LABELS, volumeLabel } from "@/lib/inventory/text";
import { InitialItemsFields } from "./initial-items-fields";
import { NameDialog } from "./name-dialog";
import { Icon } from "@/components/ui/icons";

/** Tarjeta de habitación: nº de objetos, volumen y pendientes de revisión (con texto, no solo color). */
function RoomCardView({ room, moveId }: { room: RoomCard; moveId: string }) {
  return (
    <li className="min-w-0 space-y-1 rounded border border-slate-300 bg-white p-4">
      <h3 className="font-semibold">
        <Link
          href={`/moves/${encodeURIComponent(moveId)}/rooms/${room.id}`}
          title={room.name}
          className="block truncate text-blue-900 underline"
        >
          {room.name}
        </Link>
      </h3>
      <p className="text-sm text-slate-700">{ROOM_LABELS[room.room_type]}</p>
      <p>{plural(room.item_count, "objeto", "objetos")}</p>
      <p>Volumen: {volumeLabel(room.total_volume_m3)}</p>
      {room.pending_review > 0 ? (
        <p className="text-sm font-medium text-amber-900">
          <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom" />
          {plural(room.pending_review, "objeto pendiente de revisión", "objetos pendientes de revisión")}
        </p>
      ) : (
        <p className="text-sm text-slate-700">Sin objetos pendientes de revisión</p>
      )}
    </li>
  );
}

/** Paso 1 «Habitaciones» (spec 12, §4): lista, alta y edición de habitaciones, con totales y pendientes. */
export function RoomsPage({ moveId }: { moveId: string }) {
  const { api } = useApp();
  const move = useResource((signal) => api.getMove(moveId, signal), moveId);
  const [adding, setAdding] = useState(false);
  const [roomType, setRoomType] = useState<RoomType>("salon");
  const [initialRows, setInitialRows] = useState<RowInput[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const searchParams = useSearchParams();
  // Aviso de una habitación borrada desde otra pestaña (lista cerrada: un valor desconocido se ignora)
  const notice =
    searchParams.get("aviso") === "habitacion-borrada"
      ? "La habitación ya no existe: se ha borrado desde otra pestaña o dispositivo."
      : null;
  // Última habitación abierta de esta mudanza (R8.3): solo si sigue siendo una de sus habitaciones (A01)
  const lastRoom = useMemo(
    () =>
      move.data
        ? resolveLastRoom(moveId, move.data.rooms.map((r) => ({ id: r.id, name: r.name })), createLastRoom())
        : null,
    [move.data, moveId],
  );

  // Inexistente, borrada en otra pestaña o ajena (404): mensaje y enlace, sin redirigir (spec 12, R5.9)
  const data = move.data;
  if (move.error?.code === "NOT_FOUND") return <MoveNotFound />;
  if (move.loading && !data) {
    return (
      <p role="status" className="text-slate-700">
        Cargando la mudanza…
      </p>
    );
  }
  if (!data) {
    return (
      <div className="space-y-2">
        <p role="alert" className="font-medium text-red-800">
          {move.error?.userMessage}
        </p>
        <button type="button" onClick={move.reload} className="rounded border border-slate-600 px-3 py-1">
          Reintentar
        </button>
      </div>
    );
  }

  const date = formatMoveDate(data.move_date);
  return (
    <div className="space-y-6">
      <p>
        <Link href="/moves" className="text-blue-900 underline">
          ← Mis mudanzas
        </Link>
      </p>
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">Habitaciones</h1>
        <p className="truncate font-semibold" title={data.name}>
          {data.name}
        </p>
        <p className="text-sm text-slate-700">{date ? `Fecha: ${date}` : "Sin fecha"}</p>
        {lastRoom ? (
          <p>
            <Link
              href={roomHref(moveId, lastRoom.id, "objects") ?? `/moves/${encodeURIComponent(moveId)}/rooms`}
              title={lastRoom.name}
              className="inline-flex min-h-11 max-w-full items-center text-blue-900 underline"
            >
              <span className="truncate">Continuar en {lastRoom.name}</span>
            </Link>
          </p>
        ) : null}
        <p>
          Volumen total: <strong>{volumeLabel(data.total_volume_m3)}</strong> ·{" "}
          {data.pending_review > 0
            ? plural(data.pending_review, "objeto pendiente de revisión", "objetos pendientes de revisión")
            : "sin objetos pendientes de revisión"}
        </p>
      </header>
      <LiveStatus message={status ?? notice} />

      <section aria-labelledby="habitaciones-titulo" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="habitaciones-titulo" className="text-xl font-bold">
            Tus habitaciones
          </h2>
          <div className="flex flex-wrap gap-2">
          {data.rooms.length > 0 ? (
            <button
              type="button"
              onClick={() => setAdding(true)}
              className="rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900"
            >
              Añadir habitación
            </button>
          ) : null}
          </div>
        </div>
        {data.rooms.length === 0 ? (
          <div className="space-y-3">
            <p>Esta mudanza aún no tiene habitaciones. Añade la primera.</p>
            <button
              type="button"
              onClick={() => setAdding(true)}
              className="min-h-11 rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900"
            >
              Añadir habitación
            </button>
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {data.rooms.map((room) => (
              <RoomCardView key={room.id} room={room} moveId={moveId} />
            ))}
          </ul>
        )}
      </section>

      {adding ? (
        <NameDialog
          title="Añadir habitación"
          helpId="room_name"
          label="Nombre de la habitación"
          initial=""
          submitLabel="Añadir"
          onClose={() => {
            setAdding(false);
            setInitialRows([]);
          }}
          validate={() => {
            const result = validateInitialItems(initialRows);
            return result.ok ? null : messageFor(result.error);
          }}
          onSubmit={async (name) => {
            const parsed = validateInitialItems(initialRows);
            if (!parsed.ok) throw new Error("filas inválidas"); // ya lo habría parado `validate`
            const created = await api.createRoom(moveId, { name, room_type: roomType });
            let unresolved = 0;
            if (parsed.entries.length > 0) {
              try {
                const saved = await saveProposal(
                  { importItems: api.importItems, updateItem: api.updateItem },
                  created.id,
                  "add",
                  parsed.entries,
                );
                unresolved = saved.failed.length;
              } catch (e) {
                // Importación atómica fallida: no se deja una habitación vacía a medias
                await api.deleteRoom(created.id).catch(() => undefined);
                throw e;
              }
            }
            setStatus(
              unresolved > 0
                ? `Habitación «${name}» añadida; ${plural(unresolved, "objeto quedó", "objetos quedaron")} pendiente${unresolved === 1 ? "" : "s"} de revisión.`
                : `Habitación «${name}» añadida.`,
            );
            setAdding(false);
            setInitialRows([]);
            move.reload();
          }}
        >
          <div className="space-y-1">
            <label htmlFor="room-type" className="block text-sm font-medium text-slate-900">
              Tipo de habitación
            </label>
            <select
              id="room-type"
              data-help-id="room_type"
              value={roomType}
              onChange={(e) => setRoomType(e.target.value as RoomType)}
              className="block rounded border border-slate-500 bg-white px-3 py-2"
            >
              {ROOM_TYPES.map((type) => (
                <option key={type} value={type}>
                  {ROOM_LABELS[type]}
                </option>
              ))}
            </select>
          </div>
          <InitialItemsFields rows={initialRows} onChange={setInitialRows} />
        </NameDialog>
      ) : null}
    </div>
  );
}
