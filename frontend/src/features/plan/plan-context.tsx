"use client";

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { MAX_ROOMS, type PlanRoom } from "@/lib/plan";

interface PlanValue {
  rooms: readonly PlanRoom[];
  addRoom: (room: PlanRoom) => void;
  removeRoom: (index: number) => void;
  clear: () => void;
  full: boolean;
}

const PlanContext = createContext<PlanValue | null>(null);

/** Habitaciones analizadas, SOLO en memoria: ni fotos ni resultados se guardan en el navegador. */
export function PlanProvider({ children }: { children: ReactNode }) {
  const [rooms, setRooms] = useState<readonly PlanRoom[]>([]);
  const addRoom = useCallback((room: PlanRoom) => setRooms((r) => (r.length >= MAX_ROOMS ? r : [...r, room])), []);
  const removeRoom = useCallback((index: number) => setRooms((r) => r.filter((_, i) => i !== index)), []);
  const clear = useCallback(() => setRooms([]), []);
  const value = useMemo(
    () => ({ rooms, addRoom, removeRoom, clear, full: rooms.length >= MAX_ROOMS }),
    [rooms, addRoom, removeRoom, clear],
  );
  return <PlanContext value={value}>{children}</PlanContext>;
}

export function usePlan(): PlanValue {
  const value = useContext(PlanContext);
  if (!value) throw new Error("usePlan debe usarse dentro de <PlanProvider>");
  return value;
}
