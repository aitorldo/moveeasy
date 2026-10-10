"use client";

import type { FormEvent } from "react";

import { QuotaPanel } from "@/features/account/quota-panel";
import { PhotoCapture } from "@/features/analysis/photo-capture";
import { usePhotoAnalysis } from "@/features/analysis/use-photo-analysis";
import type { RoomAnalysis, RoomType } from "@/lib/api/types";

/** «Analizar fotos» de una habitación: el resultado va a la propuesta (en memoria), no a la BD. */
export function AnalyzeRoomPanel({
  roomType,
  onAnalysis,
}: {
  roomType: RoomType;
  onAnalysis: (analysis: RoomAnalysis) => void;
}) {
  const photo = usePhotoAnalysis();

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const analysis = await photo.analyze(roomType);
    if (analysis) onAnalysis(analysis);
  }

  return (
    <section aria-labelledby="analizar-titulo" className="space-y-3 rounded border border-slate-300 bg-white p-4">
      <h2 id="analizar-titulo" className="text-lg font-bold">
        Analizar fotos
      </h2>
      {photo.quota ? <QuotaPanel quota={photo.quota} /> : null}
      <form onSubmit={onSubmit} noValidate aria-label="Subir una foto para analizar" className="space-y-3">
        <PhotoCapture photo={photo} idPrefix="room-photo" helpId="room_photo" />
      </form>
    </section>
  );
}
