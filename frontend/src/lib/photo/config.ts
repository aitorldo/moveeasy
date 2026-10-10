/**
 * Parámetros del preprocesado de la foto en el navegador (spec 10 §4). Un único sitio, sin números
 * mágicos. Solo valores PROPIOS del cliente: ningún límite del servidor se copia aquí (D11); si el
 * servidor rechaza la foto, la UI traduce el 400/413/415.
 */

/**
 * Número de una variable de entorno de desarrollo, o el valor por defecto si falta o no es válido.
 * Solo para la CALIBRACIÓN (spec 10 §13 bis): permite probar 1280/1600/2048 con el mismo
 * preprocesado real del navegador. Producción no recibe estas variables y usa los valores de abajo.
 */
export function numberFromEnv(raw: string | undefined, fallback: number, min: number, max: number): number {
  if (raw === undefined || raw.trim() === "") return fallback;
  const value = Number(raw);
  return Number.isFinite(value) && value >= min && value <= max ? value : fallback;
}

/** Lado largo máximo tras reducir. Valor inicial a calibrar con fotos reales (D8, spec 10 §13 bis). */
export const TARGET_LONG_SIDE_PX = Math.round(numberFromEnv(process.env.NEXT_PUBLIC_PHOTO_TARGET_LONG_SIDE_PX, 1600, 320, 8192));
/** Calidad JPEG del reencodado. Valor inicial a calibrar (D8). */
export const JPEG_QUALITY = numberFromEnv(process.env.NEXT_PUBLIC_PHOTO_JPEG_QUALITY, 0.8, 0.3, 1);
/** Por debajo de este lado largo se avisa («foto pequeña»), sin bloquear. */
export const MIN_LONG_SIDE_PX = 640;
/** Tope de la foto original antes de decodificar: evita agotar la memoria del móvil. No es un control de seguridad. */
export const MAX_INPUT_BYTES = 30 * 1024 * 1024;

export const ALLOWED_INPUT_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
export const ACCEPT_ATTRIBUTE = ALLOWED_INPUT_TYPES.join(",");
/** Nombre normalizado de lo que se sube: nunca el original del dispositivo (puede llevar datos personales). */
export const UPLOAD_FILE_NAME = "foto.jpg";
export const UPLOAD_MIME = "image/jpeg";
