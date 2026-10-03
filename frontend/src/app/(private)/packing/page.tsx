import type { Metadata } from "next";

import { PackingPage } from "@/features/packing/packing-page";

export const metadata: Metadata = { title: "Cajas y materiales" };

export default function Page() {
  return <PackingPage />;
}
