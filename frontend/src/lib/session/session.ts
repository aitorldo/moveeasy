/**
 * Sesión del navegador (spec 04, RN-1..RN-4). Sin React: el estado se expone con
 * `getState`/`subscribe` (compatible con `useSyncExternalStore`).
 *
 * El access token vive SOLO en una variable de este módulo (memoria): nunca en `localStorage`,
 * `sessionStorage`, URL ni cookies legibles, ni en el estado público ni en los mensajes entre
 * pestañas.
 */

import type { Refresher, RefreshResult } from "./refresher";

export type SessionStatus = "loading" | "authenticated" | "anonymous";

export interface SessionState {
  status: SessionStatus;
  /** Instante (ms epoch) en que caduca el access token; `null` si no hay sesión. */
  expiresAt: number | null;
}

export interface ChannelLike {
  postMessage(message: unknown): void;
  onmessage: ((event: { data: unknown }) => void) | null;
  close(): void;
}

export interface SessionDeps {
  refresher: Pick<Refresher, "refresh">;
  login: (email: string, password: string) => Promise<RefreshResult>;
  logout: () => Promise<void>;
  /** `undefined` = `BroadcastChannel` del navegador si existe; `null` = sin propagación. */
  channel?: ChannelLike | null;
  now?: () => number;
}

export const CHANNEL_NAME = "moveeasy-session";

function browserChannel(): ChannelLike | null {
  if (typeof BroadcastChannel === "undefined") return null;
  return new BroadcastChannel(CHANNEL_NAME) as unknown as ChannelLike;
}

export function createSessionManager(deps: SessionDeps) {
  const now = deps.now ?? Date.now;
  const channel = deps.channel === undefined ? browserChannel() : deps.channel;
  let accessToken: string | null = null;
  let state: SessionState = { status: "loading", expiresAt: null };
  let restoring: Promise<void> | null = null;
  const listeners = new Set<() => void>();

  function setState(next: SessionState) {
    state = next;
    for (const listener of [...listeners]) listener();
  }

  function adopt(result: RefreshResult) {
    accessToken = result.accessToken;
    setState({ status: "authenticated", expiresAt: now() + result.expiresIn * 1000 });
  }

  function clear() {
    accessToken = null;
    setState({ status: "anonymous", expiresAt: null });
  }

  if (channel) {
    channel.onmessage = (event) => {
      const data = event.data as { type?: unknown } | null;
      if (typeof data === "object" && data !== null && data.type === "logout") clear();
    };
  }

  return {
    getState: () => state,
    getAccessToken: () => accessToken,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },

    /** Arranque: restaura la sesión desde la cookie de refresh. Se ejecuta UNA vez por carga. */
    restore(): Promise<void> {
      restoring ??= deps.refresher.refresh().then(
        adopt,
        () => clear(), // 401, red caída...: anónimo, sin reintentos ni bucles
      );
      return restoring;
    },

    async login(email: string, password: string): Promise<void> {
      adopt(await deps.login(email, password));
    },

    /** Refresh reactivo (ante un 401). El error se propaga; quien llama decide cerrar la sesión. */
    async refresh(): Promise<void> {
      adopt(await deps.refresher.refresh());
    },

    async logout(): Promise<void> {
      try {
        await deps.logout();
      } catch {
        // el servidor es idempotente; aunque no responda, esta pestaña queda anónima
      }
      clear();
      channel?.postMessage({ type: "logout" });
    },

    /** Fin de sesión ya confirmado por el servidor (p. ej. cuenta borrada): limpia y avisa. */
    endSession(): void {
      clear();
      channel?.postMessage({ type: "logout" });
    },

    /** La sesión ya no vale (401 tras refresh): solo esta pestaña. */
    expire(): void {
      clear();
    },

    dispose(): void {
      channel?.close();
    },
  };
}

export type SessionManager = ReturnType<typeof createSessionManager>;
