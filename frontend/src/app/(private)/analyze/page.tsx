import type { Metadata } from "next";

import { AnalyzePage } from "@/features/analysis/analyze-page";

export const metadata: Metadata = { title: "Analizar habitación" };

export default function Page() {
  return <AnalyzePage />;
}
