/**
 * Refresh del access token: una sola petición en vuelo por pestaña (promesa compartida) y
 * serializada entre pestañas con `navigator.locks` (spec 04, RN-2). Con reutilización estricta
 * del refresh en el backend (spec 03, RN-5/RN-18), dos refresh simultáneos con la misma cookie
 * cerrarían la sesión.
 *
 * Entre pestañas los refresh van EN COLA, no se comparten: la cookie la comparte el navegador,
 * así que el segundo refresh usa la cookie ya rotada por el primero y es válido.
 * Limitación documentada: sin `navigator.locks` solo se garantiza dentro de la pestaña.
 */

export const REFRESH_LOCK_NAME = "moveeasy-refresh";

export interface RefreshResult {
  accessToken: string;
  expiresIn: number;
}

export interface LockManagerLike {
  request<T>(name: string, callback: () => Promise<T>): Promise<T>;
}

export interface RefresherOptions {
  doRefresh: () => Promise<RefreshResult>;
  /** `undefined` = el del navegador si existe; `null` = sin locks (solo single-flight). */
  locks?: LockManagerLike | null;
}

/** Adapta `navigator.locks` (modo exclusivo) a la interfaz mínima. */
export function browserLocks(): LockManagerLike | null {
  const locks = (globalThis as { navigator?: { locks?: LockManager } }).navigator?.locks;
  if (!locks) return null;
  return {
    request: <T>(name: string, callback: () => Promise<T>) =>
      locks.request(name, { mode: "exclusive" }, callback) as Promise<T>,
  };
}

export function createRefresher({ doRefresh, locks }: RefresherOptions) {
  const manager = locks === undefined ? browserLocks() : locks;
  let inFlight: Promise<RefreshResult> | null = null;

  async function run(): Promise<RefreshResult> {
    if (!manager) return doRefresh();
    let started = false;
    try {
      return await manager.request(REFRESH_LOCK_NAME, () => {
        started = true;
        return doRefresh();
      });
    } catch (error) {
      // Si el refresh llegó a ejecutarse, su error es real (p. ej. 401): se propaga. Si el
      // gestor de locks falló antes de ejecutarlo, se degrada al refresh de la pestaña.
      if (started) throw error;
      return doRefresh();
    }
  }

  return {
    refresh(): Promise<RefreshResult> {
      if (!inFlight) {
        inFlight = run().finally(() => {
          inFlight = null;
        });
      }
      return inFlight;
    },
  };
}

export type Refresher = ReturnType<typeof createRefresher>;
