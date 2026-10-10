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
  captchaToken?: string,
): Promise<components["schemas"]["RegisterResponse"]> {
  // `captcha_token` solo viaja cuando el registro tiene captcha (spec 03c)
  const body = captchaToken === undefined ? { email, password } : { email, password, captcha_token: captchaToken };
  const response = await post("/api/v1/auth/register", fetchFn, body);
  return (await response.json()) as components["schemas"]["RegisterResponse"];
}

export async function rawLogout(fetchFn: Fetch = defaultFetch): Promise<void> {
  await post("/api/v1/auth/logout", fetchFn);
}

export interface PublicConfig {
  registration: { open: boolean; captcha: { provider: "turnstile"; siteKey: string } | null };
}

/** `GET /config/public` (spec 03c §5.4). Respuesta no reconocida = error: nunca se asume `open`. */
export async function fetchPublicConfig(fetchFn: Fetch = defaultFetch): Promise<PublicConfig> {
  let response: Response;
  try {
    response = await fetchFn("/api/v1/config/public", {
      headers: { accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch {
    throw networkError();
  }
  if (!response.ok) throw await toApiError(response);
  const body = (await response.json().catch(() => null)) as {
    registration?: { open?: unknown; captcha?: { provider?: unknown; site_key?: unknown } | null };
  } | null;
  const registration = body?.registration;
  if (typeof registration?.open !== "boolean") throw new ApiError(response.status, "HTTP_ERROR");
  const captcha = registration.captcha;
  if (!registration.open || !captcha) return { registration: { open: registration.open, captcha: null } };
  if (captcha.provider !== "turnstile" || typeof captcha.site_key !== "string" || captcha.site_key === "") {
    throw new ApiError(response.status, "HTTP_ERROR");
  }
  return { registration: { open: true, captcha: { provider: "turnstile", siteKey: captcha.site_key } } };
}
