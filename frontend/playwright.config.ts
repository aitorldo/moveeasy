import { defineConfig } from "@playwright/test";

// `make e2e` levanta el stack de dev con los límites de la API relajados y cuota 3.
// El proyecto `pro` (CA-13) se ejecuta contra `make pro`: npx playwright test --project=pro
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    channel: "chrome", // Chrome del sistema: no hace falta descargar navegadores
    trace: "retain-on-failure",
    locale: "es-ES",
    timezoneId: "Europe/Madrid",
  },
  projects: [
    { name: "dev", testIgnore: /pro\.spec\.ts/ },
    {
      name: "pro",
      testMatch: /pro\.spec\.ts/,
      use: { baseURL: process.env.E2E_PRO_URL ?? "http://localhost:3001" },
    },
  ],
});
