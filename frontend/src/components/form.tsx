"use client";

import { useId, type ReactNode, type Ref } from "react";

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
      <label htmlFor={id} className="block text-sm font-medium text-slate-900">
        {label}
      </label>
      <input
        id={id}
        ref={inputRef}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className="block min-h-11 w-full rounded border border-control-border bg-white px-3 py-2 text-slate-900"
        {...input}
      />
      {hint ? (
        <p id={hintId} className="text-sm text-slate-700">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="text-sm text-red-800">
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
        <p className={tone === "error" ? "text-sm font-medium text-red-800" : "text-sm text-slate-800"}>{children}</p>
      ) : null}
    </div>
  );
}

export function SubmitButton({
  children,
  pending,
  disabled,
}: {
  children: ReactNode;
  pending?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      type="submit"
      disabled={pending || disabled}
      aria-busy={pending || undefined}
      className="rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900 disabled:cursor-not-allowed disabled:bg-slate-600"
    >
      {children}
    </button>
  );
}
