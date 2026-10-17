/**
 * Logotipo de MoveEasy (spec 14b-bis §3). SVG de public/images/brand servido desde 'self' con un
 * <img> normal (sin next/image fill ni style): no se inlinan ni se editan.
 *
 * - `full`: símbolo + «MoveEasy» + eslogan (592×189). Mínimo 140 px de ancho: por debajo el eslogan
 *   no se lee y hay que usar `mark`. `onDark` usa la versión para fondos navy/oscuros.
 * - `mark`: solo el símbolo (172×152). Mínimo 24 px. Es el mismo fichero sobre claro y oscuro.
 * - Nombre accesible «MoveEasy» (`alt`). Con `decorative` (p. ej. junto al texto «MoveEasy») el icono
 *   se oculta: `alt=""` + `aria-hidden`.
 */
const SIZES = {
  full: { ratio: 189 / 592, min: 140, defaultWidth: 592 },
  mark: { ratio: 152 / 172, min: 24, defaultWidth: 172 },
} as const;

export function BrandLogo({
  variant = "full",
  onDark = false,
  decorative = false,
  width,
  className = "",
}: {
  variant?: "full" | "mark";
  onDark?: boolean;
  decorative?: boolean;
  /** Ancho en px (se limita al mínimo legible); el alto sale de la proporción del logotipo. */
  width?: number;
  className?: string;
}) {
  const { ratio, min, defaultWidth } = SIZES[variant];
  const w = Math.max(min, Math.round(width ?? defaultWidth));
  const file = variant === "mark" ? "moveeasy-mark" : onDark ? "moveeasy-logo-on-dark" : "moveeasy-logo";
  return (
    // eslint-disable-next-line @next/next/no-img-element -- <img> plano: next/image con fill emitiría style="" (CSP)
    <img
      src={`/images/brand/${file}.svg`}
      alt={decorative ? "" : "MoveEasy"}
      aria-hidden={decorative ? "true" : undefined}
      width={w}
      height={Math.round(w * ratio)}
      decoding="async"
      className={className || undefined}
    />
  );
}

/**
 * Símbolo decorativo de la marca como fondo CSS (`.brand-mark` en globals.css), para la cabecera junto
 * al texto «MoveEasy»: allí no puede haber un <img> (los tests de cabecera comprueban que un nombre de
 * mudanza con HTML no crea ninguno). El tamaño va en `className` (proporción 172:152, mín. 24 px).
 */
export function BrandMark({ className = "h-6 w-7" }: { className?: string }) {
  return <span aria-hidden="true" className={`brand-mark inline-block shrink-0 ${className}`} />;
}

/**
 * Logotipo completo para fondos oscuros (barra lateral) como fondo CSS (`.brand-logo-dark`), por la misma
 * razón que `BrandMark`: sin `<img>` en la cabecera. 176×56 px (≥ 140 px de ancho, proporción 592:189).
 * El nombre accesible lo pone el enlace que lo contiene.
 */
export function BrandLogoDark({ className = "h-14 w-44" }: { className?: string }) {
  return <span aria-hidden="true" className={`brand-logo-dark block shrink-0 ${className}`} />;
}
