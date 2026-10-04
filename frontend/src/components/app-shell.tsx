"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";

import { useSession } from "@/features/auth/session-context";
import { GuardedLink as Link, useNavigationGuard } from "@/features/navigation/navigation-guard";

const DIAGNOSTICS = process.env.NEXT_PUBLIC_ENABLE_DIAGNOSTICS === "true";

const LINKS = [
  { href: "/", label: "Inicio" },
  { href: "/moves", label: "Mudanzas" },
  { href: "/analyze", label: "Analizar habitación" },
  { href: "/packing", label: "Cajas y materiales" },
  { href: "/account", label: "Cuenta" },
  ...(DIAGNOSTICS ? [{ href: "/diagnostics", label: "Diagnóstico" }] : []),
];

export function AppShell({ children }: { children: ReactNode }) {
  const { state, session } = useSession();
  const { confirmLeave } = useNavigationGuard();
  const pathname = usePathname();
  const main = useRef<HTMLElement>(null);
  const lastPath = useRef(pathname);

  // Tras NAVEGAR el foco pasa al contenido (RN-13): un lector de pantalla no se queda en el enlace.
  // Se compara con la ruta anterior (no con "es la primera vez"): StrictMode ejecuta el efecto dos
  // veces al cargar y movería el foco al contenido sin que nadie haya navegado.
  useEffect(() => {
    if (lastPath.current === pathname) return;
    lastPath.current = pathname;
    main.current?.focus();
  }, [pathname]);

  return (
    <>
      <a
        href="#contenido"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2 focus:text-blue-900"
      >
        Saltar al contenido
      </a>
      <header className="border-b border-slate-300 bg-white">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <Link href="/" className="text-lg font-bold text-slate-900">
            MoveEasy
          </Link>
          {state.status === "authenticated" ? (
            <nav aria-label="Principal" className="flex flex-wrap items-center gap-4 text-sm">
              {LINKS.map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  aria-current={pathname === link.href ? "page" : undefined}
                  className="text-blue-900 underline-offset-2 hover:underline aria-[current=page]:font-bold"
                >
                  {link.label}
                </Link>
              ))}
              <button
                type="button"
                onClick={() => confirmLeave(() => void session.logout())}
                className="rounded border border-slate-600 px-3 py-1 text-slate-900 hover:bg-slate-100"
              >
                Cerrar sesión
              </button>
            </nav>
          ) : null}
        </div>
      </header>
      <main id="contenido" ref={main} tabIndex={-1} className="mx-auto max-w-4xl px-4 py-6 outline-none">
        {children}
      </main>
    </>
  );
}
