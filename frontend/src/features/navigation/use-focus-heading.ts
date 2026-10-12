"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

import { parseRoute } from "@/lib/navigation/breadcrumbs";

const GIVE_UP_MS = 5000;

/**
 * Al cambiar de paso o de habitación, el foco pasa al `h1` de la nueva pantalla (spec 12, R10.5; AC-25).
 * No actúa en la carga inicial ni al moverse dentro del mismo paso (salvo de una habitación a otra). El `h1` puede no existir aún (la pantalla
 * está cargando datos): se espera a que aparezca, con un tope. Se difiere un instante para ir
 * DESPUÉS de `AppShell`, que al cambiar de ruta deja el foco en `<main>` (RN-13).
 */
export function useFocusHeadingOnStep(): void {
  const pathname = usePathname();
  const { step, roomId } = parseRoute(pathname);
  // Cambiar de paso, o de habitación dentro de las habitaciones (R10.5 en la fase F), mueve el foco
  const place = `${step ?? ""}:${roomId ?? ""}`;
  const previous = useRef({ step, roomId });

  useEffect(() => {
    const before = previous.current;
    previous.current = { step, roomId };
    const switchedRoom = before.roomId !== null && roomId !== null && before.roomId !== roomId;
    if (step === null || (before.step === step && !switchedRoom)) return;

    const main = document.querySelector("main");
    if (!main) return;
    let observer: MutationObserver | undefined;
    let giveUp: ReturnType<typeof setTimeout> | undefined;

    function focusHeading(): boolean {
      const heading = main?.querySelector("h1");
      if (!heading) return false;
      heading.setAttribute("tabindex", "-1"); // un h1 no es enfocable por defecto
      heading.focus();
      return true;
    }

    const start = setTimeout(() => {
      if (focusHeading()) return;
      observer = new MutationObserver(() => {
        if (focusHeading()) {
          observer?.disconnect();
          clearTimeout(giveUp);
        }
      });
      observer.observe(main, { childList: true, subtree: true });
      giveUp = setTimeout(() => observer?.disconnect(), GIVE_UP_MS);
    }, 0);

    return () => {
      clearTimeout(start);
      clearTimeout(giveUp);
      observer?.disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `place` resume (step, roomId)
  }, [place]);
}
