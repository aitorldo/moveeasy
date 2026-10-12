"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useApp, useSession } from "@/features/auth/session-context";
import { buildBreadcrumbs, parseRoute, type Breadcrumbs } from "@/lib/navigation/breadcrumbs";
import { createLastMove, resolveActiveMove, type MoveRef } from "@/lib/navigation/last-move";
import { onMovesChanged } from "@/lib/navigation/moves-changed";

interface Resolved {
  /** Mudanza de la URL con la que se resolvió (para ignorar resultados de otra ruta) */
  urlMoveId: string | null;
  active: MoveRef | null;
  notFound: boolean;
}

export interface NavigationData {
  /** `null` mientras se cargan (o sin sesión) */
  moves: MoveRef[] | null;
  /** El listado no se pudo cargar y no hay uno anterior (CL13): error recuperable, no «sin mudanzas» */
  listFailed: boolean;
  active: MoveRef | null;
  notFound: boolean;
  breadcrumbs: Breadcrumbs;
  refresh: () => void;
}

/**
 * Mudanza activa y migas de la cabecera (spec 12, §5). La lista de mudanzas del propio usuario
 * (acotada por el servidor) es la única fuente de validación: el id de la URL y el guardado en
 * `localStorage` solo valen si figuran en ella (A01). Se vuelve a pedir en cada cambio de ruta.
 * Si la sesión deja de estar activa (cierre, caducidad, otra pestaña, cuenta borrada) se borra
 * `lastMoveId` y la lista cacheada (A07).
 */
export function useNavigationData(): NavigationData {
  const { api } = useApp();
  const { state } = useSession();
  const pathname = usePathname();
  const route = useMemo(() => parseRoute(pathname), [pathname]);
  const store = useMemo(() => createLastMove(), []);
  const authenticated = state.status === "authenticated";

  const [moves, setMoves] = useState<MoveRef[] | null>(null);
  const [resolved, setResolved] = useState<Resolved | null>(null);
  const [room, setRoom] = useState<{ id: string; name: string } | null>(null);
  const [reloads, setReloads] = useState(0);
  const [listFailed, setListFailed] = useState(false);

  // Al perder la sesión se descarta lo cacheado (se ajusta durante el render, no en un efecto)
  const [wasAuthenticated, setWasAuthenticated] = useState(authenticated);
  if (authenticated !== wasAuthenticated) {
    setWasAuthenticated(authenticated);
    if (!authenticated) {
      setMoves(null);
      setResolved(null);
      setRoom(null);
      setListFailed(false);
    }
  }

  useEffect(() => {
    if (state.status === "anonymous") store.clear();
  }, [state.status, store]);

  // Crear, renombrar o borrar mudanzas no cambia la ruta: la lista se vuelve a pedir al avisar
  const refresh = useCallback(() => setReloads((n) => n + 1), []);
  useEffect(() => onMovesChanged(refresh), [refresh]);

  const urlMoveId = route.moveId;
  useEffect(() => {
    if (!authenticated) return;
    const controller = new AbortController();
    api
      .listMoves(controller.signal)
      .then((list) => {
        if (controller.signal.aborted) return;
        const refs = list.map((m) => ({ id: m.id, name: m.name, moveDate: m.move_date, updatedAt: m.updated_at, createdAt: m.created_at }));
        setMoves(refs);
        setListFailed(false);
        setResolved({ urlMoveId, ...resolveActiveMove({ moves: refs, urlMoveId, store }) });
      })
      .catch(() => {
        // Sin red o error del servidor: NO se borra nada de lo guardado (R5.10). Si ya había una lista
        // se conserva; si no, se avisa con un error recuperable (CL13), nunca como «sin mudanzas».
        if (!controller.signal.aborted) setListFailed(true);
      });
    return () => controller.abort();
  }, [api, authenticated, pathname, urlMoveId, store, reloads]);

  const roomId = route.roomId;
  useEffect(() => {
    if (!authenticated || roomId === null) return;
    const controller = new AbortController();
    api
      .getRoom(roomId, controller.signal)
      .then((r) => {
        if (!controller.signal.aborted) setRoom({ id: roomId, name: r.name });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [api, authenticated, roomId]);

  const current = authenticated && resolved?.urlMoveId === urlMoveId ? resolved : null;
  const active = current?.active ?? null;
  const breadcrumbs = useMemo(
    () => buildBreadcrumbs(route, { moveName: active?.name ?? null, roomName: room?.id === roomId ? room.name : null }),
    [route, active, room, roomId],
  );
  return {
    moves: authenticated ? moves : null,
    listFailed: authenticated && moves === null && listFailed,
    active,
    notFound: current?.notFound ?? false,
    breadcrumbs,
    refresh,
  };
}
