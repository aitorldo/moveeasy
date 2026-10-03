export type PasswordProblem = "TOO_SHORT" | "TOO_LONG" | "BLANK";

export const PASSWORD_MIN = 12;
export const PASSWORD_MAX = 128;

/**
 * Política de la spec 03 (RN-1) que el cliente puede comprobar: 12-128 CARACTERES (no unidades
 * UTF-16) y no solo espacios. La lista de contraseñas comunes es del servidor: un 422 genérico
 * puede deberse a ella.
 */
export function validatePassword(password: string): PasswordProblem | null {
  const length = [...password].length;
  if (length > PASSWORD_MAX) return "TOO_LONG";
  if (password.trim() === "") return "BLANK";
  if (length < PASSWORD_MIN) return "TOO_SHORT";
  return null;
}

export function validateEmail(email: string): string | null {
  const value = email.trim();
  if (value.length === 0) return "Escribe tu email.";
  if (value.length > 254 || !/^[^\s@]+@[^\s@.]+(\.[^\s@.]+)+$/.test(value)) {
    return "Escribe un email válido, por ejemplo nombre@ejemplo.com.";
  }
  return null;
}

export const PASSWORD_MESSAGES: Record<PasswordProblem, string> = {
  TOO_SHORT: `La contraseña debe tener al menos ${PASSWORD_MIN} caracteres.`,
  TOO_LONG: `La contraseña no puede superar los ${PASSWORD_MAX} caracteres.`,
  BLANK: "La contraseña no puede estar formada solo por espacios.",
};
