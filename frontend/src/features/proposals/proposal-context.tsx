"use client";

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { useSession } from "@/features/auth/session-context";
import type { ProposalEntry } from "@/lib/inventory/proposal";

export interface RoomProposal {
  entries: ProposalEntry[];
  warnings: string[];
}
const EMPTY: RoomProposal = { entries: [], warnings: [] };

interface Value {
  get: (roomId: string) => RoomProposal;
  /** Añade el resultado de un análisis a la propuesta de la habitación (varias fotos, una propuesta). */
  append: (roomId: string, entries: ProposalEntry[], warnings: string[]) => void;
  update: (roomId: string, change: (entries: ProposalEntry[]) => ProposalEntry[]) => void;
  clear: (roomId: string) => void;
}

const ProposalContext = createContext<Value | null>(null);

/**
 * Propuestas pendientes por habitación, SOLO en memoria del cliente (ni storage ni cookies, ni
 * fotos ni resultados). Se borran al cerrar sesión o al expirar; recargar la página también.
 */
export function ProposalProvider({ children }: { children: ReactNode }) {
  const { state } = useSession();
  const [byRoom, setByRoom] = useState<ReadonlyMap<string, RoomProposal>>(new Map());

  // Cualquier salida del estado «autenticado» (cierre de sesión, caducidad, otra pestaña) borra
  // todas las propuestas. Se ajusta durante el render (patrón recomendado), no en un efecto.
  const authenticated = state.status === "authenticated";
  const [wasAuthenticated, setWasAuthenticated] = useState(authenticated);
  if (authenticated !== wasAuthenticated) {
    setWasAuthenticated(authenticated);
    if (!authenticated) setByRoom(new Map());
  }

  const get = useCallback((roomId: string) => byRoom.get(roomId) ?? EMPTY, [byRoom]);
  const append = useCallback((roomId: string, entries: ProposalEntry[], warnings: string[]) => {
    setByRoom((m) => {
      const current = m.get(roomId) ?? EMPTY;
      const next = new Map(m);
      next.set(roomId, {
        entries: [...current.entries, ...entries],
        warnings: [...new Set([...current.warnings, ...warnings])],
      });
      return next;
    });
  }, []);
  const update = useCallback((roomId: string, change: (entries: ProposalEntry[]) => ProposalEntry[]) => {
    setByRoom((m) => {
      const current = m.get(roomId);
      if (!current) return m;
      const entries = change(current.entries);
      const next = new Map(m);
      if (entries.length === 0) next.delete(roomId);
      else next.set(roomId, { ...current, entries });
      return next;
    });
  }, []);
  const clear = useCallback((roomId: string) => {
    setByRoom((m) => {
      if (!m.has(roomId)) return m;
      const next = new Map(m);
      next.delete(roomId);
      return next;
    });
  }, []);

  const value = useMemo(() => ({ get, append, update, clear }), [get, append, update, clear]);
  return <ProposalContext value={value}>{children}</ProposalContext>;
}

export function useProposals(): Value {
  const value = useContext(ProposalContext);
  if (!value) throw new Error("useProposals debe usarse dentro de <ProposalProvider>");
  return value;
}
