import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AnalyzePage } from "@/features/analysis/analyze-page";

export const metadata: Metadata = { title: "Analizar habitación" };

/**
 * Herramienta de calibración (spec 12, D6): solo existe con `NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true`
 * en el BUILD. Sin él se redirige en el servidor a /moves (AC-02). El análisis de usuario ocurre
 * dentro de una habitación; no hay enlace a esta pantalla en ningún menú.
 */
export default function Page() {
  if (process.env.NEXT_PUBLIC_ENABLE_DIAGNOSTICS !== "true") redirect("/moves");
  return <AnalyzePage />;
}
