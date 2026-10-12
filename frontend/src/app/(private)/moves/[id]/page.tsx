import type { Metadata } from "next";

import { MoveEntry } from "@/features/moves/move-entry";

export const metadata: Metadata = { title: "Mudanza" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <MoveEntry moveId={id} />;
}
