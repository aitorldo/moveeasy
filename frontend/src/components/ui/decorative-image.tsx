"use client";

import { useState } from "react";

/**
 * Imagen decorativa del pack visual (spec 14b §4): `alt=""` y `aria-hidden`, con width/height
 * explícitos y carga diferida. `<img>` plano, sin `next/image` con `fill` ni `style=""` (CSP).
 *
 * `name`: un render de `public/images/renders/` sin extensión («box-stack»), o una ruta bajo
 * `public/images/` con extensión («illustrations/route.svg»).
 *
 * Los renders traen el fondo blanco: sobre superficies claras se funden con `mix-blend-multiply`.
 * Nunca sobre fondos oscuros, scrims ni otras imágenes. `room-living` es una escena con fondo propio
 * y se muestra tal cual. Mostrar a un ancho ≤ el nativo (120–600 px).
 *
 * Si el fichero no carga (spec 14n §3) la imagen desaparece sin dejar icono roto ni hueco: el significado
 * lo dan siempre el título y el texto de la pantalla.
 */
export function DecorativeImage({
  name,
  width,
  height,
  className = "",
  priority = false,
}: {
  name: string;
  width: number;
  height: number;
  className?: string;
  /** Solo para imágenes visibles nada más cargar la pantalla. */
  priority?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  if (failed) return null;
  const isRender = !name.includes("/");
  const blend = isRender && name !== "room-living" ? "mix-blend-multiply" : "";
  return (
    // eslint-disable-next-line @next/next/no-img-element -- <img> plano: next/image con fill emitiría style="" (CSP)
    <img
      src={isRender ? `/images/renders/${name}.webp` : `/images/${name}`}
      alt=""
      aria-hidden="true"
      width={width}
      height={height}
      loading={priority ? "eager" : "lazy"}
      decoding="async"
      onError={() => setFailed(true)}
      className={[blend, className].filter(Boolean).join(" ")}
    />
  );
}
