import { CenteredState, STATE_PRIMARY_LINK } from "@/components/state-blocks";
import { Icon } from "@/components/ui/icons";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";

/**
 * Mudanza inexistente, borrada en otra pestaña o ajena (spec 12, R5.9, AC-06, CL9). La API responde
 * 404 en los tres casos, así que la pantalla no distingue ni revela cuál es. No redirige: el
 * usuario elige otra mudanza desde la lista o el selector de la cabecera.
 */
export function MoveNotFound() {
  return (
    <CenteredState
      role="status"
      icon="home"
      title="Mudanza no encontrada"
      actions={
        <Link href="/moves" className={STATE_PRIMARY_LINK}>
          Ver mis mudanzas
          <Icon name="arrow-right" className="h-5 w-5" />
        </Link>
      }
    >
      <p>Esta mudanza no existe o ya no está disponible.</p>
    </CenteredState>
  );
}
