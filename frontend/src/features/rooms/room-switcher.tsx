"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { useOptionalMoveFlow } from "@/features/navigation/move-flow-provider";
import { roomHref, type RoomTab } from "@/lib/rooms/tab";

/**
 * Conmutador de habitaciones (spec 12 §8, R8.1; AC-15; spec 14h §4.1). Escritorio: píldoras que
 * envuelven en varias líneas (con muchas habitaciones no ensanchan la página). Móvil: un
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
        <ul className="flex flex-wrap gap-2">
          {rooms.map((room) => {
            const href = roomHref(moveId, room.id, tab);
            const current = room.id === roomId;
            return (
              <li key={room.id} className="min-w-0">
                <Link
                  href={href ?? "#"}
                  title={room.name}
                  aria-current={current ? "page" : undefined}
                  className="inline-flex min-h-11 max-w-[14rem] shrink-0 items-center rounded-full border border-slate-200 bg-white px-4 py-2 font-semibold text-blue-950 hover:border-blue-300 hover:bg-blue-100 aria-[current=page]:border-blue-950 aria-[current=page]:bg-blue-950 aria-[current=page]:text-white"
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
          className="block min-h-11 w-full min-w-0 rounded-xl border border-control-border bg-white px-3 py-2"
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
