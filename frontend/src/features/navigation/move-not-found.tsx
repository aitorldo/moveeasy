import { GuardedLink as Link } from "@/features/navigation/navigation-guard";

/**
 * Mudanza inexistente, borrada en otra pestaña o ajena (spec 12, R5.9, AC-06, CL9). La API responde
 * 404 en los tres casos, así que la pantalla no distingue ni revela cuál es. No redirige: el
 * usuario elige otra mudanza desde la lista o el selector de la cabecera.
 */
export function MoveNotFound() {
  return (
    <div role="status" className="space-y-3">
      <h1 className="text-2xl font-bold">Mudanza no encontrada</h1>
      <p>Esta mudanza no existe o ya no está disponible.</p>
      <p>
        <Link href="/moves" className="font-medium text-blue-900 underline">
          Ver mis mudanzas
        </Link>
      </p>
    </div>
  );
}
