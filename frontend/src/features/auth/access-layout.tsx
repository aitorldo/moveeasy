import type { ReactNode } from "react";

// Presentación común de las pantallas de acceso inmersivas (spec 14a §5.4 y 14c §2): campos y botón
// de ≥ 48 px con radio 12, foco con borde de marca y errores sobre fondo `danger-soft`.
export const ACCESS_FORM_STYLE = [
  "space-y-4",
  "[&_input]:min-h-12 [&_input]:rounded-xl [&_input:focus-visible]:border-blue-800",
  "[&_button[type=submit]]:min-h-12 [&_button[type=submit]]:w-full [&_button[type=submit]]:rounded-xl [&_button[type=submit]]:font-bold",
  "[&_[role=alert]>p]:rounded-xl [&_[role=alert]>p]:bg-danger-soft [&_[role=alert]>p]:px-3 [&_[role=alert]>p]:py-2 [&_[role=alert]>p]:text-danger",
].join(" ");

/** Bienvenida (texto HTML real) + tarjeta con el h1 de la pantalla, sobre el fondo inmersivo del shell. */
export function AccessLayout({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex w-full flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
      {/* Bienvenida: texto HTML real (no h1/h2, no va en la imagen), confinado a la zona del scrim */}
      <div className="text-white lg:max-w-[50%]">
        <p className="text-3xl font-extrabold leading-tight sm:text-4xl lg:text-5xl">
          <span className="block">Tu mudanza,</span>
          <span className="block text-blue-200">más fácil que nunca</span>
        </p>
        <p className="mt-4 hidden text-lg font-medium text-blue-100 sm:block">
          Con la ayuda de la IA, planifica, organiza y controla cada paso de tu mudanza.
        </p>
      </div>
      <div className="w-full max-w-[420px] self-center rounded-[18px] border border-line bg-white p-6 shadow-xl shadow-blue-950/20 sm:p-8 lg:self-auto">
        <h1 className="mb-4 text-[1.75rem] font-extrabold leading-tight">{title}</h1>
        {children}
      </div>
    </div>
  );
}
