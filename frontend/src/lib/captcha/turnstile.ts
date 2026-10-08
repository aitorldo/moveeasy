/**
 * Cargador propio de Cloudflare Turnstile (spec 03c §9). Sin dependencias npm.
 *
 * El script se pide SOLO desde la pantalla de registro y SOLO desde la URL oficial exacta: no se
 * copia, no se cachea y no pasa por el proxy. Renderizado explícito (`render=explicit`).
 */

export const TURNSTILE_SCRIPT_URL = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
export const REGISTER_ACTION = "register"; // el servidor exige esta misma acción
export const LOAD_TIMEOUT_MS = 15_000;

export interface TurnstileRenderOptions {
  sitekey: string;
  action: string;
  language: string;
  theme: "light" | "dark" | "auto";
  callback: (token: string) => void;
  "expired-callback": () => void;
  "error-callback": (code?: string) => boolean | void;
  "timeout-callback"?: () => void;
}

export interface TurnstileApi {
  render(container: HTMLElement, options: TurnstileRenderOptions): string;
  reset(widgetId: string): void;
  remove(widgetId: string): void;
}

declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

let pending: Promise<TurnstileApi> | null = null;

/** Promesa del API de Turnstile. Se rechaza si el script no carga (bloqueador, red) o tarda. */
export function loadTurnstile(timeoutMs: number = LOAD_TIMEOUT_MS): Promise<TurnstileApi> {
  if (typeof window === "undefined") return Promise.reject(new Error("turnstile: sin navegador"));
  if (window.turnstile) return Promise.resolve(window.turnstile);
  if (pending) return pending;
  pending = new Promise<TurnstileApi>((resolve, reject) => {
    const script = document.createElement("script");
    const fail = () => {
      script.remove();
      pending = null; // permite reintentar
      reject(new Error("turnstile: no se pudo cargar"));
    };
    const timer = setTimeout(fail, timeoutMs);
    script.src = TURNSTILE_SCRIPT_URL;
    script.async = true;
    script.onload = () => {
      clearTimeout(timer);
      if (window.turnstile) resolve(window.turnstile);
      else fail();
    };
    script.onerror = () => {
      clearTimeout(timer);
      fail();
    };
    document.head.appendChild(script);
  });
  return pending;
}

/** Solo para tests: olvida el estado del cargador. */
export function resetTurnstileLoaderForTests(): void {
  pending = null;
  document.querySelectorAll(`script[src="${TURNSTILE_SCRIPT_URL}"]`).forEach((s) => s.remove());
  delete window.turnstile;
}
