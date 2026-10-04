"use client";

import Link from "next/link";

import { ProfileGate } from "./profile-gate";
import { QuotaPanel } from "./quota-panel";

const SECTIONS = [
  { href: "/moves", title: "Mis mudanzas", text: "Organiza habitaciones y objetos y calcula las cajas." },
  { href: "/analyze", title: "Analizar habitación", text: "Sube una foto y obtén los objetos y el volumen." },
  { href: "/packing", title: "Cajas y materiales", text: "Calcula cuántas cajas y materiales necesitas." },
  { href: "/account", title: "Cuenta", text: "Tu perfil, tu cuota y el cierre de sesión." },
];

export function HomePage() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Inicio</h1>
      <ProfileGate>
        {(profile) => (
          <>
            <p>
              Has iniciado sesión como <strong>{profile.email}</strong>.
            </p>
            <QuotaPanel quota={profile.analysis_quota} />
          </>
        )}
      </ProfileGate>
      <ul className="grid gap-3 sm:grid-cols-2">
        {SECTIONS.map((s) => (
          <li key={s.href} className="rounded border border-slate-300 bg-white p-4">
            <Link href={s.href} className="font-semibold text-blue-900 underline">
              {s.title}
            </Link>
            <p className="mt-1 text-sm text-slate-700">{s.text}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
