"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/ui/icons";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Botones de la plantilla común de diálogos (spec 14m §3): objetivo de 44 px; el orden lo decide cada diálogo. */
export const DIALOG_BTN = "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2 font-semibold disabled:cursor-not-allowed";
export const DIALOG_BTN_SECONDARY = `${DIALOG_BTN} border border-control-border bg-white text-blue-950 hover:bg-blue-100`;
export const DIALOG_BTN_PRIMARY = `${DIALOG_BTN} bg-blue-800 text-white hover:bg-blue-900 disabled:bg-slate-400`;
export const DIALOG_BTN_DANGER = `${DIALOG_BTN} bg-danger text-white hover:bg-danger/90 disabled:bg-slate-400`;
/** Fila de acciones: a la derecha en escritorio; apiladas a ancho completo con la principal arriba en móvil. */
export const DIALOG_ACTIONS = "flex justify-end gap-3 max-sm:flex-col-reverse max-sm:[&>*]:w-full";

/** Adorno del icono de contexto (solo cambia el aspecto; la semántica del diálogo no cambia). */
export type DialogTone = "danger" | "brand" | "warn";
const TONE_STYLE: Record<DialogTone, string> = {
  danger: "bg-danger-soft text-danger",
  brand: "bg-blue-100 text-blue-900",
  warn: "bg-warn-soft text-warn",
};

/**
 * Diálogo modal accesible (RN-13): `role="dialog"`/`aria-modal`, foco inicial dentro, el foco no
 * escapa con Tab, Escape cierra y el foco vuelve al elemento que lo abrió. Plantilla común (spec 14m §3):
 * icono de contexto, título, contenido y un botón × que hace lo mismo que Escape (va el último en el
 * orden de tabulación para no cambiar el foco inicial; `closeButton={false}` si el diálogo ya tiene «Cerrar»).
 */
export function Modal({
  title,
  onClose,
  children,
  wide,
  icon,
  tone = "brand",
  closeButton = true,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  icon?: IconName;
  tone?: DialogTone;
  closeButton?: boolean;
}) {
  const titleId = useId();
  const ref = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const dialog = ref.current;
    const first = dialog?.querySelector<HTMLElement>("[data-autofocus]") ?? dialog?.querySelector<HTMLElement>(FOCUSABLE);
    first?.focus();

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab" || !dialog) return;
      const items = [...dialog.querySelectorAll<HTMLElement>(FOCUSABLE)];
      if (items.length === 0) return;
      const firstItem = items[0] as HTMLElement;
      const lastItem = items[items.length - 1] as HTMLElement;
      if (event.shiftKey && document.activeElement === firstItem) {
        event.preventDefault();
        lastItem.focus();
      } else if (!event.shiftKey && document.activeElement === lastItem) {
        event.preventDefault();
        firstItem.focus();
      } else if (!dialog.contains(document.activeElement)) {
        event.preventDefault();
        firstItem.focus();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      opener?.focus();
    };
  }, []);

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-blue-950/55 p-4">
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={`relative max-h-[calc(100dvh-2rem)] w-full space-y-4 overflow-y-auto rounded-[20px] bg-white p-6 shadow-2xl shadow-blue-950/30 sm:p-[26px] ${wide ? "max-w-2xl" : "max-w-[30rem]"}`}
      >
        {icon ? (
          <span aria-hidden="true" className={`grid h-12 w-12 place-items-center rounded-full ${TONE_STYLE[tone]}`}>
            <Icon name={icon} className="h-6 w-6" />
          </span>
        ) : null}
        <h2 id={titleId} className="pr-10 text-xl font-bold text-blue-950">
          {title}
        </h2>
        {children}
        {closeButton ? (
          <button
            type="button"
            aria-label="Cerrar"
            onClick={() => onCloseRef.current()}
            className="absolute right-3 top-3 grid h-11 w-11 place-items-center rounded-lg text-slate-600 hover:bg-slate-100"
          >
            <Icon name="x" className="h-5 w-5" />
          </button>
        ) : null}
      </div>
    </div>
  );
}
