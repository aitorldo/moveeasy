"use client";

import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { Alert, SubmitButton } from "@/components/form";
import { formatReset, QuotaPanel } from "@/features/account/quota-panel";
import { useProfile } from "@/features/account/profile-context";
import { useApp } from "@/features/auth/session-context";
import { useCountdown } from "@/features/auth/use-countdown";
import { ApiError, GENERIC_MESSAGE, type QuotaDetails } from "@/lib/api/errors";
import { ROOM_TYPES, type RoomAnalysis, type RoomType } from "@/lib/api/types";
import { ACCEPT_ATTRIBUTE, FILE_MESSAGES, validateImageSelection } from "@/lib/files";
import { ROOM_LABELS } from "@/lib/plan";
import { AddToPlan } from "./add-to-plan";
import { AnalysisResult } from "./analysis-result";

export function AnalyzePage() {
  const { api } = useApp();
  const { profile, reload } = useProfile();
  const [roomType, setRoomType] = useState<RoomType>("salon");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [blocked, setBlocked] = useState<QuotaDetails | null>(null);
  // Spec 03b: cuenta sin análisis (403) y tope global del servicio agotado (429): se deshabilita
  // la acción sin cuenta atrás (a diferencia del límite por minuto)
  const [notEnabledByServer, setNotEnabledByServer] = useState(false);
  const [capacityReached, setCapacityReached] = useState(false);
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<RoomAnalysis | null>(null);
  const [resultKey, setResultKey] = useState(0);
  const submitting = useRef(false);
  const previewRef = useRef<string | null>(null);
  const { remaining, start } = useCountdown();

  // La vista previa es una URL de objeto (blob:) que se libera al cambiar de foto y al salir
  useEffect(
    () => () => {
      if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    },
    [],
  );

  const quota = profile?.analysis_quota;
  const notEnabled = notEnabledByServer || quota?.limit === 0;
  const exhausted =
    notEnabled || blocked !== null || (quota !== undefined && quota.used >= quota.limit);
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

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || remaining > 0 || unavailable) return;
    if (!file) {
      setError(error ?? FILE_MESSAGES.NO_FILE);
      return;
    }
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      const analysis = await api.analyzeRoom(file, roomType);
      setResult(analysis);
      setResultKey((k) => k + 1);
    } catch (e) {
      const apiError = e instanceof ApiError ? e : null;
      if (apiError?.code === "QUOTA_EXCEEDED") {
        const details = apiError.details ?? { limit: quota?.limit ?? 0, used: quota?.limit ?? 0, resets_at: "" };
        setBlocked(details);
        setError(
          `${apiError.userMessage}${details.resets_at ? ` Se renueva el ${formatReset(details.resets_at)}.` : ""}`,
        );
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

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Analizar habitación</h1>
      {quota ? <QuotaPanel quota={quota} /> : null}
      <form onSubmit={onSubmit} noValidate className="space-y-4" aria-label="Analizar una foto">
        <div className="space-y-1">
          <label htmlFor="room-type" className="block text-sm font-medium">
            Tipo de habitación
          </label>
          <select
            id="room-type"
            value={roomType}
            onChange={(e) => setRoomType(e.target.value as RoomType)}
            className="block rounded border border-slate-500 bg-white px-3 py-2"
          >
            {ROOM_TYPES.map((type) => (
              <option key={type} value={type}>
                {ROOM_LABELS[type]}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="photo" className="block text-sm font-medium">
            Foto de la habitación
          </label>
          <input
            id="photo"
            type="file"
            accept={ACCEPT_ATTRIBUTE}
            onChange={onFile}
            aria-describedby="photo-hint"
            className="block w-full text-sm"
          />
          <p id="photo-hint" className="text-sm text-slate-700">
            JPEG, PNG o WEBP, de hasta 10 MB. Una foto cada vez; la foto no se guarda.
          </p>
        </div>
        {preview && file ? (
          // eslint-disable-next-line @next/next/no-img-element -- vista previa local (blob:), no se optimiza
          <img src={preview} alt={`Vista previa de la foto seleccionada: ${file.name}`} className="max-h-64 rounded border border-slate-300" />
        ) : null}
        <Alert>{error}</Alert>
        {pending ? (
          <p role="status" aria-label="Analizando la foto" className="text-sm text-slate-700">
            Analizando la foto, puede tardar unos segundos…
          </p>
        ) : null}
        <SubmitButton pending={pending} disabled={unavailable || remaining > 0 || (file === null && error !== null)}>
          {buttonLabel}
        </SubmitButton>
      </form>
      {result ? (
        <>
          <AnalysisResult analysis={result} />
          <AddToPlan key={resultKey} analysis={result} />
        </>
      ) : null}
    </div>
  );
}
