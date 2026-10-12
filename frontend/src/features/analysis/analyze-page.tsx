"use client";

import { useState, type FormEvent } from "react";

import { QuotaPanel } from "@/features/account/quota-panel";
import { ROOM_TYPES, type RoomAnalysis, type RoomType } from "@/lib/api/types";
import { ROOM_LABELS } from "@/lib/inventory/text";
import { AddToPlan } from "./add-to-plan";
import { AnalysisResult } from "./analysis-result";
import { PhotoCapture } from "./photo-capture";
import { usePhotoAnalysis } from "./use-photo-analysis";

/** Herramienta de validación de la spec 04: análisis sin estado y paso al plan en memoria. */
export function AnalyzePage() {
  const photo = usePhotoAnalysis();
  const [roomType, setRoomType] = useState<RoomType>("salon");
  const [result, setResult] = useState<RoomAnalysis | null>(null);
  const [resultKey, setResultKey] = useState(0);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const analysis = await photo.analyze(roomType);
    if (analysis) {
      setResult(analysis);
      setResultKey((k) => k + 1);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Analizar habitación</h1>
      {photo.quota ? <QuotaPanel quota={photo.quota} /> : null}
      <form onSubmit={onSubmit} noValidate className="space-y-4" aria-label="Analizar una foto">
        <div className="space-y-1">
          <label htmlFor="room-type" className="block text-sm font-medium">
            Tipo de habitación
          </label>
          <select
            id="room-type"
            data-help-id="analyze_room_type"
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
        <PhotoCapture photo={photo} helpId="analyze_photo" />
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
