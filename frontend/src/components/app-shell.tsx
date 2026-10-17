"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { BrandMark } from "@/components/ui/brand-logo";
import { LoginBackdrop } from "@/features/auth/login-backdrop";
import { useSession } from "@/features/auth/session-context";
import { MoveFlowProvider } from "@/features/navigation/move-flow-provider";
import { NavigationDataProvider } from "@/features/navigation/navigation-data-context";
import { BreadcrumbNav } from "@/features/navigation/breadcrumb-nav";
import { MoveSelector } from "@/features/navigation/move-selector";
import { GuardedLink as Link, useNavigationGuard } from "@/features/navigation/navigation-guard";
import { parseRoute } from "@/lib/navigation/breadcrumbs";
import { useNavigationData } from "@/features/navigation/use-navigation-data";
import { Icon } from "@/components/ui/icons";

export function AppShell({ children }: { children: ReactNode }) {
  const { state, session } = useSession();
  const { confirmLeave } = useNavigationGuard();
  const pathname = usePathname();
  const main = useRef<HTMLElement>(null);
  const lastPath = useRef(pathname);
  const nav = useNavigationData();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const authenticated = state.status === "authenticated";
  // Variante inmersiva (spec 14a §5.1): solo /login, con la foto de fondo a pantalla completa
  const immersive = pathname === "/login";
  // Estado de los pasos: el de la mudanza de la URL (carga siempre) o, fuera de una mudanza, el de la activa (perezoso)
  const urlMoveId = parseRoute(pathname).moveId;

  // Tras NAVEGAR el foco pasa al contenido (RN-13): un lector de pantalla no se queda en el enlace.
  // Se compara con la ruta anterior (no con "es la primera vez"): StrictMode ejecuta el efecto dos
  // veces al cargar y movería el foco al contenido sin que nadie haya navegado.
  useEffect(() => {
    if (lastPath.current === pathname) return;
    lastPath.current = pathname;
    main.current?.focus();
  }, [pathname]);

  return (
    <NavigationDataProvider data={nav}>
      <MoveFlowProvider moveId={urlMoveId ?? nav.active?.id ?? null} eager={urlMoveId !== null}>
      <a
        href="#contenido"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2 focus:text-blue-900"
      >
        Saltar al contenido
      </a>
      <div className={immersive ? "relative isolate flex min-h-dvh flex-col" : undefined}>
      {immersive ? <LoginBackdrop /> : null}
      <header
        data-surface={immersive ? "dark" : undefined}
        className={
          immersive
            ? "border-b border-transparent bg-transparent text-white [&_a]:text-white [&_button]:border-white [&_button]:text-white [&_button]:hover:bg-white/10"
            : "border-b border-slate-300 bg-white"
        }
        onKeyDown={(event) => {
          if (event.key === "Escape" && menuOpen) {
            setMenuOpen(false);
            menuButton.current?.focus();
          }
        }}
      >
        <div className={`relative mx-auto flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2 ${immersive ? "max-w-none lg:px-[6vw]" : "max-w-4xl"}`}>
          <Link href="/" className="inline-flex min-h-11 items-center gap-2 text-lg font-bold text-slate-900">
            <BrandMark className="h-6 w-7" />
            MoveEasy
          </Link>
          {authenticated ? (
            <>
              <div className="min-w-0 flex-1">
                <MoveSelector moves={nav.moves} active={nav.active} failed={nav.listFailed} onOpen={nav.refresh} />
              </div>
              <button
                ref={menuButton}
                type="button"
                aria-label="Menú"
                aria-expanded={menuOpen}
                aria-controls="menu-principal"
                onClick={() => setMenuOpen((v) => !v)}
                className="inline-flex min-h-11 min-w-11 items-center justify-center rounded border border-slate-600 px-3 text-slate-900 hover:bg-slate-100 md:hidden"
              >
                <Icon name="menu" />
              </button>
              <nav
                id="menu-principal"
                data-menu
                aria-label="Principal"
                className={`${menuOpen ? "flex" : "hidden"} basis-full flex-col items-stretch gap-1 pb-2 text-sm md:flex md:basis-auto md:flex-row md:items-center md:gap-4 md:pb-0`}
              >
                <Link
                  href="/account"
                  aria-current={pathname === "/account" ? "page" : undefined}
                  className="inline-flex min-h-11 items-center text-blue-900 underline-offset-2 hover:underline aria-[current=page]:font-bold"
                >
                  Cuenta
                </Link>
                {process.env.NEXT_PUBLIC_ENABLE_DIAGNOSTICS === "true" ? (
                  <Link
                    href="/diagnostics"
                    aria-current={pathname === "/diagnostics" ? "page" : undefined}
                    className="inline-flex min-h-11 items-center text-blue-900 underline-offset-2 hover:underline aria-[current=page]:font-bold"
                  >
                    Diagnóstico
                  </Link>
                ) : null}
                <button
                  type="button"
                  onClick={() => confirmLeave(() => void session.logout())}
                  className="min-h-11 rounded border border-slate-600 px-3 py-1 text-slate-900 hover:bg-slate-100"
                >
                  Cerrar sesión
                </button>
              </nav>
            </>
          ) : null}
        </div>
      </header>
      {authenticated ? <BreadcrumbNav crumbs={nav.breadcrumbs} /> : null}
      <main
        id="contenido"
        ref={main}
        tabIndex={-1}
        className={immersive ? "relative flex w-full flex-1 flex-col justify-center px-4 py-6 outline-none lg:px-[6vw]" : "mx-auto max-w-4xl px-4 py-6 outline-none"}
      >
        {children}
      </main>
      </div>
      </MoveFlowProvider>
    </NavigationDataProvider>
  );
}
