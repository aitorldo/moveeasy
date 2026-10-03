/** Validación en cliente de la foto (spec 04, RN-7). El servidor sigue siendo la autoridad. */

export const MAX_IMAGE_BYTES = 10 * 1024 * 1024; // spec 01 / backend: 10 MB
export const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
export const ACCEPT_ATTRIBUTE = ALLOWED_IMAGE_TYPES.join(",");
const EXTENSIONS = new Set(["jpg", "jpeg", "png", "webp"]);

export type FileProblem = "NO_FILE" | "TOO_MANY" | "BAD_TYPE" | "TOO_LARGE" | "EMPTY";

export const FILE_MESSAGES: Record<FileProblem, string> = {
  NO_FILE: "Elige una foto de la habitación.",
  TOO_MANY: "Solo se puede analizar una foto cada vez.",
  BAD_TYPE: "Formato no admitido. Usa una foto JPEG, PNG o WEBP.",
  TOO_LARGE: "La foto pesa más de 10 MB. Elige una más pequeña (las fotos de móvil se pueden reducir).",
  EMPTY: "El archivo está vacío.",
};

export function validateImageSelection(files: ArrayLike<File>): FileProblem | null {
  if (files.length === 0) return "NO_FILE";
  if (files.length > 1) return "TOO_MANY";
  const file = files[0] as File;
  const extension = file.name.includes(".") ? (file.name.split(".").pop() ?? "").toLowerCase() : "";
  const typeOk =
    file.type !== ""
      ? (ALLOWED_IMAGE_TYPES as readonly string[]).includes(file.type)
      : EXTENSIONS.has(extension); // sin MIME, la extensión
  if (!typeOk) return "BAD_TYPE";
  if (file.size === 0) return "EMPTY";
  if (file.size > MAX_IMAGE_BYTES) return "TOO_LARGE";
  return null;
}
