import type { Metadata } from "next";

import { RedirectIfAuthenticated } from "@/features/auth/redirect-if-authenticated";
import { RegisterScreen } from "@/features/auth/register-screen";

export const metadata: Metadata = { title: "Crear cuenta" };

export default function RegisterPage() {
  return (
    <div className="mx-auto max-w-sm space-y-4">
      <h1 className="text-2xl font-bold">Crear cuenta</h1>
      <RedirectIfAuthenticated />
      <RegisterScreen />
    </div>
  );
}
