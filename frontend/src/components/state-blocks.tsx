"use client";

import type { ReactNode } from "react";

import { Icon, type IconName } from "@/components/ui/icons";

/**
 * Patrón único de los estados globales (spec 14m §4): carga con esqueleto, error de bloque con «Reintentar»
 * y estado centrado (vacío / no encontrado). Sustituye a los bloques que cada pantalla repetía; los textos,
 * los roles y el comportamiento son los de siempre.
 */

const BAR = "skeleton rounded-[10px]";

/** Carga: esqueleto con la forma aproximada de una pantalla (decorativo, sin layout shift) y el texto de siempre en `role="status"`. */
export function LoadingBlock({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-3 rounded-[18px] border border-line bg-white p-5" aria-busy="true">
      <div aria-hidden="true" className="space-y-3">
        <div className={`${BAR} h-7 w-40`} />
        <div className={`${BAR} h-3.5 w-64 max-w-full`} />
        <div className={`${BAR} h-24 w-full`} />
        <div className={`${BAR} h-16 w-full`} />
      </div>
      <p role="status" className="text-sm text-slate-600">
        {children}
      </p>
    </div>
  );
}

/** Error de un bloque: mensaje (ya traducido por código) con icono y «Reintentar» secundario. */
export function ErrorBlock({ message, onRetry }: { message: ReactNode; onRetry: () => void }) {
  return (
    <div role="alert" className="space-y-3 rounded-[18px] border border-line bg-white p-4">
      <p className="flex items-start gap-2 rounded-xl bg-danger-soft px-3 py-2.5 text-sm font-medium text-danger">
        <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />
        <span>{message}</span>
      </p>
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-blue-800 bg-white px-4 py-2 font-semibold text-blue-800 hover:bg-blue-100"
      >
        <Icon name="refresh" className="h-5 w-5" />
        Reintentar
      </button>
    </div>
  );
}

/** Estado centrado (vacío, mudanza no encontrada, página no encontrada): círculo de 72 px con icono, título, texto y acciones. */
export function CenteredState({
  icon,
  tone = "brand",
  title,
  titleAs: Title = "h1",
  children,
  actions,
  role,
}: {
  icon: IconName;
  tone?: "brand" | "danger";
  title: string;
  titleAs?: "h1" | "h2";
  children?: ReactNode;
  actions?: ReactNode;
  role?: "status" | "alert";
}) {
  return (
    <div role={role} className="mx-auto flex max-w-lg flex-col items-center gap-3 rounded-[18px] border border-line bg-white px-6 py-10 text-center shadow-sm">
      <span
        aria-hidden="true"
        className={`grid h-[72px] w-[72px] place-items-center rounded-full ${tone === "danger" ? "bg-danger-soft text-danger" : "bg-blue-100 text-blue-800"}`}
      >
        <Icon name={icon} className="h-9 w-9" />
      </span>
      <Title className="text-2xl font-bold text-blue-950">{title}</Title>
      {children ? <div className="space-y-1 text-slate-600">{children}</div> : null}
      {actions ? <div className="flex flex-wrap items-center justify-center gap-3 pt-2">{actions}</div> : null}
    </div>
  );
}

/**
 * Estado vacío con ilustración (spec 14n §3, §5): variante de `CenteredState` para pantallas sin datos todavía.
 * La ilustración (un `DecorativeImage`, decorativa) va arriba; el texto es el de siempre y las acciones, las que
 * ya existían (en < 480 px a ancho completo). Solo se usa con el vacío confirmado: nunca en carga ni en error.
 */
export function EmptyState({ art, children, actions }: { art?: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-[18px] border border-line bg-white px-5 py-6 text-center shadow-sm sm:px-6 sm:py-8">
      {art ? (
        <div aria-hidden="true" className="flex items-center justify-center gap-4">
          {art}
        </div>
      ) : null}
      <div className="max-w-prose space-y-1 text-slate-700">{children}</div>
      {actions ? <div className="flex w-full flex-col items-stretch gap-3 pt-1 min-[480px]:w-auto min-[480px]:flex-row min-[480px]:items-center">{actions}</div> : null}
    </div>
  );
}

/** Enlace primario de las acciones de un estado centrado. */
export const STATE_PRIMARY_LINK =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-blue-800 px-5 py-2 font-semibold text-white hover:bg-blue-900";
export const STATE_SECONDARY_LINK =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-control-border bg-white px-5 py-2 font-semibold text-blue-950 hover:bg-blue-100";

/** Esqueleto de una pantalla completa (restauración de la sesión): título, tarjeta principal y tarjetas de resumen, con el texto de siempre. */
export function PageSkeleton({ children }: { children: ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-5xl space-y-5 p-6" aria-busy="true">
      <div aria-hidden="true" className="space-y-5">
        <div className="space-y-2">
          <div className={`${BAR} h-9 w-56`} />
          <div className={`${BAR} h-4 w-80 max-w-full`} />
        </div>
        <div className={`${BAR} h-40 w-full`} />
        <div className="grid gap-4 sm:grid-cols-3">
          <div className={`${BAR} h-24`} />
          <div className={`${BAR} h-24`} />
          <div className={`${BAR} h-24`} />
        </div>
      </div>
      <p role="status" className="text-sm text-slate-600">
        {children}
      </p>
    </div>
  );
}
