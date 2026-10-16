import type { Metadata } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

import { AppShell } from "@/components/app-shell";
import { AssistantProvider } from "@/features/assistant/assistant-context";
import { AssistantWidget } from "@/features/assistant/assistant-widget";
import { AppProvider } from "@/features/auth/session-context";
import { NavigationGuardProvider } from "@/features/navigation/navigation-guard";
import { ProposalProvider } from "@/features/proposals/proposal-context";

// Se descarga en el build y se sirve desde el propio dominio (font-src 'self'); sin <link> a Google
const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600", "700", "800"],
  display: "swap",
  variable: "--font-jakarta",
});

// El nonce de la CSP es por petición: las páginas se renderizan en cada petición (spec 04, RN-10)
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: { default: "MoveEasy", template: "%s · MoveEasy" },
  description: "Planificador inteligente de mudanzas",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={jakarta.variable}>
      <body className="min-h-screen bg-slate-50 text-slate-900">
        <AppProvider>
          <NavigationGuardProvider>
            <ProposalProvider>
              <AssistantProvider>
                <AppShell>{children}</AppShell>
                <AssistantWidget />
              </AssistantProvider>
            </ProposalProvider>
          </NavigationGuardProvider>
        </AppProvider>
      </body>
    </html>
  );
}
