"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { useOptionalMoveFlow } from "@/features/navigation/move-flow-provider";
import { roomHref, type RoomTab } from "@/lib/rooms/tab";

/**
 * Conmutador de habitaciones (spec 12 §8, R8.1; AC-15). Escritorio: enlaces en una fila que se
 * desplaza DENTRO de su contenedor (con muchas habitaciones no ensancha la página). Móvil: un
 * desplegable nativo. Usa las habitaciones que ya carga el flujo de la mudanza: no pide el detalle
 * de cada una (sin N+1). Conserva la pestaña activa. Son enlaces normales (no `GuardedLink`): una
 * propuesta pendiente no se pierde al cambiar de habitación (queda en el borrador); el aviso de
 * cambios sin guardar solo salta al salir de la mudanza. Con una sola habitación no se muestra.
 */
export function RoomSwitcher({ moveId, roomId, tab }: { moveId: string; roomId: string; tab: RoomTab }) {
  const router = useRouter();
  const rooms = useOptionalMoveFlow()?.rooms;
  if (!rooms || rooms.length < 2) return null;

  return (
    <div className="min-w-0">
      <nav aria-label="Habitaciones de la mudanza" className="hidden min-w-0 md:block">
        <ul className="flex gap-2 overflow-x-auto pb-1">
          {rooms.map((room) => {
            const href = roomHref(moveId, room.id, tab);
            const current = room.id === roomId;
            return (
              <li key={room.id} className="shrink-0">
                <Link
                  href={href ?? "#"}
                  title={room.name}
                  aria-current={current ? "page" : undefined}
                  className="inline-flex min-h-11 max-w-[14rem] shrink-0 items-center rounded border-2 border-slate-400 bg-white px-3 py-2 text-blue-900 hover:bg-slate-100 aria-[current=page]:border-blue-800 aria-[current=page]:bg-blue-50 aria-[current=page]:font-bold"
                >
                  <span className="truncate">{room.name}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="space-y-1 md:hidden">
        <label htmlFor="room-switcher" className="block text-sm font-medium text-slate-900">
          Habitación
        </label>
        <select
          id="room-switcher"
          value={roomId}
          onChange={(event) => {
            const href = roomHref(moveId, event.target.value, tab);
            if (href) router.push(href);
          }}
          className="block min-h-11 w-full min-w-0 rounded border border-slate-500 bg-white px-3 py-2"
        >
          {rooms.map((room) => (
            <option key={room.id} value={room.id}>
              {room.name}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
