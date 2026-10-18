"use client";

import "./globals.css";

/**
 * Último recurso (spec 14m §5): un error en el propio layout raíz. Sustituye al documento entero, así que no usa el shell ni los proveedores
 * y es mínima. Sin `error.message` ni `digest`; «Reintentar» llama a `reset` y «Ir al inicio» recarga la raíz.
 */
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="es">
      <body className="min-h-screen bg-slate-50 text-slate-900">
        <main className="mx-auto flex min-h-screen max-w-lg flex-col items-center justify-center gap-3 px-6 text-center">
          <div role="alert" className="space-y-1">
            <h1 className="text-2xl font-bold text-blue-950">Algo ha ido mal</h1>
            <p className="text-slate-600">Ha ocurrido un error inesperado. Tus datos guardados no se han perdido.</p>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <button
              type="button"
              onClick={reset}
              className="inline-flex min-h-11 items-center justify-center rounded-xl bg-blue-800 px-5 py-2 font-semibold text-white hover:bg-blue-900"
            >
              Reintentar
            </button>
            {/* Enlace normal (<a>): el router de Next puede no estar disponible si falló el layout */}
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages -- recarga completa a propósito: el layout raíz ha fallado */}
            <a
              href="/"
              className="inline-flex min-h-11 items-center justify-center rounded-xl border border-control-border bg-white px-5 py-2 font-semibold text-blue-950 hover:bg-blue-100"
            >
              Ir al inicio
            </a>
          </div>
        </main>
      </body>
    </html>
  );
}
