"use client";

import { useEffect, useId, useRef, useSyncExternalStore } from "react";

import { Alert, SubmitButton } from "@/components/form";
import { ACCEPT_ATTRIBUTE } from "@/lib/photo/config";
import { PHOTO_MESSAGES } from "@/lib/photo/preprocess";
import type { PhotoAnalysis } from "./use-photo-analysis";
import { Icon } from "@/components/ui/icons";

const COARSE = "(pointer: coarse)";

function subscribe(onChange: () => void) {
  if (typeof window === "undefined" || !window.matchMedia) return () => {};
  const media = window.matchMedia(COARSE);
  media.addEventListener?.("change", onChange);
  return () => media.removeEventListener?.("change", onChange);
}

/** Dispositivo táctil: ahí tiene sentido «Hacer foto». En escritorio el atributo `capture` se ignora. */
function useCoarsePointer(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => typeof window !== "undefined" && !!window.matchMedia && window.matchMedia(COARSE).matches,
    () => false,
  );
}

const BUTTON =
  "inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-xl border border-control-border bg-white px-4 py-2 text-sm font-semibold text-blue-950 hover:bg-blue-100";

/**
 * Foto de la habitación (spec 10, opción A): «Hacer foto» (cámara del sistema, solo táctil) y «Elegir
 * de la galería» (una foto), vista previa y «Quitar»/«Cambiar». La foto se reduce y se limpia de
 * metadatos en el navegador antes de subirse. `<form>` lo pone quien lo usa.
 */
export function PhotoCapture({ photo, idPrefix = "photo", helpId }: { photo: PhotoAnalysis; idPrefix?: string; helpId?: string }) {
  const coarse = useCoarsePointer();
  const cameraInput = useRef<HTMLInputElement>(null);
  const galleryInput = useRef<HTMLInputElement>(null);
  const cameraButton = useRef<HTMLButtonElement>(null);
  const galleryButton = useRef<HTMLButtonElement>(null);
  const origin = useRef<HTMLButtonElement | null>(null);
  const labelId = useId();
  const hintId = `${idPrefix}-hint`;
  const reasonId = `${idPrefix}-reason`;

  const processing = photo.status === "processing";
  const hasPhoto = photo.status === "ready" && photo.preview !== null && photo.file !== null;

  function pick(input: RefObject<HTMLInputElement | null>, button: RefObject<HTMLButtonElement | null>) {
    origin.current = button.current;
    input.current?.click();
  }

  function onChange(event: React.ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0];
    event.target.value = ""; // permite volver a elegir el mismo archivo
    photo.choose(chosen);
  }

  // Tras la cámara o la galería el foco vuelve al botón de origen (WCAG 2.4.3), también si falla
  useEffect(() => {
    if (photo.status === "ready" || photo.status === "error") origin.current?.focus();
  }, [photo.status]);

  function onRemove() {
    photo.remove();
    (coarse ? cameraButton : galleryButton).current?.focus();
  }

  return (
    <div
      role="group"
      aria-labelledby={labelId}
      data-help-id={helpId}
      className={
        hasPhoto
          ? "grid gap-3 sm:grid-cols-[11.875rem_minmax(0,1fr)] sm:gap-x-5 sm:[&>*]:col-start-2 sm:[&>img]:col-start-1 sm:[&>img]:row-span-full sm:[&>img]:row-start-1"
          : "space-y-3"
      }
    >
      <p id={labelId} className="block text-sm font-medium text-blue-950">
        Foto a analizar
      </p>
      <p id={hintId} className="text-sm text-slate-700">
        Se analiza una foto cada vez y la foto no se guarda. Antes de subirla se reduce y se le quitan los datos de
        ubicación. Para un buen resultado: buena luz, que se vea toda la pared y sin contraluz. Para armarios,
        estanterías o cuadros, haz fotos de detalle y analízalas por separado.
      </p>
      <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
        {coarse ? (
          <button
            ref={cameraButton}
            type="button"
            className={BUTTON}
            onClick={() => pick(cameraInput, cameraButton)}
            aria-describedby={hintId}
          >
            <Icon name="camera" className="h-5 w-5 shrink-0" />
            Hacer foto de la habitación
          </button>
        ) : null}
        <button
          ref={galleryButton}
          type="button"
          className={BUTTON}
          onClick={() => pick(galleryInput, galleryButton)}
          aria-describedby={hintId}
        >
          <Icon name={coarse && !hasPhoto ? "image" : "upload"} className="h-5 w-5 shrink-0" />
          {hasPhoto ? "Cambiar foto" : coarse ? "Elegir foto de la galería" : "Elegir archivo"}
        </button>
        {hasPhoto || processing ? (
          <button type="button" className={BUTTON} onClick={onRemove}>
            <Icon name="x" className="h-5 w-5 shrink-0" />
            Quitar foto
          </button>
        ) : null}
      </div>
      {/* Entradas reales del sistema, ocultas: se abren desde los botones de arriba */}
      <input
        ref={cameraInput}
        type="file"
        accept="image/*"
        capture="environment"
        aria-label="Capturar la foto con la cámara"
        aria-hidden="true"
        tabIndex={-1}
        className="sr-only"
        onChange={onChange}
        data-testid={`${idPrefix}-camera-input`}
      />
      <input
        ref={galleryInput}
        id={idPrefix}
        type="file"
        accept={ACCEPT_ATTRIBUTE}
        aria-label="Foto de la habitación"
        aria-hidden="true"
        tabIndex={-1}
        className="sr-only"
        onChange={onChange}
        data-testid={`${idPrefix}-gallery-input`}
      />
      <p role="status" className="min-h-5 text-sm text-slate-800">
        {photo.notice}
      </p>
      {hasPhoto && photo.preview ? (
        // eslint-disable-next-line @next/next/no-img-element -- vista previa local (blob:), no se optimiza
        <img src={photo.preview} alt="Vista previa de la foto seleccionada" className="h-40 w-full rounded-xl border border-line object-cover sm:h-[8.125rem]" />
      ) : null}
      {photo.small && hasPhoto ? (
        <p className="text-sm font-medium text-warn">
          <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom" />
          {PHOTO_MESSAGES.SMALL}
        </p>
      ) : null}
      <Alert>{photo.error}</Alert>
      {photo.pending ? (
        <p role="status" aria-label="Analizando la foto" className="text-sm text-slate-700">
          Analizando la foto, puede tardar unos segundos…
        </p>
      ) : null}
      {photo.status !== "ready" && !photo.unavailable ? (
        <p id={reasonId} className="text-sm text-slate-700">
          {processing ? "Espera a que termine de procesarse la foto para analizarla." : "El botón de analizar se activa cuando hay una foto lista."}
        </p>
      ) : null}
      <div className="[&>button]:inline-flex [&>button]:min-h-11 [&>button]:items-center [&>button]:gap-2 [&>button]:rounded-xl [&>button]:font-semibold max-sm:[&>button]:w-full max-sm:[&>button]:justify-center">
        <SubmitButton pending={photo.pending} disabled={photo.submitDisabled}>
          <Icon name="sparkles" className="h-5 w-5 shrink-0" />
          {photo.buttonLabel}
        </SubmitButton>
      </div>
    </div>
  );
}

type RefObject<T> = React.RefObject<T>;
