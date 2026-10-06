"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { Alert, SubmitButton } from "@/components/form";
import { useApp } from "@/features/auth/session-context";
import { useCountdown } from "@/features/auth/use-countdown";
import { usePlan } from "@/features/plan/plan-context";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import { CONTENT_LEVELS, type ContentLevel, type PackingResult } from "@/lib/api/types";
import { ROOM_LABELS, roomsToPackingRequest } from "@/lib/plan";
import { ManualRoomForm } from "./manual-room-form";
import { PackingResultView } from "./packing-result";

const LEVEL_LABELS: Record<ContentLevel, string> = {
  minimalista: "Minimalista",
  normal: "Normal",
  abundante: "Abundante",
};

export function PackingPage() {
  const { api } = useApp();
  const { rooms, removeRoom } = usePlan();
  const [level, setLevel] = useState<ContentLevel>("normal");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<PackingResult | null>(null);
  const submitting = useRef(false);
  const { remaining, start } = useCountdown();

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || remaining > 0 || rooms.length === 0) return;
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      setResult(await api.estimatePacking(roomsToPackingRequest(rooms, level)));
    } catch (e) {
      const apiError = e instanceof ApiError ? e : null;
      setError(apiError?.userMessage ?? GENERIC_MESSAGE);
      if (apiError?.status === 429) start(apiError.retryAfterSeconds ?? 30);
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Cajas y materiales</h1>

      <section aria-labelledby="habitaciones-titulo" className="space-y-3">
        <h2 id="habitaciones-titulo" className="text-xl font-bold">
          Habitaciones de tu mudanza
        </h2>
        {rooms.length === 0 ? (
          <p>
            Aún no has añadido ninguna habitación.{" "}
            <Link href="/analyze" className="font-medium text-blue-900 underline">
              Analizar una foto
            </Link>{" "}
            o añádela a mano más abajo.
          </p>
        ) : (
          <ul aria-label="Habitaciones añadidas" className="space-y-2">
            {rooms.map((room, index) => (
              <li key={`${room.label}-${index}`} className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-300 bg-white p-3">
                <span>
                  <strong>{room.label}</strong> · {ROOM_LABELS[room.roomType]} · {room.items.length}{" "}
                  {room.items.length === 1 ? "objeto" : "objetos"}
                </span>
                <button type="button" aria-label={`Quitar «${room.label}»`} onClick={() => removeRoom(index)} className="rounded border border-slate-600 px-3 py-1 text-sm">
                  Quitar
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ManualRoomForm />

      <form onSubmit={onSubmit} noValidate aria-label="Calcular" className="space-y-4">
        <div className="space-y-1">
          <label htmlFor="level" className="block text-sm font-medium">
            Nivel de contenido
          </label>
          <select id="level" data-help-id="packing_content_level" value={level} onChange={(e) => setLevel(e.target.value as ContentLevel)} className="block rounded border border-slate-500 bg-white px-3 py-2">
            {CONTENT_LEVELS.map((l) => (
              <option key={l} value={l}>{LEVEL_LABELS[l]}</option>
            ))}
          </select>
        </div>
        <Alert>{error}</Alert>
        <SubmitButton pending={pending} disabled={rooms.length === 0 || remaining > 0}>
          {pending ? "Calculando…" : remaining > 0 ? `Espera ${remaining} s` : "Calcular cajas y materiales"}
        </SubmitButton>
      </form>

      {result ? <PackingResultView result={result} /> : null}
    </div>
  );
}
