/** Etiquetas de cajas en PDF (spec 08, §7 frontend). Lógica pura, sin React. */

import { ApiError } from "@/lib/api/errors";
import type { LabelLayout } from "@/lib/api/types";

export const LAYOUT_OPTIONS: readonly { value: LabelLayout; label: string; hint: string }[] = [
  { value: "sheet_a4", label: "Hoja A4 (8 etiquetas por hoja)", hint: "Para imprimir en casa y recortar" },
  { value: "single_a6", label: "Una etiqueta por página (A6)", hint: "Para impresoras de etiquetas o pegar en grande" },
];

/** Nombre del fichero: fijo y propio del layout. Nunca sale de texto del servidor ni del usuario. */
export const FILENAMES: Record<LabelLayout, string> = {
  sheet_a4: "moveeasy-etiquetas-hoja-a4.pdf",
  single_a6: "moveeasy-etiquetas-una-a6.pdf",
};

export const REPRINT_NOTE =
  "Las etiquetas se generan con tu inventario actual. Si lo cambias, vuelve a imprimirlas: el contenido y la numeración pueden variar.";

export const STATUS = {
  generating: "Generando etiquetas…",
  done: "Etiquetas descargadas. Revisa tu carpeta de descargas.",
} as const;

/** Mensaje para el usuario ante un fallo de la descarga (429 con el tiempo de espera). */
export function labelsErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429 || error.code === "RATE_LIMITED") {
      const seconds = error.retryAfterSeconds;
      return seconds
        ? `Has pedido demasiadas descargas. Espera ${seconds} ${seconds === 1 ? "segundo" : "segundos"} y vuelve a intentarlo.`
        : "Has pedido demasiadas descargas. Espera un momento y vuelve a intentarlo.";
    }
    return error.userMessage;
  }
  return new ApiError(0, "NETWORK_ERROR").userMessage;
}

/** Guarda el PDF con un enlace temporal `blob:` (se libera enseguida). Devuelve false sin DOM. */
export function saveBlob(blob: Blob, filename: string): boolean {
  if (typeof document === "undefined") return false;
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
  return true;
}
