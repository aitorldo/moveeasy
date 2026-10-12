import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// En jsdom `fetch` es el de Node y no resuelve rutas relativas: se resuelven contra el origen de
// pruebas, igual que haría el navegador (las peticiones de la app son siempre del mismo origen).
// Las pruebas que suben ficheros usan `File` de `node:buffer` (el FormData global es el de Node).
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
    notFound: () => {
      throw new Error("NEXT_HTTP_ERROR_FALLBACK;404");
    },
    redirect: (url: string) => {
      throw new Error(`NEXT_REDIRECT;${url}`);
    },
  };
});

// jsdom no implementa las URL de objeto de las vistas previas
if (!URL.createObjectURL) {
  URL.createObjectURL = vi.fn(() => "blob:http://localhost:3000/preview");
  URL.revokeObjectURL = vi.fn();
}

// jsdom no tiene `createImageBitmap` ni canvas (spec 10): se simulan para que el adaptador REAL del
// preprocesado de fotos (`lib/photo/browser.ts`) corra en las pruebas de pantallas. Una foto
// simulada mide 3000×2000 y el JPEG resultante pesa 1000 bytes. Una prueba concreta puede
// cambiarlo con `vi.stubGlobal("createImageBitmap", ...)`.
if (typeof globalThis.createImageBitmap !== "function") {
  globalThis.createImageBitmap = (async () => ({ width: 3000, height: 2000, close() {} })) as unknown as typeof createImageBitmap;
}
HTMLCanvasElement.prototype.getContext = (() => ({
  fillStyle: "",
  fillRect() {},
  drawImage() {},
})) as unknown as HTMLCanvasElement["getContext"];
HTMLCanvasElement.prototype.toBlob = function toBlob(callback: BlobCallback, type?: string) {
  callback(new Blob([new Uint8Array(1000)], { type: type ?? "image/jpeg" }));
};
