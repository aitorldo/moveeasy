"use client";

import { useEffect, useRef, useState, type ChangeEvent } from "react";

import { formatReset } from "@/features/account/quota-panel";
import { useProfile } from "@/features/account/profile-context";
import { useApp } from "@/features/auth/session-context";
import { useCountdown } from "@/features/auth/use-countdown";
import { ApiError, GENERIC_MESSAGE, type QuotaDetails } from "@/lib/api/errors";
import type { RoomAnalysis, RoomType } from "@/lib/api/types";
import { FILE_MESSAGES, validateImageSelection } from "@/lib/files";

/**
 * Subida y análisis de UNA foto con la cuota y los topes de la spec 03b. Lo usan `/analyze` y
 * «Analizar fotos» de la habitación. La foto y el resultado solo viven en memoria: la vista previa
 * es una URL `blob:` que se libera al cambiar de foto y al salir.
 */
export function usePhotoAnalysis() {
  const { api } = useApp();
  const { profile, reload } = useProfile();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [blocked, setBlocked] = useState<QuotaDetails | null>(null);
  // Spec 03b: cuenta sin análisis (403) y tope global agotado (429): sin cuenta atrás
  const [notEnabledByServer, setNotEnabledByServer] = useState(false);
  const [capacityReached, setCapacityReached] = useState(false);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const previewRef = useRef<string | null>(null);
  const { remaining, start } = useCountdown();

  useEffect(
    () => () => {
      if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    },
    [],
  );

  const quota = profile?.analysis_quota;
  const notEnabled = notEnabledByServer || quota?.limit === 0;
  const exhausted = notEnabled || blocked !== null || (quota !== undefined && quota.used >= quota.limit);
  const unavailable = exhausted || capacityReached;

  function onFile(event: ChangeEvent<HTMLInputElement>) {
    const files = event.target.files ?? ([] as unknown as FileList);
    if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    previewRef.current = null;
    setPreview(null);
    setFile(null);
    if (files.length === 0) {
      setError(null);
      return;
    }
    const problem = validateImageSelection(files);
    if (problem) {
      setError(FILE_MESSAGES[problem]);
      return;
    }
    const chosen = files[0] as File;
    previewRef.current = URL.createObjectURL(chosen);
    setPreview(previewRef.current);
    setFile(chosen);
    setError(null);
  }

  /** Analiza la foto elegida. Devuelve el resultado, o null si no se pudo (el motivo queda en `error`). */
  async function analyze(roomType: RoomType): Promise<RoomAnalysis | null> {
    if (submitting.current || remaining > 0 || unavailable) return null;
    if (!file) {
      setError(error ?? FILE_MESSAGES.NO_FILE);
      return null;
    }
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      return await api.analyzeRoom(file, roomType);
    } catch (e) {
      const apiError = e instanceof ApiError ? e : null;
      if (apiError?.code === "QUOTA_EXCEEDED") {
        const details = apiError.details ?? { limit: quota?.limit ?? 0, used: quota?.limit ?? 0, resets_at: "" };
        setBlocked(details);
        setError(`${apiError.userMessage}${details.resets_at ? ` Se renueva el ${formatReset(details.resets_at)}.` : ""}`);
      } else if (apiError?.code === "ANALYSIS_NOT_ENABLED") {
        setNotEnabledByServer(true);
        setError(apiError.userMessage);
      } else if (apiError?.code === "ANALYSIS_CAPACITY_REACHED") {
        setCapacityReached(true);
        setError(apiError.userMessage);
      } else {
        setError(apiError?.userMessage ?? GENERIC_MESSAGE);
        if (apiError?.status === 429) start(apiError.retryAfterSeconds ?? 30);
      }
      return null;
    } finally {
      submitting.current = false;
      setPending(false);
      reload(); // la cuota baja tras cada análisis (también si el servidor la consumió y falló)
    }
  }

  const buttonLabel = pending
    ? "Analizando…"
    : notEnabled
      ? "Análisis no habilitado"
      : capacityReached
        ? "No disponible hoy"
        : exhausted
          ? "Cuota agotada"
          : remaining > 0
            ? `Espera ${remaining} s`
            : "Analizar foto";

  return {
    file,
    preview,
    error,
    pending,
    quota,
    unavailable,
    remaining,
    buttonLabel,
    submitDisabled: unavailable || remaining > 0 || (file === null && error !== null),
    onFile,
    analyze,
  };
}

export type PhotoAnalysis = ReturnType<typeof usePhotoAnalysis>;
