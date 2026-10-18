"use client";

import { createContext, useContext, useEffect, useSyncExternalStore, type ReactNode } from "react";

import { createApp, type App } from "@/lib/app";
import type { SessionState } from "@/lib/session/session";
import { LoadingBlock } from "@/components/state-blocks";

const AppContext = createContext<App | null>(null);

// Una sola app (sesión, cliente, canal) por pestaña, aunque React monte los efectos dos veces
let singleton: App | undefined;
function getApp(): App {
  singleton ??= createApp();
  return singleton;
}

const noopSubscribe = () => () => undefined;
const LOADING: SessionState = { status: "loading", expiresAt: null };

/**
 * Crea la sesión del navegador y la restaura UNA vez (single-flight en `restore`): `StrictMode`
 * ejecuta el efecto dos veces en dev y un segundo refresh con la misma cookie cerraría la sesión.
 */
export function AppProvider({ app, children }: { app?: App; children: ReactNode }) {
  // En el servidor no hay sesión (null); en el navegador, la app de esta pestaña
  const instance = useSyncExternalStore(
    noopSubscribe,
    () => app ?? getApp(),
    () => null,
  );

  useEffect(() => {
    void instance?.session.restore();
  }, [instance]);

  if (!instance) {
    return (
      <div className="p-6">
        <LoadingBlock>Cargando…</LoadingBlock>
      </div>
    );
  }
  return <AppContext value={instance}>{children}</AppContext>;
}

export function useApp(): App {
  const app = useContext(AppContext);
  if (!app) throw new Error("useApp debe usarse dentro de <AppProvider>");
  return app;
}

export function useSession() {
  const { session } = useApp();
  const state = useSyncExternalStore(session.subscribe, session.getState, () => LOADING);
  return { state, session };
}
