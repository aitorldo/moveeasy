"use client";

import { useId, type ReactNode, type Ref } from "react";

import { Icon } from "@/components/ui/icons";

export function Field({
  label,
  hint,
  error,
  inputRef,
  ...input
}: {
  label: string;
  hint?: string;
  error?: string | null;
  inputRef?: Ref<HTMLInputElement>;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-semibold text-blue-950">
        {label}
      </label>
      <input
        id={id}
        ref={inputRef}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className="block min-h-12 w-full rounded-xl border border-control-border bg-white px-3 py-2 text-slate-900"
        {...input}
      />
      {hint ? (
        <p id={hintId} className="text-sm text-slate-600">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="flex items-start gap-1.5 text-sm text-danger">
          <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />
          {error}
        </p>
      ) : null}
    </div>
  );
}

/** Región de anuncios: siempre en el DOM para que los lectores de pantalla anuncien los cambios. */
export function Alert({ children, tone = "error" }: { children?: ReactNode; tone?: "error" | "info" }) {
  return (
    <div role={children ? "alert" : undefined} aria-live="assertive" className="min-h-6">
      {children ? (
        <p
          className={
            tone === "error"
              ? "flex items-start gap-2 rounded-xl bg-danger-soft px-3 py-2 text-sm font-medium text-danger"
              : "text-sm text-slate-800"
          }
        >
          {tone === "error" ? <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" /> : null}
          {children}
        </p>
      ) : null}
    </div>
  );
}

export function SubmitButton({
  children,
  pending,
  disabled,
  tone = "primary",
}: {
  children: ReactNode;
  pending?: boolean;
  disabled?: boolean;
  /** `danger` para confirmar una acción que ya es destructiva (p. ej. borrar la cuenta). */
  tone?: "primary" | "danger";
}) {
  return (
    <button
      type="submit"
      disabled={pending || disabled}
      aria-busy={pending || undefined}
      className={`min-h-11 rounded-xl px-4 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:bg-slate-400 ${tone === "danger" ? "bg-danger hover:bg-danger/90" : "bg-blue-800 hover:bg-blue-900"}`}
    >
      {children}
    </button>
  );
}
