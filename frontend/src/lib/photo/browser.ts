/**
 * Adaptador de navegador del preprocesado (spec 10 §5.2): decodifica la foto respetando la
 * orientación EXIF, la reduce, la reencoda a JPEG sobre fondo blanco y libera los recursos. El
 * reencodado descarta EXIF/GPS. Sin fallback a subir el original (D6): si algo falla, error.
 *
 * El entorno (decodificador y canvas) se inyecta para poder probarlo sin navegador.
 */

import { JPEG_QUALITY, TARGET_LONG_SIDE_PX, UPLOAD_FILE_NAME, UPLOAD_MIME } from "./config";
import { checkInput, computeTargetSize, isSmallPhoto, type InputProblem } from "./preprocess";

export type PhotoErrorCode = InputProblem | "DECODE_FAILED" | "PROCESS_FAILED" | "ABORTED";

export class PhotoError extends Error {
  constructor(readonly code: PhotoErrorCode) {
    super(code); // el nombre del archivo nunca forma parte del mensaje
    this.name = "PhotoError";
  }
}

export interface BitmapLike {
  width: number;
  height: number;
  close(): void;
}

export interface CanvasLike {
  width: number;
  height: number;
  getContext(kind: "2d"): {
    fillStyle: string | CanvasGradient | CanvasPattern;
    fillRect(x: number, y: number, w: number, h: number): void;
    drawImage(image: never, x: number, y: number, w: number, h: number): void;
  } | null;
  toBlob(callback: (blob: Blob | null) => void, type?: string, quality?: number): void;
}

export interface PhotoEnv {
  decode(blob: Blob, orientation: boolean): Promise<BitmapLike>;
  createCanvas(): CanvasLike;
}

export interface ProcessedPhoto {
  /** JPEG ya reducido y sin metadatos, con nombre normalizado. Es lo único que se sube. */
  file: File;
  width: number;
  height: number;
  small: boolean;
}

export interface ProcessOptions {
  signal?: AbortSignal;
  /** Para la calibración (D8); por defecto, los valores del módulo de configuración. */
  targetLongSidePx?: number;
  quality?: number;
}

export interface PhotoProcessor {
  process(file: File, options?: ProcessOptions): Promise<ProcessedPhoto>;
}

export function browserEnv(): PhotoEnv {
  return {
    decode: (blob, orientation) =>
      typeof createImageBitmap === "function"
        ? createImageBitmap(blob, orientation ? { imageOrientation: "from-image" } : undefined)
        : Promise.reject(new Error("createImageBitmap no disponible")),
    createCanvas: () => document.createElement("canvas") as unknown as CanvasLike,
  };
}

function throwIfAborted(signal?: AbortSignal) {
  if (signal?.aborted) throw new PhotoError("ABORTED");
}

async function decodeBitmap(env: PhotoEnv, file: File): Promise<BitmapLike> {
  try {
    return await env.decode(file, true);
  } catch {
    try {
      return await env.decode(file, false); // navegadores que no aceptan la opción de orientación
    } catch {
      throw new PhotoError("DECODE_FAILED");
    }
  }
}

function encode(canvas: CanvasLike, quality: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    try {
      canvas.toBlob((blob) => (blob && blob.size > 0 ? resolve(blob) : reject(new PhotoError("PROCESS_FAILED"))), UPLOAD_MIME, quality);
    } catch {
      reject(new PhotoError("PROCESS_FAILED"));
    }
  });
}

export function createPhotoProcessor(env: PhotoEnv = browserEnv()): PhotoProcessor {
  return {
    async process(file, options = {}) {
      const { signal, targetLongSidePx = TARGET_LONG_SIDE_PX, quality = JPEG_QUALITY } = options;
      const problem = checkInput(file);
      if (problem) throw new PhotoError(problem); // antes de decodificar: no gasta memoria
      throwIfAborted(signal);

      const bitmap = await decodeBitmap(env, file);
      let canvas: CanvasLike | null = null;
      try {
        throwIfAborted(signal);
        const size = computeTargetSize(bitmap.width, bitmap.height, targetLongSidePx);
        canvas = env.createCanvas();
        canvas.width = size.width;
        canvas.height = size.height;
        const context = canvas.getContext("2d");
        if (!context) throw new PhotoError("PROCESS_FAILED");
        context.fillStyle = "#ffffff"; // PNG/WebP con transparencia: fondo blanco, no negro
        context.fillRect(0, 0, size.width, size.height);
        context.drawImage(bitmap as never, 0, 0, size.width, size.height);
        const blob = await encode(canvas, quality);
        throwIfAborted(signal);
        return {
          file: new File([blob], UPLOAD_FILE_NAME, { type: UPLOAD_MIME }),
          width: size.width,
          height: size.height,
          small: isSmallPhoto(size),
        };
      } catch (e) {
        throw e instanceof PhotoError ? e : new PhotoError("PROCESS_FAILED");
      } finally {
        bitmap.close();
        if (canvas) {
          canvas.width = 0; // libera el búfer del canvas (Safari lo retiene si no)
          canvas.height = 0;
        }
      }
    },
  };
}
