"use client";

/** Región `aria-live="polite"` siempre en el DOM: anuncia «guardado», «borrado»… sin mover el foco. */
export function LiveStatus({ message }: { message: string | null }) {
  return (
    <p role="status" aria-live="polite" className={message ? "text-sm font-medium text-green-900" : "sr-only"}>
      {message}
    </p>
  );
}
