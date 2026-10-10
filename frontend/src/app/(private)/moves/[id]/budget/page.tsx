import type { Metadata } from "next";

import { BudgetPage } from "@/features/budget/budget-page";

export const metadata: Metadata = { title: "Presupuesto orientativo" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <BudgetPage moveId={id} />;
}
