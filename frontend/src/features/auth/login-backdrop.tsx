/**
 * Fondo a pantalla completa del login (spec 14a §5.1–5.3). Decorativo: sin texto ni foco.
 * `<img>` plano: `next/image` con `fill` emitiría `style=""` y la CSP lo bloquea.
 * Scrim navy: ≥ 0.70 en toda la zona con texto (≥ 0.75 bajo el subtítulo), ~0.30 en el lado derecho.
 */
export function LoginBackdrop() {
  return (
    <div aria-hidden="true" data-surface="dark" className="absolute inset-0 -z-10 overflow-hidden bg-blue-950">
      {/* eslint-disable-next-line @next/next/no-img-element -- ver el comentario del componente */}
      <img
        src="/images/login-hero-full.webp"
        alt=""
        width={1376}
        height={768}
        loading="eager"
        fetchPriority="high"
        decoding="async"
        className="absolute inset-0 h-full w-full object-cover object-[25%_50%]"
      />
      <div
        data-testid="login-scrim"
        className="absolute inset-0 bg-blue-950/75 lg:bg-transparent lg:bg-linear-to-r lg:from-blue-950/85 lg:via-blue-950/75 lg:via-55% lg:to-blue-950/30"
      />
    </div>
  );
}
