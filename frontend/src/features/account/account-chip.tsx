"use client";

import { Icon } from "@/components/ui/icons";
import { useProfile } from "@/features/account/profile-context";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";

/**
 * Chip de cuenta de escritorio (spec 14d §2.1): inicial en círculo, correo y chevron, enlazando a
 * `/account`. Solo ≥ 1024 px (en móvil la cuenta se alcanza desde el avatar de la cabecera). Sin
 * perfil cargado no se pinta; sin campana, nombre ni foto: la app no los tiene.
 */
export function AccountChip() {
  const { profile } = useProfile();
  if (!profile) return null;
  // Se ancla al contenedor del shell (no al <main>): con migas va en su misma fila y sin ellas, a la altura del título
  return (
    <div className="pointer-events-none absolute right-9 top-6 z-10 hidden in-data-[has-crumbs]:top-0 lg:block">
      <Link
        href="/account"
        aria-label={`Cuenta: ${profile.email}`}
        className="pointer-events-auto inline-flex min-h-11 items-center gap-2.5 rounded-full pr-2 text-sm font-semibold text-slate-900 hover:bg-slate-100"
      >
        <span aria-hidden="true" className="flex h-10 w-10 items-center justify-center rounded-full bg-blue-950 font-extrabold text-white">
          {profile.email.charAt(0).toUpperCase()}
        </span>
        <span aria-hidden="true" className="max-w-[16rem] truncate">{profile.email}</span>
        <Icon name="chevron-down" className="h-4 w-4" />
      </Link>
    </div>
  );
}
