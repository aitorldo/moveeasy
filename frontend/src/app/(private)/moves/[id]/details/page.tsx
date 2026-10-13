import type { Metadata } from "next";

import { DetailsPage } from "@/features/profile/details-page";

export const metadata: Metadata = { title: "Datos de la mudanza" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <DetailsPage moveId={id} />;
}
