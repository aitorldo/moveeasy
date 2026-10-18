"use client";

import type { FormEvent, ReactNode } from "react";

import { QuotaPanel } from "@/features/account/quota-panel";
import { PhotoCapture } from "@/features/analysis/photo-capture";
import { usePhotoAnalysis } from "@/features/analysis/use-photo-analysis";
import { Icon } from "@/components/ui/icons";
import type { RoomAnalysis, RoomType } from "@/lib/api/types";

/** «Analizar fotos» de una habitación: el resultado va a la propuesta (en memoria), no a la BD. */
export function AnalyzeRoomPanel({
  roomType,
  onAnalysis,
  children,
}: {
  roomType: RoomType;
  onAnalysis: (analysis: RoomAnalysis) => void;
  /** La propuesta (si hay) va en la columna principal, bajo la tarjeta de la foto. */
  children?: ReactNode;
}) {
  const photo = usePhotoAnalysis();

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const analysis = await photo.analyze(roomType);
    if (analysis) onAnalysis(analysis);
  }

  // Spec 14h §6: columna principal fluida + columna derecha de 320 px (debajo de la principal por debajo de 1280 px)
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0 space-y-5">
        <section aria-labelledby="analizar-titulo" className="space-y-4 rounded-[18px] border border-line bg-white p-5 shadow-sm">
          <h2 id="analizar-titulo" className="flex items-center gap-3 text-lg font-bold text-blue-950">
            <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
              <Icon name="camera" className="h-5 w-5" />
            </span>
            Analizar fotos
          </h2>
          <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center">
            {photo.status === "idle" ? (
              <div aria-hidden="true" className="room-art-living h-[64px] w-24 shrink-0 rounded-xl sm:h-[99px] sm:w-[150px]" />
            ) : null}
            <form onSubmit={onSubmit} noValidate aria-label="Subir una foto para analizar" className="min-w-0 flex-1 space-y-3">
              <PhotoCapture photo={photo} idPrefix="room-photo" helpId="room_photo" />
            </form>
          </div>
        </section>
        {children}
      </div>
      {photo.quota ? (
        <div className="min-w-0 xl:order-last">
          <QuotaPanel quota={photo.quota} />
        </div>
      ) : null}
    </div>
  );
}
