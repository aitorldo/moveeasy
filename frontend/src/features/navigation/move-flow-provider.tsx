"use client";

import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { useApp } from "@/features/auth/session-context";
import { ApiError } from "@/lib/api/errors";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import type { FlowData } from "@/lib/navigation/steps";

export type FlowStatus = "loading" | "ready" | "notFound" | "error";

interface FlowValue {
  status: FlowStatus;
  /** Último estado conocido. Un fallo posterior NO lo borra (CL12). */
  data: FlowData | null;
  /** Ruta con la que se cargó `data`: sirve para no actuar con datos de otra pantalla */
  loadedFor: string | null;
  reload: () => void;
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

/**
 * Único punto de carga de los datos del stepper (spec 12, §6; CL8): mudanza, presupuesto guardado y
 * planificador, en paralelo, UNA vez por cambio de ruta (el layout de `/moves/[id]` persiste entre
 * pasos). Lo que devuelve la API es la única fuente: ante un 404 no hay datos que pintar (A01) y se
 * avisa a la cabecera para que limpie la última mudanza (CL9). Un fallo de red conserva el último
 * estado (CL12).
 */
export function MoveFlowProvider({ moveId, children }: { moveId: string; children: ReactNode }) {
  const { api } = useApp();
  const pathname = usePathname();
  const [reloads, setReloads] = useState(0);
  const [state, setState] = useState<{
    status: FlowStatus;
    data: FlowData | null;
    loadedFor: string | null;
  }>({ status: "loading", data: null, loadedFor: null });

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all([
      api.getMove(moveId, signal),
      exists(() => api.budgetInputs(moveId, signal), "BUDGET_INPUTS_NOT_FOUND"),
      exists(() => api.planner(moveId, signal), "PLANNER_NOT_FOUND"),
    ])
      .then(([move, hasBudgetInputs, hasPlanner]) => {
        if (signal.aborted) return;
        const data: FlowData = {
          moveDate: move.move_date,
          rooms: move.rooms.map((room) => ({ itemCount: room.item_count })),
          hasBudgetInputs,
          hasPlanner,
        };
        setState({ status: "ready", data, loadedFor: pathname });
      })
      .catch((error: unknown) => {
        if (signal.aborted) return;
        if (isCode(error, "NOT_FOUND")) {
          // Inexistente, borrada o ajena (la API no distingue): ni datos ni estados (A01)
          setState({ status: "notFound", data: null, loadedFor: pathname });
          notifyMovesChanged(); // la cabecera revalida y limpia lastMoveId (CL9)
          return;
        }
        setState((current) => ({ ...current, status: "error", loadedFor: pathname }));
      });
    return () => controller.abort();
  }, [api, moveId, pathname, reloads]);

  const reload = useCallback(() => setReloads((n) => n + 1), []);
  const value = useMemo(() => ({ ...state, reload }), [state, reload]);
  return <FlowContext value={value}>{children}</FlowContext>;
}

export function useMoveFlow(): FlowValue {
  const value = useContext(FlowContext);
  if (!value) throw new Error("useMoveFlow debe usarse dentro de <MoveFlowProvider>");
  return value;
}
