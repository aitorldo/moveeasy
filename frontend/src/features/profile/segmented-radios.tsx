"use client";

import { Icon } from "@/components/ui/icons";

/**
 * Radios nativos con aspecto de control segmentado (spec 14g §4.2): borde, opciones de ≥ 44 px y, en la
 * activa, fondo `blue-800`, texto blanco y `check` delante. La semántica es la de siempre (inputs
 * `type="radio"` con su `label`, mismo nombre accesible, mismos valores y flechas del teclado); el estado
 * no depende solo del color. Cada input es transparente y cubre su segmento (así sigue siendo clicable y
 * accionable por código) y el foco se dibuja en el segmento.
 */
export function SegmentedRadios<T extends string>({
  name,
  options,
  value,
  onChange,
}: {
  name: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div className="inline-grid max-w-full grid-cols-2 gap-px overflow-hidden rounded-xl border border-slate-300 bg-slate-300 sm:grid-flow-col sm:grid-cols-none">
      {options.map((o) => (
        <label key={o.value || "unset"} className="group relative flex min-h-11 min-w-0 cursor-pointer">
          <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} className="peer absolute inset-0 z-10 m-0 h-full w-full cursor-pointer opacity-0" />
          <span className="flex min-h-11 flex-1 items-center justify-center gap-1.5 whitespace-nowrap bg-white px-4 text-sm font-semibold text-blue-950 hover:bg-blue-50 peer-checked:bg-blue-800 peer-checked:text-white peer-checked:hover:bg-blue-800 peer-focus-visible:outline-[3px] peer-focus-visible:-outline-offset-3 peer-focus-visible:outline-blue-900">
            <Icon name="check" className="hidden h-4 w-4 group-has-[:checked]:block" />
            {o.label}
          </span>
        </label>
      ))}
    </div>
  );
}
