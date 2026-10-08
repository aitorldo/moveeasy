"use client";

import type { ReactNode } from "react";

import { Alert } from "@/components/form";
import { Modal } from "@/components/modal";

/**
 * Confirmación de una acción destructiva (WCAG, spec 06 §9): diálogo con foco atrapado y devuelto
 * al botón que lo abrió. El botón de confirmar no admite doble envío mientras `pending`.
 */
export function ConfirmDialog({
  title,
  children,
  confirmLabel,
  pending,
  error,
  onConfirm,
  onCancel,
  pendingLabel = "Borrando…",
  tone = "danger",
}: {
  title: string;
  children: ReactNode;
  confirmLabel: string;
  pending: boolean;
  error?: string | null;
  onConfirm: () => void;
  onCancel: () => void;
  /** Texto del botón mientras se ejecuta (por defecto el de un borrado). */
  pendingLabel?: string;
  /** `primary` para confirmar un cambio que no destruye nada. */
  tone?: "danger" | "primary";
}) {
  return (
    <Modal title={title} onClose={pending ? () => undefined : onCancel}>
      <div className="space-y-3">{children}</div>
      <Alert>{error}</Alert>
      <div className="flex justify-end gap-3">
        <button
          type="button"
          data-autofocus
          onClick={onCancel}
          disabled={pending}
          className="rounded border border-slate-600 px-4 py-2 text-slate-900 hover:bg-slate-100 disabled:cursor-not-allowed"
        >
          Cancelar
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={pending}
          aria-busy={pending || undefined}
          className={`rounded px-4 py-2 font-medium text-white disabled:cursor-not-allowed disabled:bg-slate-600 ${
            tone === "danger" ? "bg-red-800 hover:bg-red-900" : "bg-blue-800 hover:bg-blue-900"
          }`}
        >
          {pending ? pendingLabel : confirmLabel}
        </button>
      </div>
    </Modal>
  );
}
