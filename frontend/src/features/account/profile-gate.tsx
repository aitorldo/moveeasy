"use client";

import type { ReactNode } from "react";

import type { UserProfile } from "@/lib/api/types";
import { useProfile } from "./profile-context";
import { ErrorBlock, LoadingBlock } from "@/components/state-blocks";

/** Estados de carga y error de las pantallas que dependen del perfil (RN-14). */
export function ProfileGate({ children }: { children: (profile: UserProfile) => ReactNode }) {
  const { profile, error, loading, reload } = useProfile();
  if (profile) return <>{children(profile)}</>;
  if (loading) {
    return (
      <LoadingBlock>Cargando tu cuenta…</LoadingBlock>
    );
  }
  return (
    <ErrorBlock message={error?.userMessage} onRetry={reload} />
  );
}
