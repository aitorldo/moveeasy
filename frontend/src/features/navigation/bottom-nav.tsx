"use client";

import { usePathname } from "next/navigation";

import { Icon, type IconName } from "@/components/ui/icons";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { parseRoute, STEP_LABELS, type StepKey } from "@/lib/navigation/breadcrumbs";
import { stepPath } from "@/lib/navigation/steps";

/** Pestañas de la navegación inferior: Inicio y 4 pasos. «Datos de la mudanza» se alcanza desde Inicio y el selector. */
const TABS: readonly { step: StepKey; label: string; icon: IconName }[] = [
  { step: "rooms", label: "Habitaciones", icon: "door" },
  { step: "packing", label: "Cajas", icon: "box" },
  { step: "budget", label: "Presupuesto", icon: "euro" },
  { step: "planner", label: "Planificador", icon: "checklist" },
];

const TAB =
  "group flex min-h-11 min-w-0 flex-1 flex-col items-center justify-center gap-0.5 px-1 text-[11px] font-bold text-slate-600 aria-[current=page]:text-blue-900";
const PILL = "flex h-[30px] w-[52px] items-center justify-center rounded-full group-aria-[current=page]:bg-blue-100";

/**
 * Navegación inferior de móvil y tablet (< 1024 px), spec 14d §2.2: `<nav aria-label="Secciones">`
 * fija, con etiqueta visible, `aria-current="page"` en la activa y el hueco de `safe-area-inset-bottom`.
 * Con la clase `lg:hidden` no está en el árbol de accesibilidad en escritorio (donde manda la barra
 * lateral). Sin mudanza activa solo ofrece Inicio y Mis mudanzas.
 */
export function BottomNav({ moveId }: { moveId: string | null }) {
  const pathname = usePathname();
  const route = parseRoute(pathname);
  return (
    <nav
      aria-label="Secciones"
      data-bottom-nav
      className="fixed inset-x-0 bottom-0 z-30 flex h-[calc(4.25rem+env(safe-area-inset-bottom))] items-start border-t border-slate-200 bg-white px-1 pt-1 pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      <Link href="/" aria-current={pathname === "/" ? "page" : undefined} className={TAB}>
        <span className={PILL}>
          <Icon name="home" className="h-5 w-5" />
        </span>
        Inicio
      </Link>
      {moveId === null ? (
        <Link href="/moves" aria-current={pathname === "/moves" ? "page" : undefined} className={TAB}>
          <span className={PILL}>
            <Icon name="menu" className="h-5 w-5" />
          </span>
          Mis mudanzas
        </Link>
      ) : (
        TABS.map(({ step, label, icon }) => (
          <Link
            key={step}
            href={stepPath(moveId, step) ?? "/moves"}
            aria-label={STEP_LABELS[step]}
            aria-current={route.moveId === moveId && route.step === step ? "page" : undefined}
            className={TAB}
          >
            <span className={PILL}>
              <Icon name={icon} className="h-5 w-5" />
            </span>
            {label}
          </Link>
        ))
      )}
    </nav>
  );
}
