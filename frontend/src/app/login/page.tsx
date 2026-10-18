import type { Metadata } from "next";

import { AccessLayout } from "@/features/auth/access-layout";
import { LoginForm } from "@/features/auth/login-form";
import { RedirectIfAuthenticated } from "@/features/auth/redirect-if-authenticated";

export const metadata: Metadata = { title: "Iniciar sesión" };

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ next?: string | string[] }> }) {
  const { next } = await searchParams;
  const target = typeof next === "string" ? next : null; // un `next` repetido o raro se ignora
  return (
    <AccessLayout title="Iniciar sesión">
      <RedirectIfAuthenticated next={target} />
      <LoginForm next={target} />
    </AccessLayout>
  );
}
