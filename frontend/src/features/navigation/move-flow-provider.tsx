"use client";

import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { useApp, useSession } from "@/features/auth/session-context";
import { ApiError } from "@/lib/api/errors";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import type { MoveDetail, MoveProfile } from "@/lib/api/types";
import { toFlowData, withProfile, type FlowData } from "@/lib/navigation/steps";
import type { RoomRef } from "@/lib/rooms/last-room";

export type FlowStatus = "idle" | "loading" | "ready" | "notFound" | "error";

interface FlowValue {
  /** Mudanza de la que son estos datos (`null` si no hay) */
  moveId: string | null;
  status: FlowStatus;
  /** Último estado conocido DE ESTA mudanza. Un fallo posterior NO lo borra (CL12). */
  data: FlowData | null;
  /** Ruta con la que se cargó `data`: sirve para no actuar con datos de otra pantalla */
  loadedFor: string | null;
  /** Habitaciones de la mudanza (id y nombre), de la MISMA carga: alimentan el conmutador sin N+1 */
  rooms: RoomRef[] | null;
  /** Detalle de la mudanza de la MISMA carga: Inicio lo reutiliza en vez de pedirlo otra vez (spec 14d §2.3) */
  move: MoveDetail | null;
  reload: () => void;
  /**
   * Datos compartidos de la mudanza (spec 13): se piden UNA vez por mudanza (no en cada cambio de
   * ruta) y las pantallas los leen de aquí. Un fallo no tumba el flujo: conserva el último valor.
   */
  profile: MoveProfile | null;
  profileStatus: "loading" | "ready" | "error";
  /** Vuelve a pedir el perfil (tras guardar algo que el servidor reenvía al perfil) */
  reloadProfile: () => void;
  /** Sustituye el perfil con la respuesta de un `PATCH` (sin otra petición) */
  setProfile: (profile: MoveProfile) => void;
  /** Pide la carga si aún no se ha hecho (modo perezoso: p. ej. al abrir el desplegable) */
  ensure: () => void;
  /**
   * Sustituye el estado de los pasos con datos más recientes que ya tiene otra pantalla (Inicio los
   * recalcula al pedir su resumen): la barra lateral y Inicio dicen lo mismo sin una petición más.
   */
  seed: (moveId: string, data: FlowData) => void;
}

const FlowContext = createContext<FlowValue | null>(null);

const isCode = (error: unknown, code: string) => error instanceof ApiError && error.code === code;

/** Lee un recurso que puede no existir todavía: «aún no» (404 esperado) es `false`, no error. */
async function exists(load: () => Promise<unknown>, missingCode: string): Promise<boolean> {
  try {
    await load();
    return true;
  } catch (error) {
    if (isCode(error, missingCode)) return false;
    throw error;
  }
}

interface ProfileSlot {
  forMove: string;
  profile: MoveProfile | null;
  status: "ready" | "error";
}

interface Loaded {
  /** Mudanza a la que pertenecen estos datos: nunca se enseñan con otra (A01) */
  forMove: string;
  status: "ready" | "notFound" | "error";
  data: FlowData | null;
  rooms: RoomRef[] | null;
  move: MoveDetail | null;
  loadedFor: string;
}

/**
 * Único punto de carga del estado de los pasos (spec 12 §6, R5.14; CL8): mudanza, presupuesto guardado
 * y planificador, en paralelo, una vez por cambio de ruta. Lo leen el stepper, el aviso del paso y el
 * desplegable de la cabecera, así que vive en `AppShell`, por encima de todas las pantallas.
 *
 * - `moveId = null`: sin mudanza, nada que cargar.
 * - `eager`: con `true` carga siempre; con `false` es perezoso y solo carga cuando alguien llama a
 *   `ensure()`, de modo que no hay peticiones que nadie pidió. `AppShell` lo usa siempre con `true`
 *   cuando hay mudanza activa: la barra lateral muestra el estado de los pasos en todas las pantallas.
 * - `refreshOnRoute`: vuelve a pedir en cada cambio de ruta (dentro de `/moves/[id]/*`, así el estado
 *   sigue al día tras editar). Con `false` (Inicio, Cuenta, lista) usa la caché: ir a un paso y volver a
 *   Inicio no repite las peticiones de estado.
 * - Con un 404 no hay datos que pintar (A01) y se avisa a la cabecera para limpiar `lastMove` (CL9).
 *   Un fallo de red conserva el último estado (CL12). Al perder la sesión se descarta todo (A07).
 */
export function MoveFlowProvider({
  moveId,
  eager = true,
  refreshOnRoute = true,
  children,
}: {
  moveId: string | null;
  eager?: boolean;
  refreshOnRoute?: boolean;
  children: ReactNode;
}) {
  const { api } = useApp();
  const { state: session } = useSession();
  const currentPath = usePathname();
  // Ruta con la que se (re)carga: sigue a la actual solo si `refreshOnRoute`; si no, se queda con la última
  // (se ajusta durante el render) y volver a Inicio no dispara la carga
  const [pathname, setPathname] = useState(currentPath);
  if (refreshOnRoute && pathname !== currentPath) setPathname(currentPath);
  const authenticated = session.status === "authenticated";
  const [reloads, setReloads] = useState(0);
  const [wantedFor, setWantedFor] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [profileReloads, setProfileReloads] = useState(0);
  const [profileSlot, setProfileSlot] = useState<ProfileSlot | null>(null);

  // Al perder la sesión se descarta lo cargado (se ajusta durante el render, no en un efecto)
  const [wasAuthenticated, setWasAuthenticated] = useState(authenticated);
  if (authenticated !== wasAuthenticated) {
    setWasAuthenticated(authenticated);
    if (!authenticated) {
      setLoaded(null);
      setProfileSlot(null);
      setWantedFor(null);
    }
  }

  const active = authenticated && moveId !== null && (eager || wantedFor === moveId);

  useEffect(() => {
    if (!active || moveId === null) return;
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all([
      api.getMove(moveId, signal),
      exists(() => api.budgetInputs(moveId, signal), "BUDGET_INPUTS_NOT_FOUND"),
      exists(() => api.planner(moveId, signal), "PLANNER_NOT_FOUND"),
    ])
      .then(([move, hasBudgetInputs, hasPlanner]) => {
        if (signal.aborted) return;
        setLoaded({
          forMove: moveId,
          status: "ready",
          data: toFlowData(move, hasBudgetInputs, hasPlanner),
          rooms: move.rooms.map((room) => ({ id: room.id, name: room.name })),
          move,
          loadedFor: pathname,
        });
      })
      .catch((error: unknown) => {
        if (signal.aborted) return;
        if (isCode(error, "NOT_FOUND")) {
          // Inexistente, borrada o ajena (la API no distingue): ni datos ni estados (A01)
          setLoaded({ forMove: moveId, status: "notFound", data: null, rooms: null, move: null, loadedFor: pathname });
          notifyMovesChanged(); // la cabecera revalida y limpia lastMove (CL9)
          return;
        }
        setLoaded((current) => ({
          forMove: moveId,
          status: "error",
          data: current?.forMove === moveId ? current.data : null,
          rooms: current?.forMove === moveId ? current.rooms : null,
          move: current?.forMove === moveId ? current.move : null,
          loadedFor: pathname,
        }));
      });
    return () => controller.abort();
  }, [api, active, moveId, pathname, reloads]);

  // El perfil no depende de la ruta: una petición por mudanza (más las recargas explícitas)
  useEffect(() => {
    if (!active || moveId === null) return;
    const controller = new AbortController();
    const { signal } = controller;
    api
      .moveProfile(moveId, signal)
      .then((profile) => {
        if (!signal.aborted) setProfileSlot({ forMove: moveId, profile, status: "ready" });
      })
      .catch(() => {
        // Un 404 lo trata la carga principal (mudanza ajena): aquí solo se conserva lo que había
        if (signal.aborted) return;
        setProfileSlot((current) => ({
          forMove: moveId,
          profile: current?.forMove === moveId ? current.profile : null,
          status: "error",
        }));
      });
    return () => controller.abort();
  }, [api, active, moveId, profileReloads]);

  const reload = useCallback(() => {
    setReloads((n) => n + 1);
    setProfileReloads((n) => n + 1);
  }, []);
  const reloadProfile = useCallback(() => setProfileReloads((n) => n + 1), []);
  const setProfile = useCallback(
    (profile: MoveProfile) => setProfileSlot({ forMove: profile.move_id, profile, status: "ready" }),
    [],
  );
  const ensure = useCallback(() => setWantedFor(moveId), [moveId]);
  const seed = useCallback((forMove: string, data: FlowData) => {
    setLoaded((current) =>
      current?.forMove === forMove && current.status === "ready"
        ? { ...current, data: { ...data, hasDetails: data.hasDetails ?? current.data?.hasDetails } }
        : current,
    );
  }, []);

  const value = useMemo<FlowValue>(() => {
    const own = authenticated && moveId !== null && loaded?.forMove === moveId ? loaded : null;
    // El perfil de otra mudanza nunca se enseña con esta (A01); sin mudanza (404) tampoco hay perfil
    const mine = authenticated && moveId !== null && profileSlot?.forMove === moveId ? profileSlot : null;
    const profile = own?.status === "notFound" ? null : (mine?.profile ?? null);
    const profileStatus: FlowValue["profileStatus"] = mine?.status ?? "loading";
    const shared = { profile, profileStatus, reloadProfile, setProfile };
    if (own) return { moveId, status: own.status, data: own.data && withProfile(own.data, profile), rooms: own.rooms, move: own.move, loadedFor: own.loadedFor, reload, ensure, seed, ...shared };
    return { moveId, status: active ? "loading" : "idle", data: null, rooms: null, move: null, loadedFor: null, reload, ensure, seed, ...shared };
  }, [authenticated, moveId, loaded, profileSlot, active, reload, ensure, seed, reloadProfile, setProfile]);

  return <FlowContext value={value}>{children}</FlowContext>;
}

export function useMoveFlow(): FlowValue {
  const value = useContext(FlowContext);
  if (!value) throw new Error("useMoveFlow debe usarse dentro de <MoveFlowProvider>");
  return value;
}

/** Como `useMoveFlow`, pero `null` fuera de un proveedor (pantallas que funcionan sin el flujo). */
export function useOptionalMoveFlow(): FlowValue | null {
  return useContext(FlowContext);
}
