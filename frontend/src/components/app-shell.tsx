"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { BrandLogoDark, BrandMark } from "@/components/ui/brand-logo";
import { LoginBackdrop } from "@/features/auth/login-backdrop";
import { useSession } from "@/features/auth/session-context";
import { MoveFlowProvider } from "@/features/navigation/move-flow-provider";
import { NavigationDataProvider } from "@/features/navigation/navigation-data-context";
import { BottomNav } from "@/features/navigation/bottom-nav";
import { BreadcrumbNav } from "@/features/navigation/breadcrumb-nav";
import { MoveSelector } from "@/features/navigation/move-selector";
import { SidebarSteps } from "@/features/navigation/sidebar-steps";
import { GuardedLink as Link, useNavigationGuard } from "@/features/navigation/navigation-guard";
import { parseRoute } from "@/lib/navigation/breadcrumbs";
import { useNavigationData } from "@/features/navigation/use-navigation-data";
import { Icon } from "@/components/ui/icons";

const SIDEBAR_LINKS = [
  { href: "/", label: "Inicio", icon: "home" },
  { href: "/moves", label: "Mis mudanzas", icon: "menu" },
] as const;

/** En la barra lateral los enlaces de cuenta se ven como ítems sobre navy (solo ≥ 1024 px) */
const SIDE_ITEM = "lg:gap-3 lg:rounded-xl lg:px-3 lg:text-blue-100 lg:no-underline lg:hover:bg-white/10 lg:hover:text-white lg:hover:no-underline";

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
  const immersive = pathname === "/login" || pathname === "/register";
  // Shell autenticado (spec 14d): en ≥ 1024 px la cabecera es una barra lateral
  const sidebar = authenticated && !immersive;
  // Inicio, Mis mudanzas, Datos de la mudanza y Habitaciones (lista y habitación) y Cajas y materiales, Presupuesto y Planificador ocupan todo el ancho del contenedor fluido; el resto de pantallas conservan su ancho interior de lectura
  // (una columna de formularios, tablas y tarjetas, ≈ 896 px y centrada) para no romper su maquetación
  const fluid = pathname === "/" || pathname === "/moves" || pathname === "/account" || ["details", "rooms", "packing", "budget", "planner"].includes(parseRoute(pathname).step ?? "");
  const urlMoveId = parseRoute(pathname).moveId;
  // Mudanza activa «pegajosa»: al cambiar de ruta la lista se revalida y `nav.active` queda un instante en null. Sin
  // esto la barra lateral parpadearía y el flujo se descartaría y volvería a pedir al volver a Inicio (spec 14d §2.3).
  const [lastActive, setLastActive] = useState<string | null>(null);
  if (!authenticated && lastActive !== null) setLastActive(null);
  if (authenticated && nav.active && lastActive !== nav.active.id) setLastActive(nav.active.id);
  const remembered = lastActive !== null && nav.moves?.some((m) => m.id === lastActive) ? lastActive : null;
  const flowMoveId = urlMoveId ?? nav.active?.id ?? remembered;
  const shellMoveId = nav.notFound ? null : flowMoveId;
  // Estado de los pasos (spec 14d §2.3): el de la mudanza de la URL o, fuera de una mudanza, el de la activa; carga siempre
  // (la barra lateral lo muestra en todas las pantallas) y solo se repite en cada ruta dentro de una mudanza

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
      <MoveFlowProvider moveId={flowMoveId} eager refreshOnRoute={urlMoveId !== null}>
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
            : sidebar
              ? // En ≥ 1024 px la misma cabecera es la barra lateral (un solo DOM: no hay dos copias de la navegación)
                "sticky top-0 z-30 border-b border-slate-200 bg-white lg:fixed lg:inset-y-0 lg:left-0 lg:flex lg:w-[248px] lg:flex-col lg:border-0 lg:bg-blue-950 lg:px-3.5 lg:py-5 lg:text-blue-100 lg:[&_:focus-visible]:outline-white"
              : "border-b border-slate-300 bg-white"
        }
        onKeyDown={(event) => {
          if (event.key === "Escape" && menuOpen) {
            setMenuOpen(false);
            menuButton.current?.focus();
          }
        }}
      >
        <div
          className={`relative mx-auto flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2 ${
            immersive ? "max-w-none lg:px-[6vw]" : sidebar ? "min-h-16 max-w-none flex-nowrap lg:contents" : "max-w-4xl"
          }`}
        >
          <Link
            href="/"
            className={`inline-flex min-h-11 items-center gap-2 text-lg font-bold text-slate-900 ${sidebar ? "lg:mb-3 lg:min-h-14 lg:px-1" : ""}`}
          >
            {sidebar ? (
              <>
                <BrandMark className="h-8 w-9 lg:hidden" />
                <BrandLogoDark className="hidden h-14 w-44 lg:block" />
                <span className="sr-only">MoveEasy</span>
              </>
            ) : (
              <>
                <BrandMark className="h-6 w-7" />
                MoveEasy
              </>
            )}
          </Link>
          {authenticated ? (
            <>
              {sidebar ? (
                <nav aria-label="Atajos de la aplicación" className="hidden lg:block">
                  <ul className="space-y-0.5">
                    {SIDEBAR_LINKS.map(({ href, label, icon }) => (
                      <li key={href}>
                        <Link
                          href={href}
                          aria-current={pathname === href ? "page" : undefined}
                          className="flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-semibold text-blue-100 hover:bg-white/10 hover:text-white aria-[current=page]:bg-blue-800 aria-[current=page]:text-white"
                        >
                          <Icon name={icon} className="h-5 w-5" />
                          {label}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </nav>
              ) : null}
              <div className={`min-w-0 flex-1 ${sidebar ? "lg:mt-5 lg:flex-none" : ""}`}>
                {sidebar ? <p className="mb-1.5 hidden px-3 text-xs font-bold uppercase tracking-wider text-blue-300 lg:block">Mudanza activa</p> : null}
                <MoveSelector moves={nav.moves} active={nav.active} failed={nav.listFailed} onOpen={nav.refresh} />
              </div>
              {sidebar && shellMoveId ? (
                <div className="hidden lg:mt-2 lg:block">
                  <SidebarSteps moveId={shellMoveId} />
                </div>
              ) : null}
              <button
                ref={menuButton}
                type="button"
                aria-label="Menú"
                aria-expanded={menuOpen}
                aria-controls="menu-principal"
                onClick={() => setMenuOpen((v) => !v)}
                className={
                  sidebar
                    ? "inline-flex min-h-11 min-w-11 items-center justify-center rounded-full bg-blue-950 text-white hover:bg-blue-900 lg:hidden"
                    : "inline-flex min-h-11 min-w-11 items-center justify-center rounded border border-slate-600 px-3 text-slate-900 hover:bg-slate-100 lg:hidden"
                }
              >
                <Icon name={sidebar ? "user" : "menu"} />
              </button>
              <nav
                id="menu-principal"
                data-menu
                aria-label="Principal"
                className={`${menuOpen ? "flex" : "hidden"} flex-col items-stretch gap-1 text-sm lg:flex lg:basis-auto lg:gap-0.5 ${
                  sidebar
                    ? "absolute right-3 top-full z-40 mt-1 w-56 rounded-xl border border-slate-200 bg-white p-2 shadow-lg lg:static lg:z-auto lg:mt-auto lg:w-auto lg:rounded-none lg:border-0 lg:bg-transparent lg:p-0 lg:shadow-none"
                    : "basis-full pb-2 lg:flex-row lg:items-center lg:gap-4 lg:pb-0"
                }`}
              >
                <Link
                  href="/account"
                  aria-current={pathname === "/account" ? "page" : undefined}
                  className={`inline-flex min-h-11 items-center text-blue-900 underline-offset-2 hover:underline aria-[current=page]:font-bold ${SIDE_ITEM}`}
                >
                  {sidebar ? <Icon name="user" className="hidden h-5 w-5 lg:block" /> : null}
                  Cuenta
                </Link>
                {process.env.NEXT_PUBLIC_ENABLE_DIAGNOSTICS === "true" ? (
                  <Link
                    href="/diagnostics"
                    aria-current={pathname === "/diagnostics" ? "page" : undefined}
                    className={`inline-flex min-h-11 items-center text-blue-900 underline-offset-2 hover:underline aria-[current=page]:font-bold ${SIDE_ITEM}`}
                  >
                    {sidebar ? <Icon name="info" className="hidden h-5 w-5 lg:block" /> : null}
                    Diagnóstico
                  </Link>
                ) : null}
                <button
                  type="button"
                  onClick={() => confirmLeave(() => void session.logout())}
                  className={`inline-flex min-h-11 items-center rounded border border-slate-600 px-3 py-1 text-left text-slate-900 hover:bg-slate-100 ${sidebar ? "lg:gap-3 lg:border-0 lg:py-0 lg:text-blue-100 lg:hover:bg-white/10 lg:hover:text-white" : ""}`}
                >
                  {sidebar ? <Icon name="logout" className="hidden h-5 w-5 lg:block" /> : null}
                  Cerrar sesión
                </button>
              </nav>
            </>
          ) : null}
        </div>
      </header>
      <div className={sidebar ? "relative lg:pl-[248px]" : undefined} data-has-crumbs={sidebar && nav.breadcrumbs.items.length > 0 ? "" : undefined}>
        {authenticated ? <BreadcrumbNav crumbs={nav.breadcrumbs} fluid={sidebar && fluid} /> : null}
        <main
          id="contenido"
          ref={main}
          tabIndex={-1}
          className={
            immersive
              ? "relative flex w-full flex-1 flex-col justify-center px-4 py-6 outline-none lg:px-[6vw]"
              : sidebar
                ? // Contenedor fluido (spec 14e, ajuste web): todo el ancho a la derecha de la barra lateral, con 32–40 px de
                  // margen; el tope de 2560 px es solo de seguridad. Cada página fija su propio ancho interior.
                  "mx-auto w-full max-w-[2560px] px-4 pb-[calc(var(--bottom-nav-h)+1.5rem)] pt-6 outline-none lg:px-8 lg:pb-8 xl:px-10"
                : "relative mx-auto max-w-4xl px-4 py-6 outline-none"
          }
        >
          {/* El contenedor es siempre el mismo elemento (solo cambia su clase): si apareciera y desapareciera al pasar de una
              pantalla ancha a una de lectura, React remontaría el marco de los pasos y se perdería el foco al h1 (R10.5) */}
          {sidebar ? <div className={fluid ? undefined : "mx-auto max-w-4xl"}>{children}</div> : children}
        </main>
      </div>
      {sidebar ? <BottomNav moveId={shellMoveId} /> : null}
      </div>
      </MoveFlowProvider>
    </NavigationDataProvider>
  );
}
