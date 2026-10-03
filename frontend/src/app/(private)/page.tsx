import type { Metadata } from "next";

import { HomePage } from "@/features/account/home-page";

export const metadata: Metadata = { title: "Inicio" };

export default function Page() {
  return <HomePage />;
}
