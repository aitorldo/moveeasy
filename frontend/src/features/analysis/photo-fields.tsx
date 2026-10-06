"use client";

import { Alert, SubmitButton } from "@/components/form";
import { ACCEPT_ATTRIBUTE } from "@/lib/files";
import type { PhotoAnalysis } from "./use-photo-analysis";

/** Campo de foto, vista previa, errores y botón de envío (`<form>` lo pone quien lo usa). */
export function PhotoFields({ photo, idPrefix = "photo", helpId }: { photo: PhotoAnalysis; idPrefix?: string; helpId?: string }) {
  return (
    <>
      <div className="space-y-1">
        <label htmlFor={idPrefix} className="block text-sm font-medium">
          Foto de la habitación
        </label>
        <input
          id={idPrefix}
          type="file"
          data-help-id={helpId}
          accept={ACCEPT_ATTRIBUTE}
          onChange={photo.onFile}
          aria-describedby={`${idPrefix}-hint`}
          className="block w-full text-sm"
        />
        <p id={`${idPrefix}-hint`} className="text-sm text-slate-700">
          JPEG, PNG o WEBP, de hasta 10 MB. Una foto cada vez; la foto no se guarda.
        </p>
      </div>
      {photo.preview && photo.file ? (
        // eslint-disable-next-line @next/next/no-img-element -- vista previa local (blob:), no se optimiza
        <img
          src={photo.preview}
          alt={`Vista previa de la foto seleccionada: ${photo.file.name}`}
          className="max-h-64 rounded border border-slate-300"
        />
      ) : null}
      <Alert>{photo.error}</Alert>
      {photo.pending ? (
        <p role="status" aria-label="Analizando la foto" className="text-sm text-slate-700">
          Analizando la foto, puede tardar unos segundos…
        </p>
      ) : null}
      <SubmitButton pending={photo.pending} disabled={photo.submitDisabled}>
        {photo.buttonLabel}
      </SubmitButton>
    </>
  );
}
