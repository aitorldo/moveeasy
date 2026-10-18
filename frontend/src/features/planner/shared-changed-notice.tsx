"use client";

import type { SharedField } from "@/lib/profile/profile";
import { SHARED_FIELD_LABELS } from "@/lib/profile/profile";
import { Icon } from "@/components/ui/icons";

/**
 * Aviso de «datos cambiados» (spec 13 §7.4): los datos compartidos de la mudanza ya no coinciden con
 * los que usó el planificador al generarse. Solo informa y ofrece revisar: NUNCA regenera nada solo
 * (D8). Mismo patrón visual que el aviso de dependencia de los pasos (`StepNotice`).
 */
export function SharedChangedNotice({
  changed,
  pending,
  onReview,
}: {
  changed: readonly SharedField[];
  pending: boolean;
  onReview: () => void;
}) {
  if (changed.length === 0) return null;
  return (
    <div role="status" aria-label="Aviso de datos cambiados" className="space-y-3 rounded-2xl border border-warn bg-warn-soft p-4 text-sm text-slate-900">
      <p>
        <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom text-warn" />
        <span className="font-medium">Los datos de la mudanza han cambiado desde que creaste el planificador.</span> Ha cambiado:{" "}
        {changed.map((field) => SHARED_FIELD_LABELS[field]).join(", ")}. Las tareas siguen como estaban hasta que lo revises.
      </p>
      <button
        type="button"
        onClick={onReview}
        disabled={pending}
        className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-warn bg-white px-4 py-2 font-semibold text-warn hover:bg-white/60 disabled:cursor-not-allowed"
      >
        <Icon name="refresh" className="h-5 w-5 shrink-0" />
        Revisar y regenerar
      </button>
    </div>
  );
}
