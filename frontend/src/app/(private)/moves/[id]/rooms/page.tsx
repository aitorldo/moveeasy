import type { Metadata } from "next";

import { RoomsPage } from "@/features/moves/rooms-page";

export const metadata: Metadata = { title: "Habitaciones" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <RoomsPage moveId={id} />;
}
