/** Mensajes del chat para el usuario (spec 07a §6). Nunca el texto crudo del servidor. */

import { ApiError, GENERIC_MESSAGE, messageFor } from "@/lib/api/errors";

export const INTERRUPTED_MESSAGE = "La respuesta se ha interrumpido. Vuelve a intentarlo.";
export const MAX_MESSAGE_CHARS = 1000;
export const MAX_HISTORY_MESSAGES = 20;

const MESSAGES: Record<string, string> = {
  ASSISTANT_NOT_ENABLED: "El asistente no está habilitado para tu cuenta.",
  ASSISTANT_UNAVAILABLE: "El asistente no está disponible ahora mismo. Inténtalo de nuevo en unos minutos.",
  ASSISTANT_CAPACITY_REACHED: "El asistente está al máximo por hoy. Vuelve mañana.",
  ASSISTANT_RATE_LIMITED: "Estás enviando mensajes muy rápido. Espera un momento.",
  QUOTA_EXCEEDED: "Has agotado tus mensajes de hoy. Se renuevan a medianoche (UTC).",
  VALIDATION_ERROR: "No se ha podido enviar el mensaje. Revisa que no sea demasiado largo.",
  PAYLOAD_TOO_LARGE: "La conversación es demasiado larga. Empieza una nueva.",
};

export function assistantMessage(code: string): string {
  return MESSAGES[code] ?? messageFor(code);
}

export function assistantErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const base = assistantMessage(error.code);
    return error.code === "ASSISTANT_RATE_LIMITED" && error.retryAfterSeconds
      ? `${base} (${error.retryAfterSeconds} s)`
      : base;
  }
  return GENERIC_MESSAGE;
}

/** Códigos tras los cuales no tiene sentido reintentar ya (el panel deshabilita el envío). */
export function isBlockingCode(code: string): boolean {
  return code === "ASSISTANT_NOT_ENABLED" || code === "QUOTA_EXCEEDED";
}
