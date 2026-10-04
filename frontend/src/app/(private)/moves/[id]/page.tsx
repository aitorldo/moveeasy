import type { Metadata } from "next";

import { MoveDetailPage } from "@/features/moves/move-detail-page";

export const metadata: Metadata = { title: "Mudanza" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <MoveDetailPage moveId={id} />;
}
