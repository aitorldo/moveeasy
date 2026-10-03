import type { Metadata } from "next";
import "./globals.css";

import { AppShell } from "@/components/app-shell";
import { AppProvider } from "@/features/auth/session-context";

export const metadata: Metadata = {
  title: { default: "MoveEasy", template: "%s · MoveEasy" },
  description: "Planificador inteligente de mudanzas",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body className="min-h-screen bg-slate-50 text-slate-900">
        <AppProvider>
          <AppShell>{children}</AppShell>
        </AppProvider>
      </body>
    </html>
  );
}
