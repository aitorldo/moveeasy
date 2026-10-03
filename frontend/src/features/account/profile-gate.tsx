"use client";

import type { ReactNode } from "react";

import type { UserProfile } from "@/lib/api/types";
import { useProfile } from "./profile-context";

/** Estados de carga y error de las pantallas que dependen del perfil (RN-14). */
export function ProfileGate({ children }: { children: (profile: UserProfile) => ReactNode }) {
  const { profile, error, loading, reload } = useProfile();
  if (profile) return <>{children(profile)}</>;
  if (loading) {
    return (
      <p role="status" className="text-slate-700">
        Cargando tu cuenta…
      </p>
    );
  }
  return (
    <div className="space-y-3">
      <p role="alert" className="font-medium text-red-800">
        {error?.userMessage}
      </p>
      <button type="button" onClick={reload} className="rounded border border-slate-600 px-3 py-1">
        Reintentar
      </button>
    </div>
  );
}
