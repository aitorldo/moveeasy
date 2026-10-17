"use client";

import { createContext, useContext, type ReactNode } from "react";

import type { NavigationData } from "./use-navigation-data";

const NavigationDataContext = createContext<NavigationData | null>(null);

/**
 * Lista de mudanzas del usuario y mudanza activa (spec 12, C), cargadas UNA vez por la cabecera
 * (`AppShell`) y compartidas con las pantallas que las necesitan (Inicio): sin segunda petición a
 * `GET /moves` y con la misma validación de `lastMove` (R5.4, R5.5).
 */
export function NavigationDataProvider({ data, children }: { data: NavigationData; children: ReactNode }) {
  return <NavigationDataContext value={data}>{children}</NavigationDataContext>;
}

export function useSharedNavigationData(): NavigationData {
  const value = useContext(NavigationDataContext);
  if (!value) throw new Error("useSharedNavigationData debe usarse dentro de <NavigationDataProvider>");
  return value;
}

/** Como `useSharedNavigationData`, pero `null` fuera del proveedor (pantallas que funcionan sin la cabecera). */
export function useOptionalNavigationData(): NavigationData | null {
  return useContext(NavigationDataContext);
}
