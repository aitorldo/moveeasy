"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { Icon } from "@/components/ui/icons";
import { STATE_PRIMARY_LINK, STATE_SECONDARY_LINK } from "@/components/state-blocks";

/**
 * Error inesperado de render (spec 14m §5, hallazgo A10). NO muestra `error.message` ni `digest` ni los registra: el usuario solo
 * ve un texto fijo. «Reintentar» vuelve a renderizar el segmento (`reset`) e «Ir al inicio» lleva a la raíz.
 */
export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus(); // el foco pasa al encabezado: el lector de pantalla lo anuncia
  }, []);
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center gap-3 rounded-[18px] border border-line bg-white px-6 py-10 text-center shadow-sm">
      <span aria-hidden="true" className="grid h-[72px] w-[72px] place-items-center rounded-full bg-danger-soft text-danger">
        <Icon name="alert" className="h-9 w-9" />
      </span>
      {/* role=alert en el contenedor (no en el h1: se perdería su semántica de encabezado) */}
      <div role="alert" className="space-y-1">
        <h1 ref={heading} tabIndex={-1} className="text-2xl font-bold text-blue-950 outline-none">
          Algo ha ido mal
        </h1>
        <p className="text-slate-600">Ha ocurrido un error inesperado. Tus datos guardados no se han perdido.</p>
      </div>
      <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
        <button type="button" onClick={reset} className={STATE_PRIMARY_LINK}>
          <Icon name="refresh" className="h-5 w-5" />
          Reintentar
        </button>
        <Link href="/" className={STATE_SECONDARY_LINK}>
          Ir al inicio
        </Link>
      </div>
    </div>
  );
}
