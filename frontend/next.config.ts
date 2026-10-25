import type { NextConfig } from "next";

import { securityHeaders } from "./src/lib/security/csp";

// Solo dev: hosts desde los que se abre el servidor de desarrollo (túnel HTTPS para probar con el
// móvil). Sin esto Next bloquea /_next/* de otros orígenes y la página se queda en «Cargando…».
// Nombres de host sin esquema ni puerto, separados por comas. En producción no tiene efecto.
const allowedDevOrigins = (process.env.WEB_ALLOWED_DEV_ORIGINS ?? "")
  .split(",")
  .map((host) => host.trim())
  .filter(Boolean);

const config: NextConfig = {
  allowedDevOrigins,
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  productionBrowserSourceMaps: false, // sin source maps públicos en pro (RN-11)
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders(process.env.NODE_ENV === "production") }];
  },
};

export default config;
