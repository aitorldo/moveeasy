"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { formatReset } from "@/features/account/quota-panel";
import { useProfile } from "@/features/account/profile-context";
import { useApp } from "@/features/auth/session-context";
import { useCountdown } from "@/features/auth/use-countdown";
import { ApiError, GENERIC_MESSAGE, type QuotaDetails } from "@/lib/api/errors";
import type { RoomAnalysis, RoomType } from "@/lib/api/types";
import { PhotoError } from "@/lib/photo/browser";
import { formatBytes, PHOTO_MESSAGES } from "@/lib/photo/preprocess";

export type PhotoStatus = "idle" | "processing" | "ready" | "error";

const NO_PHOTO_MESSAGE = "Elige o haz una foto de la habitación para poder analizarla.";

function messageFor(error: unknown): string {
  if (!(error instanceof PhotoError)) return PHOTO_MESSAGES.PROCESS_FAILED;
  switch (error.code) {
    case "EMPTY":
      return PHOTO_MESSAGES.EMPTY;
    case "BAD_TYPE":
    case "DECODE_FAILED":
      return PHOTO_MESSAGES.BAD_TYPE;
    case "TOO_LARGE_INPUT":
      return PHOTO_MESSAGES.TOO_LARGE_INPUT;
    default:
      return PHOTO_MESSAGES.PROCESS_FAILED;
  }
}

/**
 * Elección, preprocesado y análisis de UNA foto con la cuota y los topes de la spec 03b (spec 10:
 * una foto por análisis). Lo usan `/analyze` y «Analizar fotos» de la habitación. La foto reducida
 * (JPEG sin metadatos) y el resultado solo viven en memoria: la vista previa es una URL `blob:` que
 * se libera al quitar, al sustituir la foto y al salir. Elegir otra foto cancela la anterior.
 */
export function usePhotoAnalysis() {
  const { api, photo } = useApp();
  const { profile, reload } = useProfile();
  const [file, setFile] = useState<File | null>(null);
  const [status, setStatus] = useState<PhotoStatus>("idle");
  const [small, setSmall] = useState(false);
  const [notice, setNotice] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [blocked, setBlocked] = useState<QuotaDetails | null>(null);
  // Spec 03b: cuenta sin análisis (403) y tope global agotado (429): sin cuenta atrás
  const [notEnabledByServer, setNotEnabledByServer] = useState(false);
  const [capacityReached, setCapacityReached] = useState(false);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const previewRef = useRef<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const hasPhotoRef = useRef(false);
  const { remaining, start } = useCountdown();

  const release = useCallback(() => {
    controllerRef.current?.abort(); // cancela un preprocesado en curso: su resultado se ignora
    controllerRef.current = null;
    if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    previewRef.current = null;
  }, []);

  useEffect(() => release, [release]);

  const quota = profile?.analysis_quota;
  const notEnabled = notEnabledByServer || quota?.limit === 0;
  const exhausted = notEnabled || blocked !== null || (quota !== undefined && quota.used >= quota.limit);
  const unavailable = exhausted || capacityReached;

  /** Una foto nueva (cámara o galería). Si ya había una, la sustituye y lo anuncia. */
  function choose(chosen: File | undefined) {
    if (!chosen) return; // el usuario canceló el selector: no se toca la foto actual
    const replacing = hasPhotoRef.current;
    release();
    setPreview(null);
    setFile(null);
    setSmall(false);
    setError(null);
    setStatus("processing");
    setNotice("Procesando la foto…");
    hasPhotoRef.current = true;
    const controller = new AbortController();
    controllerRef.current = controller;
    photo.process(chosen, { signal: controller.signal }).then(
      (result) => {
        if (controller.signal.aborted) return;
        previewRef.current = URL.createObjectURL(result.file);
        setPreview(previewRef.current);
        setFile(result.file);
        setSmall(result.small);
        setStatus("ready");
        setNotice(`${replacing ? "Foto sustituida. " : ""}Foto lista (${formatBytes(result.file.size)}).`);
      },
      (e: unknown) => {
        if (controller.signal.aborted || (e instanceof PhotoError && e.code === "ABORTED")) return;
        hasPhotoRef.current = false;
        setStatus("error");
        setError(messageFor(e));
        setNotice("");
      },
    );
  }

  function remove() {
    release();
    hasPhotoRef.current = false;
    setPreview(null);
    setFile(null);
    setSmall(false);
    setError(null);
    setStatus("idle");
    setNotice("Foto quitada.");
  }

  /** Analiza la foto elegida. Devuelve el resultado, o null si no se pudo (el motivo queda en `error`). */
  async function analyze(roomType: RoomType): Promise<RoomAnalysis | null> {
    if (submitting.current || remaining > 0 || unavailable) return null;
    if (!file || status !== "ready") {
      setError(error ?? NO_PHOTO_MESSAGE);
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
    status,
    small,
    notice,
    preview,
    error,
    pending,
    quota,
    unavailable,
    remaining,
    buttonLabel,
    // CA-7: «Analizar» solo con la foto lista (ni sin foto, ni mientras se procesa, ni con error)
    submitDisabled: unavailable || remaining > 0 || status !== "ready",
    choose,
    remove,
    analyze,
  };
}

export type PhotoAnalysis = ReturnType<typeof usePhotoAnalysis>;
