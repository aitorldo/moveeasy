"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { PageSkeleton } from "@/components/state-blocks";
import { useSession } from "./session-context";

/**
 * Guardia de rutas privadas. Es de CONVENIENCIA, no un control de seguridad: la autoridad es la
 * API (un 401 cierra la sesión). Sin sesión redirige a /login?next=<ruta actual>.
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { state } = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams().toString();

  useEffect(() => {
    if (state.status === "anonymous") {
      const here = search ? `${pathname}?${search}` : pathname;
      router.replace(`/login?next=${encodeURIComponent(here)}`);
    }
  }, [state.status, pathname, search, router]);

  if (state.status !== "authenticated") {
    return <PageSkeleton>{state.status === "loading" ? "Cargando…" : "Redirigiendo al acceso…"}</PageSkeleton>;
  }
  return <>{children}</>;
}
