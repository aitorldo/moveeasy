import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DiagnosticsPage } from "@/features/diagnostics/diagnostics-page";

export const metadata: Metadata = { title: "Diagnóstico" };

/** Solo existe si `NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true` en el BUILD: la imagen de pro no lo trae. */
export default function Page() {
  if (process.env.NEXT_PUBLIC_ENABLE_DIAGNOSTICS !== "true") notFound();
  return <DiagnosticsPage />;
}
