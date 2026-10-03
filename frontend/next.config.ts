import type { NextConfig } from "next";

import { SECURITY_HEADERS } from "./src/lib/security/csp";

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  productionBrowserSourceMaps: false, // sin source maps públicos en pro (RN-11)
  async headers() {
    return [{ source: "/:path*", headers: [...SECURITY_HEADERS] }];
  },
};

export default config;
