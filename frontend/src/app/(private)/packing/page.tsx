import type { Metadata } from "next";

import { PackingRedirect } from "@/features/moves/packing-redirect";

export const metadata: Metadata = { title: "Cajas y materiales" };

/** Ruta antigua: redirige a Cajas y materiales de la última mudanza (spec 12, AC-01). */
export default function Page() {
  return <PackingRedirect />;
}
