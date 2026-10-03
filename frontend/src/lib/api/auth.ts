/**
 * Llamadas de autenticación SIN Bearer (usan la cookie de refresh HttpOnly del mismo origen).
 * Las usan la sesión y el login/registro; el resto de la API pasa por `client.ts`.
 */

import { ApiError, networkError, toApiError } from "./errors";
import type { components } from "./schema";
import type { RefreshResult } from "../session/refresher";

type Fetch = typeof fetch;
const defaultFetch: Fetch = (...args) => fetch(...args);

async function post(path: string, fetchFn: Fetch, json?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetchFn(path, {
      method: "POST",
      headers: json === undefined ? { accept: "application/json" } : { accept: "application/json", "content-type": "application/json" },
      body: json === undefined ? undefined : JSON.stringify(json),
      credentials: "same-origin",
    });
  } catch {
    throw networkError();
  }
  if (!response.ok) throw await toApiError(response);
  return response;
}

async function toTokens(response: Response): Promise<RefreshResult> {
  const body = (await response.json().catch(() => null)) as Partial<components["schemas"]["TokenResponse"]> | null;
  if (typeof body?.access_token !== "string" || typeof body.expires_in !== "number") {
    throw new ApiError(response.status, "HTTP_ERROR");
  }
  return { accessToken: body.access_token, expiresIn: body.expires_in };
}

export async function rawRefresh(fetchFn: Fetch = defaultFetch): Promise<RefreshResult> {
  return toTokens(await post("/api/v1/auth/refresh", fetchFn));
}

export async function rawLogin(email: string, password: string, fetchFn: Fetch = defaultFetch): Promise<RefreshResult> {
  return toTokens(await post("/api/v1/auth/login", fetchFn, { email, password }));
}

export async function rawRegister(
  email: string,
  password: string,
  fetchFn: Fetch = defaultFetch,
): Promise<components["schemas"]["RegisterResponse"]> {
  const response = await post("/api/v1/auth/register", fetchFn, { email, password });
  return (await response.json()) as components["schemas"]["RegisterResponse"];
}

export async function rawLogout(fetchFn: Fetch = defaultFetch): Promise<void> {
  await post("/api/v1/auth/logout", fetchFn);
}
