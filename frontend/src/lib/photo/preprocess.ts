/** Preprocesado de la foto: lógica PURA, sin navegador (spec 10 §5.1 y §5.2). */

import { ALLOWED_INPUT_TYPES, MAX_INPUT_BYTES, MIN_LONG_SIDE_PX, TARGET_LONG_SIDE_PX } from "./config";

export type InputProblem = "EMPTY" | "BAD_TYPE" | "TOO_LARGE_INPUT";

export const PHOTO_MESSAGES = {
  EMPTY: "El archivo está vacío. Elige otra foto.",
  BAD_TYPE: "Formato no compatible. Usa JPG, PNG o WebP.",
  TOO_LARGE_INPUT: "Archivo demasiado grande. Elige una foto más pequeña.",
  DECODE_FAILED: "Formato no compatible. Usa JPG, PNG o WebP.",
  PROCESS_FAILED: "No se pudo procesar la foto. Inténtalo de nuevo.",
  SMALL: "Foto pequeña: puede perderse detalle.",
  CAMERA_UNAVAILABLE: "La cámara no está disponible. Elige una foto de la galería.",
} as const;

const EXTENSIONS = new Set(["jpg", "jpeg", "png", "webp"]);

/** Valida el archivo ANTES de decodificarlo. Sin MIME (algunos navegadores) decide la extensión. */
export function checkInput(file: { name: string; type: string; size: number }): InputProblem | null {
  if (file.size === 0) return "EMPTY";
  const extension = file.name.includes(".") ? (file.name.split(".").pop() ?? "").toLowerCase() : "";
  const typeOk =
    file.type !== "" ? (ALLOWED_INPUT_TYPES as readonly string[]).includes(file.type.toLowerCase()) : EXTENSIONS.has(extension);
  if (!typeOk) return "BAD_TYPE";
  if (file.size > MAX_INPUT_BYTES) return "TOO_LARGE_INPUT";
  return null;
}

export interface Size {
  width: number;
  height: number;
}

/**
 * Tamaño tras reducir: el lado largo queda en `target` como máximo, sin ampliar y manteniendo la
 * proporción. Dimensiones enteras >= 1.
 */
export function computeTargetSize(width: number, height: number, target: number = TARGET_LONG_SIDE_PX): Size {
  if (!(width > 0) || !(height > 0)) throw new RangeError("dimensiones inválidas");
  const longSide = Math.max(width, height);
  if (longSide <= target) return { width: Math.round(width), height: Math.round(height) };
  const ratio = target / longSide;
  return { width: Math.max(1, Math.round(width * ratio)), height: Math.max(1, Math.round(height * ratio)) };
}

/** Lado largo final por debajo del mínimo recomendado: se acepta, pero se avisa. */
export function isSmallPhoto(size: Size, min: number = MIN_LONG_SIDE_PX): boolean {
  return Math.max(size.width, size.height) < min;
}

/** «1,2 MB» / «350 KB» para anunciar el peso de la foto lista. */
export function formatBytes(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
