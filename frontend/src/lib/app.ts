/**
 * Composición del lado navegador: una sesión, un cliente y los endpoints por pestaña.
 * Sin React; las features lo consumen a través de su contexto.
 */

import { rawLogin, rawLogout, rawRefresh } from "./api/auth";
import { createApiClient } from "./api/client";
import { createEndpoints } from "./api/endpoints";
import { createRefresher } from "./session/refresher";
import { createSessionManager } from "./session/session";

export function createApp() {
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
  return { session, client, api: createEndpoints(client) };
}

export type App = ReturnType<typeof createApp>;
