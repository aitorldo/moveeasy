"use client";

import { useSearchParams } from "next/navigation";
import { useMemo, useState, type ReactNode } from "react";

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
import { Icon, type IconName } from "@/components/ui/icons";
import { roomArtClass } from "@/lib/rooms/room-image";

const BTN_PRIMARY =
  "inline-flex min-h-11 max-w-full items-center justify-center gap-2 rounded-xl bg-blue-800 px-4 py-2 font-semibold text-white hover:bg-blue-900";
const BTN_OUTLINE =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-blue-800 bg-white px-4 py-2 font-semibold text-blue-800 hover:bg-blue-100";

/** Tarjeta de habitación: un único enlace con ilustración por tipo, nº de objetos, volumen y pendientes (texto, no solo color). */
function RoomCardView({ room, moveId }: { room: RoomCard; moveId: string }) {
  return (
    <li className="group relative min-w-0 rounded-2xl border border-slate-200 bg-white shadow-sm transition-shadow focus-within:shadow-md hover:border-blue-300 hover:shadow-md">
      <div className="flex sm:flex-col">
        <div
          aria-hidden="true"
          className={`${roomArtClass(room.room_type)} m-2 h-20 w-22 shrink-0 self-center sm:m-0 sm:h-35 sm:w-full sm:self-auto`}
        />
        <div className="min-w-0 flex-1 space-y-1.5 p-3 sm:border-t sm:border-slate-200 sm:p-4">
          <div className="flex flex-wrap items-start justify-between gap-x-2 gap-y-1">
            <h3 className="min-w-0 max-w-full text-lg font-semibold text-blue-950">
              <Link
                href={`/moves/${encodeURIComponent(moveId)}/rooms/${room.id}`}
                title={room.name}
                className="block truncate after:absolute after:inset-0 after:rounded-2xl after:content-[''] hover:underline"
              >
                {room.name}
              </Link>
            </h3>
            {room.pending_review > 0 ? (
              <p className="inline-flex items-center gap-1 rounded-full bg-warn-soft px-2.5 py-0.5 text-xs font-semibold text-warn">
                <Icon name="alert" className="h-3.5 w-3.5 shrink-0" />
                {plural(room.pending_review, "objeto pendiente de revisión", "objetos pendientes de revisión")}
              </p>
            ) : (
              <p className="rounded-full bg-ok-soft px-2.5 py-0.5 text-xs font-semibold text-ok">
                Sin objetos pendientes de revisión
              </p>
            )}
          </div>
          <p className="text-sm text-slate-600">{ROOM_LABELS[room.room_type]}</p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-700">
            <p className="inline-flex items-center gap-1.5">
              <Icon name="box" className="h-4 w-4 shrink-0 text-blue-950" />
              {plural(room.item_count, "objeto", "objetos")}
            </p>
            <p className="inline-flex items-center gap-1.5">
              <Icon name="cube" className="h-4 w-4 shrink-0 text-blue-950" />
              Volumen: {volumeLabel(room.total_volume_m3)}
            </p>
          </div>
        </div>
      </div>
    </li>
  );
}

/** Chip del resumen: círculo `brand-soft` con icono, cifra grande y etiqueta pequeña. */
function SummaryChip({
  icon,
  label,
  warn = false,
  children,
}: {
  icon: IconName;
  label: string;
  warn?: boolean;
  children: ReactNode;
}) {
  return (
    <li className="flex min-w-0 items-center gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3">
      <span
        aria-hidden="true"
        className={`grid h-10 w-10 shrink-0 place-items-center rounded-full ${warn ? "bg-warn-soft text-warn" : "bg-blue-100 text-blue-800"}`}
      >
        <Icon name={icon} className="h-5 w-5" />
      </span>
      <p className="min-w-0">
        <span className="block text-sm text-slate-600">{label}</span>
        <strong className={`block text-2xl font-semibold ${warn ? "text-warn" : "text-blue-950"}`}>{children}</strong>
      </p>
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
  const totalItems = data.rooms.reduce((sum, r) => sum + r.item_count, 0);
  return (
    <div className="space-y-5">
      <p>
        <Link href="/moves" className="inline-flex min-h-11 items-center text-blue-900 underline">
          ← Mis mudanzas
        </Link>
      </p>
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
        <div className="min-w-0 space-y-1 max-sm:w-full">
          <h1 className="text-3xl font-bold text-blue-950">Habitaciones</h1>
          <p className="truncate font-semibold text-slate-900" title={data.name}>
            {data.name}
          </p>
          <p className="text-sm text-slate-600">{date ? `Fecha: ${date}` : "Sin fecha"}</p>
        </div>
        <div className="flex min-w-0 flex-wrap gap-3 max-sm:w-full max-sm:flex-col-reverse [&>*]:max-sm:w-full">
          {data.rooms.length > 0 ? (
            <button type="button" onClick={() => setAdding(true)} className={BTN_OUTLINE}>
              <Icon name="plus" className="h-5 w-5" />
              Añadir habitación
            </button>
          ) : null}
          {lastRoom ? (
            <Link
              href={roomHref(moveId, lastRoom.id, "objects") ?? `/moves/${encodeURIComponent(moveId)}/rooms`}
              title={lastRoom.name}
              className={BTN_PRIMARY}
            >
              <span className="truncate">Continuar en {lastRoom.name}</span>
              <Icon name="arrow-right" className="h-5 w-5 shrink-0" />
            </Link>
          ) : null}
        </div>
      </header>
      <LiveStatus message={status ?? notice} />

      <ul aria-label="Resumen de la mudanza" className="flex flex-wrap gap-3 [&>li]:min-w-48 [&>li]:max-sm:flex-1">
        <SummaryChip icon="cube" label="Volumen total">
          {volumeLabel(data.total_volume_m3)}
        </SummaryChip>
        <SummaryChip icon="alert" label="Objetos por revisar" warn={data.pending_review > 0}>
          {data.pending_review}
        </SummaryChip>
        <SummaryChip icon="box" label="Objetos en total">
          {totalItems}
        </SummaryChip>
      </ul>

      <section aria-labelledby="habitaciones-titulo" className="space-y-3">
        <h2 id="habitaciones-titulo" className="text-xl font-bold text-blue-950">
          Tus habitaciones
        </h2>
        {data.rooms.length === 0 ? (
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-2xl border border-slate-200 bg-white p-5">
            <div aria-hidden="true" className="empty-art h-32 w-40 shrink-0" />
            <div className="space-y-3">
              <p>Esta mudanza aún no tiene habitaciones. Añade la primera.</p>
              <button type="button" onClick={() => setAdding(true)} className={BTN_PRIMARY}>
                Añadir habitación
              </button>
            </div>
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-[repeat(auto-fill,minmax(16.25rem,1fr))]">
            {data.rooms.map((room) => (
              <RoomCardView key={room.id} room={room} moveId={moveId} />
            ))}
            <li className="min-w-0">
              <button
                type="button"
                aria-label="Añadir otra habitación"
                onClick={() => setAdding(true)}
                className="flex h-full min-h-24 w-full flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-blue-300 bg-blue-100 p-4 font-semibold text-blue-800 hover:bg-white sm:min-h-52"
              >
                <span aria-hidden="true" className="grid h-12 w-12 place-items-center rounded-full bg-white">
                  <Icon name="plus" className="h-6 w-6" />
                </span>
                <span aria-hidden="true">Añadir habitación</span>
              </button>
            </li>
          </ul>
        )}
      </section>

      {adding ? (
        <NameDialog
          icon="plus"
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
