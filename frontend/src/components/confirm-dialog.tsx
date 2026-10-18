"use client";

import type { ReactNode } from "react";

import { Alert } from "@/components/form";
import { DIALOG_ACTIONS, DIALOG_BTN_DANGER, DIALOG_BTN_PRIMARY, DIALOG_BTN_SECONDARY, Modal, type DialogTone } from "@/components/modal";
import type { IconName } from "@/components/ui/icons";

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
  icon,
  iconTone,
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
  /** Icono de contexto (por defecto `trash` si destruye y `info` si no). */
  icon?: IconName;
  iconTone?: DialogTone;
}) {
  return (
    <Modal
      title={title}
      onClose={pending ? () => undefined : onCancel}
      icon={icon ?? (tone === "danger" ? "trash" : "info")}
      tone={iconTone ?? (tone === "danger" ? "danger" : "brand")}
    >
      <div className="space-y-3 text-[14.5px] text-slate-600">{children}</div>
      <Alert>{error}</Alert>
      <div className={DIALOG_ACTIONS}>
        <button
          type="button"
          data-autofocus
          onClick={onCancel}
          disabled={pending}
          className={DIALOG_BTN_SECONDARY}
        >
          Cancelar
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={pending}
          aria-busy={pending || undefined}
          className={tone === "danger" ? DIALOG_BTN_DANGER : DIALOG_BTN_PRIMARY}
        >
          {pending ? pendingLabel : confirmLabel}
        </button>
      </div>
    </Modal>
  );
}
