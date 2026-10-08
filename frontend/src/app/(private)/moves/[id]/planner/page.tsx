import type { Metadata } from "next";

import { PlannerPage } from "@/features/planner/planner-page";

export const metadata: Metadata = { title: "Planificador de la mudanza" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PlannerPage moveId={id} />;
}
