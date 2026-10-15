import type { Metadata } from "next";

import { LoginForm } from "@/features/auth/login-form";
import { RedirectIfAuthenticated } from "@/features/auth/redirect-if-authenticated";

export const metadata: Metadata = { title: "Iniciar sesión" };

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ next?: string | string[] }> }) {
  const { next } = await searchParams;
  const target = typeof next === "string" ? next : null; // un `next` repetido o raro se ignora
  return (
    <div className="flex w-full flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
      {/* Bienvenida: texto HTML real (no h1/h2, no va en la imagen), confinado a la zona del scrim */}
      <div className="text-white lg:max-w-[50%]">
        <p className="text-3xl font-extrabold leading-tight sm:text-4xl lg:text-5xl">
          <span className="block">Tu mudanza,</span>
          <span className="block text-blue-200">más fácil que nunca</span>
        </p>
        <p className="mt-4 hidden text-lg font-medium text-blue-100 sm:block">
          Con la ayuda de la IA, planifica, organiza y controla cada paso de tu mudanza.
        </p>
      </div>
      <div className="w-full max-w-[420px] self-center rounded-[18px] border border-line bg-white p-6 shadow-xl shadow-blue-950/20 sm:p-8 lg:self-auto">
        <h1 className="mb-4 text-[1.75rem] font-extrabold leading-tight">Iniciar sesión</h1>
        <RedirectIfAuthenticated next={target} />
        <LoginForm next={target} />
      </div>
    </div>
  );
}
