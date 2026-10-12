"use client";

import { useState } from "react";

import { LiveStatus } from "@/components/live-status";
import { MoveNotFound } from "@/features/navigation/move-not-found";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { useApp } from "@/features/auth/session-context";
import { useResource } from "@/features/common/use-resource";
import { ROOM_TYPES, type RoomCard, type RoomType } from "@/lib/api/types";
import { formatMoveDate, plural, volumeLabel } from "@/lib/inventory/text";
import { ROOM_LABELS } from "@/lib/plan";
import { NameDialog } from "./name-dialog";

/** Tarjeta de habitación: nº de objetos, volumen y pendientes de revisión (con texto, no solo color). */
function RoomCardView({ room, moveId }: { room: RoomCard; moveId: string }) {
  return (
    <li className="space-y-1 rounded border border-slate-300 bg-white p-4">
      <h3 className="font-semibold">
        <Link href={`/moves/${encodeURIComponent(moveId)}/rooms/${room.id}`} className="text-blue-900 underline">
          {room.name}
        </Link>
      </h3>
      <p className="text-sm text-slate-700">{ROOM_LABELS[room.room_type]}</p>
      <p>{plural(room.item_count, "objeto", "objetos")}</p>
      <p>Volumen: {volumeLabel(room.total_volume_m3)}</p>
      {room.pending_review > 0 ? (
        <p className="text-sm font-medium text-amber-900">
          <span aria-hidden="true">⚠ </span>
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
  const [status, setStatus] = useState<string | null>(null);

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
        <p>
          Volumen total: <strong>{volumeLabel(data.total_volume_m3)}</strong> ·{" "}
          {data.pending_review > 0
            ? plural(data.pending_review, "objeto pendiente de revisión", "objetos pendientes de revisión")
            : "sin objetos pendientes de revisión"}
        </p>
      </header>
      <LiveStatus message={status} />

      <section aria-labelledby="habitaciones-titulo" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="habitaciones-titulo" className="text-xl font-bold">
            Habitaciones
          </h2>
          <div className="flex flex-wrap gap-2">
          <Link
            href={`/moves/${encodeURIComponent(moveId)}/planner`}
            className="rounded border border-blue-800 px-4 py-2 font-medium text-blue-900 hover:bg-blue-50"
          >
            Planificador
          </Link>
          <Link
            href={`/moves/${encodeURIComponent(moveId)}/budget`}
            className="rounded border border-blue-800 px-4 py-2 font-medium text-blue-900 hover:bg-blue-50"
          >
            Presupuesto
          </Link>
          <Link
            href={`/moves/${encodeURIComponent(moveId)}/packing`}
            className="rounded border border-blue-800 px-4 py-2 font-medium text-blue-900 hover:bg-blue-50"
          >
            Estimar cajas
          </Link>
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
          <ul className="grid gap-3 sm:grid-cols-2">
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
          onClose={() => setAdding(false)}
          onSubmit={async (name) => {
            await api.createRoom(moveId, { name, room_type: roomType });
            setStatus(`Habitación «${name}» añadida.`);
            setAdding(false);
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
        </NameDialog>
      ) : null}
    </div>
  );
}
