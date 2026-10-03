import { vi } from "vitest";

/** Estado del enrutador simulado (`next/navigation` se sustituye en vitest.setup.ts). */
export const router = { push: vi.fn(), replace: vi.fn(), back: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() };
export const nav = { pathname: "/", search: "" };
