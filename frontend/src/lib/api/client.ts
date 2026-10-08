/**
 * Cliente HTTP de la API (spec 04, RN-4/RN-5). Sin React.
 *
 * Refresh REACTIVO: ante un 401 en una petición autenticada se hace UN refresh y UN reintento.
 * Si el refresh falla con 401/403 (sesión muerta) o el reintento vuelve a dar 401, se cierra la
 * sesión. Un fallo transitorio del refresh (red, 503) no tira la sesión.
 */

import { ApiError, networkError, toApiError } from "./errors";

export interface RequestOptions {
  method?: string;
  json?: unknown;
  form?: FormData;
  /** `false` para login/registro: sin Bearer ni refresh ante un 401. */
  auth?: boolean;
  signal?: AbortSignal;
  /** Cabecera `Accept` (por defecto JSON). El *stream* del asistente pide `text/event-stream`. */
  accept?: string;
}

export interface ApiClientDeps {
  fetchFn?: typeof fetch;
  getToken: () => string | null;
  /** Renueva el access token (single-flight en la sesión). Rechaza si no se pudo. */
  refreshToken: () => Promise<void>;
  onSessionExpired: () => void;
}

export function createApiClient(deps: ApiClientDeps) {
  const fetchFn = deps.fetchFn ?? ((...args: Parameters<typeof fetch>) => fetch(...args));

  async function send(path: string, options: RequestOptions, withAuth: boolean): Promise<Response> {
    const headers = new Headers({ accept: options.accept ?? "application/json" });
    const token = withAuth ? deps.getToken() : null;
    if (token) headers.set("authorization", `Bearer ${token}`);
    let body: BodyInit | undefined;
    if (options.form) body = options.form; // el navegador pone el Content-Type con el boundary
    else if (options.json !== undefined) {
      headers.set("content-type", "application/json");
      body = JSON.stringify(options.json);
    }
    try {
      return await fetchFn(path, {
        method: options.method ?? "GET",
        headers,
        body,
        credentials: "same-origin",
        signal: options.signal,
      });
    } catch (error) {
      if ((error as { name?: string })?.name === "AbortError") throw error;
      throw networkError();
    }
  }

  async function parse<T>(response: Response): Promise<T> {
    if (!response.ok) throw await toApiError(response);
    if (response.status === 204) return undefined as T;
    try {
      return (await response.json()) as T;
    } catch {
      throw new ApiError(response.status, "HTTP_ERROR");
    }
  }

  /** Envía con el refresh reactivo (un refresh y un reintento) y devuelve la respuesta SIN leerla. */
  async function perform(path: string, options: RequestOptions): Promise<Response> {
    const authenticated = options.auth !== false;
    const first = await send(path, options, authenticated);
    if (first.status !== 401 || !authenticated) return first;

    const unauthorized = await toApiError(first);
    try {
      await deps.refreshToken();
    } catch (error) {
      // Sesión muerta (refresh rechazado): cerrar. Un fallo transitorio (red, 503): conservar.
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
        deps.onSessionExpired();
        throw unauthorized;
      }
      throw error;
    }
    const retry = await send(path, options, true); // un único reintento
    if (retry.status === 401) {
      deps.onSessionExpired();
      throw await toApiError(retry);
    }
    return retry;
  }

  async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    return parse<T>(await perform(path, options));
  }

  /**
   * Respuesta en *streaming* (SSE): mismo manejo de sesión que `request`, pero devuelve la
   * `Response` para leer su cuerpo poco a poco. Un error HTTP previo al stream es un `ApiError`.
   */
  async function stream(path: string, options: RequestOptions = {}): Promise<Response> {
    const response = await perform(path, { ...options, accept: "text/event-stream" });
    if (!response.ok) throw await toApiError(response);
    return response;
  }

  /**
   * Descarga un fichero binario (p. ej. el PDF de etiquetas): mismo manejo de sesión que `request`
   * (Bearer en la cabecera, nunca en la URL) y devuelve el `Blob`. Un error HTTP es un `ApiError`.
   */
  async function download(path: string, accept: string, options: RequestOptions = {}): Promise<Blob> {
    const response = await perform(path, { ...options, accept });
    if (!response.ok) throw await toApiError(response);
    return response.blob();
  }

  return { request, stream, download };
}

export type ApiClient = ReturnType<typeof createApiClient>;
