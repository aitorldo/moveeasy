/**
 * Composición del lado navegador: una sesión, un cliente y los endpoints por pestaña.
 * Sin React; las features lo consumen a través de su contexto.
 */

import { rawLogin, rawLogout, rawRefresh } from "./api/auth";
import { createApiClient } from "./api/client";
import { createEndpoints } from "./api/endpoints";
import { createPhotoProcessor, type PhotoProcessor } from "./photo/browser";
import { createRefresher } from "./session/refresher";
import { createSessionManager } from "./session/session";

export function createApp(options: { photo?: PhotoProcessor } = {}) {
  const refresher = createRefresher({ doRefresh: () => rawRefresh() });
  const session = createSessionManager({
    refresher,
    login: (email, password) => rawLogin(email, password),
    logout: () => rawLogout(),
  });
  const client = createApiClient({
    getToken: () => session.getAccessToken(),
    refreshToken: () => session.refresh(),
    onSessionExpired: () => session.expire(),
  });
  // El preprocesado de fotos (spec 10) usa el navegador; las pruebas pueden inyectar el suyo
  const photo = options.photo ?? createPhotoProcessor();
  return { session, client, api: createEndpoints(client), photo };
}

export type App = ReturnType<typeof createApp>;
