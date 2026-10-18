import Link from "next/link";

import { CenteredState, STATE_PRIMARY_LINK } from "@/components/state-blocks";
import { Icon } from "@/components/ui/icons";

export default function NotFound() {
  return (
    <CenteredState
      icon="help"
      title="Página no encontrada"
      actions={
        <Link href="/" className={STATE_PRIMARY_LINK}>
          Volver al inicio
          <Icon name="arrow-right" className="h-5 w-5" />
        </Link>
      }
    />
  );
}
