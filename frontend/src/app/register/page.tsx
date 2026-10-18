import type { Metadata } from "next";

import { AccessLayout } from "@/features/auth/access-layout";
import { RedirectIfAuthenticated } from "@/features/auth/redirect-if-authenticated";
import { RegisterScreen } from "@/features/auth/register-screen";

export const metadata: Metadata = { title: "Crear cuenta" };

export default function RegisterPage() {
  return (
    <AccessLayout title="Crear cuenta">
      <RedirectIfAuthenticated />
      <RegisterScreen />
    </AccessLayout>
  );
}
