import type { Metadata } from "next";

import { RoomPage } from "@/features/rooms/room-page";

export const metadata: Metadata = { title: "Habitación" };

export default async function Page({ params }: { params: Promise<{ id: string; roomId: string }> }) {
  const { id, roomId } = await params;
  return <RoomPage moveId={id} roomId={roomId} />;
}
