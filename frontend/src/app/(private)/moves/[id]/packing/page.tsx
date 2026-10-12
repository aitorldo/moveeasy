import type { Metadata } from "next";

import { PackingPlanPage } from "@/features/moves/packing-plan-page";

export const metadata: Metadata = { title: "Cajas y materiales" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PackingPlanPage moveId={id} />;
}
