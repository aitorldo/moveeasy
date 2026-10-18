"use client";

import { useRef, useState, type FormEvent, type ReactNode } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { DIALOG_ACTIONS, DIALOG_BTN_SECONDARY, Modal } from "@/components/modal";
import { GENERIC_MESSAGE, ApiError } from "@/lib/api/errors";
import type { IconName } from "@/components/ui/icons";
import { NAME_MESSAGES, validateName } from "@/lib/inventory/text";

/**
 * Diálogo con un campo de nombre (renombrar mudanza, crear habitación…). Valida en cliente, no
 * admite doble envío y muestra el error de la API por código. `children` añade campos extra.
 */
export function NameDialog({
  title,
  label,
  helpId,
  initial,
  submitLabel,
  onSubmit,
  onClose,
  validate,
  children,
  icon = "pencil",
}: {
  title: string;
  label: string;
  /** Id del catálogo de ayudas (`data/field_help.json`) para el campo de nombre. */
  helpId?: string;
  initial: string;
  submitLabel: string;
  /** Devuelve el nombre ya validado. Rechaza con `ApiError` para mostrar su mensaje. */
  onSubmit: (name: string) => Promise<void>;
  onClose: () => void;
  /** Validación de los campos extra (`children`): devuelve el mensaje de error o `null`. */
  validate?: () => string | null;
  children?: ReactNode;
  /** Icono de contexto: `pencil` al renombrar, `plus` al añadir. */
  icon?: IconName;
}) {
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const input = useRef<HTMLInputElement>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const name = input.current?.value ?? "";
    const problem = validateName(name);
    if (problem) {
      setError(NAME_MESSAGES[problem]);
      input.current?.focus();
      return;
    }
    const extra = validate?.() ?? null;
    if (extra) {
      setError(extra);
      return;
    }
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      await onSubmit(name.trim());
    } catch (e) {
      setError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
      submitting.current = false;
      setPending(false);
    }
  }

  return (
    <Modal title={title} onClose={pending ? () => undefined : onClose} icon={icon}>
      <form onSubmit={submit} noValidate className="space-y-3" aria-label={title}>
        <Field label={label} name="name" data-help-id={helpId} defaultValue={initial} inputRef={input} data-autofocus maxLength={200} />
        {children}
        <Alert>{error}</Alert>
        <div className={DIALOG_ACTIONS}>
          <button
            type="button"
            onClick={onClose}
            disabled={pending}
            className={DIALOG_BTN_SECONDARY}
          >
            Cancelar
          </button>
          <SubmitButton pending={pending}>{pending ? "Guardando…" : submitLabel}</SubmitButton>
        </div>
      </form>
    </Modal>
  );
}
