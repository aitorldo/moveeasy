"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { useApp } from "@/features/auth/session-context";
import { ApiError } from "@/lib/api/errors";
import type { UserProfile } from "@/lib/api/types";

interface ProfileValue {
  profile: UserProfile | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

const ProfileContext = createContext<ProfileValue | null>(null);

/** Perfil y cuota del usuario autenticado (GET /users/me), compartido entre pantallas. */
export function ProfileProvider({ children }: { children: ReactNode }) {
  const { api } = useApp();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    api
      .me()
      .then((data) => {
        if (!active) return;
        setProfile(data);
        setError(null);
      })
      .catch((e: unknown) => {
        if (active) setError(e instanceof ApiError ? e : new ApiError(0, "NETWORK_ERROR"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [api, version]);

  const reload = useCallback(() => {
    setLoading(true);
    setVersion((v) => v + 1);
  }, []);

  const value = useMemo(() => ({ profile, error, loading, reload }), [profile, error, loading, reload]);
  return <ProfileContext value={value}>{children}</ProfileContext>;
}

export function useProfile(): ProfileValue {
  const value = useContext(ProfileContext);
  if (!value) throw new Error("useProfile debe usarse dentro de <ProfileProvider>");
  return value;
}
