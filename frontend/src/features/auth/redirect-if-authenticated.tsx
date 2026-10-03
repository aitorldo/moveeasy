"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { safeNext } from "./safe-next";
import { useSession } from "./session-context";

/** En /login y /register: si ya hay sesión, a `next` (interno) o a /. */
export function RedirectIfAuthenticated({ next }: { next?: string | null }) {
  const { state } = useSession();
  const router = useRouter();
  useEffect(() => {
    if (state.status === "authenticated") router.replace(safeNext(next));
  }, [state.status, next, router]);
  return null;
}
