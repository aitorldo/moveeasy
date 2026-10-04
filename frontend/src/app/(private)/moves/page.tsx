import type { Metadata } from "next";

import { MovesPage } from "@/features/moves/moves-page";

export const metadata: Metadata = { title: "Mis mudanzas" };

export default function Page() {
  return <MovesPage />;
}
