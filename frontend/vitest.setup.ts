import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// En jsdom `fetch` es el de Node y no resuelve rutas relativas: se resuelven contra el origen de
// pruebas, igual que haría el navegador (las peticiones de la app son siempre del mismo origen).
const nativeFetch = globalThis.fetch;
globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) =>
  nativeFetch(typeof input === "string" && input.startsWith("/") ? `http://localhost:3000${input}` : input, init)) as typeof fetch;

afterEach(() => cleanup());

vi.mock("next/navigation", async () => {
  const m = await import("./src/test/nav-mock");
  return {
    useRouter: () => m.router,
    usePathname: () => m.nav.pathname,
    useSearchParams: () => new URLSearchParams(m.nav.search),
  };
});
