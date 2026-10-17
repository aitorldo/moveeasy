import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import type { Breadcrumbs } from "@/lib/navigation/breadcrumbs";

/**
 * Migas de pan (spec 12, R5.6 y R10.4). Escritorio: lista completa con `aria-current="page"` en
 * la última. Móvil: solo el nivel superior, `‹ {mudanza}`. Una sola `<nav>`: la variante oculta por
 * CSS no está en el árbol de accesibilidad.
 */
export function BreadcrumbNav({ crumbs, fluid = false }: { crumbs: Breadcrumbs; fluid?: boolean }) {
  if (crumbs.items.length === 0) return null;
  const { short } = crumbs;
  return (
    <nav aria-label="Migas de pan" className="border-b border-slate-200 bg-slate-50">
      <div className={`mx-auto px-4 text-sm ${fluid ? "max-w-[2560px] lg:px-8 xl:px-10" : "max-w-4xl"}`}>
        <ol className="hidden min-h-11 flex-wrap items-center gap-x-2 md:flex">
          {crumbs.items.map((crumb, index) => {
            const last = index === crumbs.items.length - 1;
            return (
              <li key={`${index}-${crumb.label}`} aria-current={last ? "page" : undefined} className="flex min-w-0 items-center gap-2">
                {index > 0 ? <span aria-hidden="true">›</span> : null}
                {crumb.href && !last ? (
                  <Link href={crumb.href} title={crumb.label} className="max-w-[16rem] truncate py-2 text-blue-900 underline">
                    {crumb.label}
                  </Link>
                ) : (
                  <span title={crumb.label} className="max-w-[16rem] truncate py-2 font-semibold text-slate-900">
                    {crumb.label}
                  </span>
                )}
              </li>
            );
          })}
        </ol>
        {short?.href ? (
          <div className="md:hidden">
            <Link
              href={short.href}
              title={short.label}
              aria-label={`Volver a ${short.label}`}
              className="flex min-h-11 max-w-full items-center gap-1 text-blue-900 underline"
            >
              <span aria-hidden="true">‹</span>
              <span className="truncate">{short.label}</span>
            </Link>
          </div>
        ) : null}
      </div>
    </nav>
  );
}
