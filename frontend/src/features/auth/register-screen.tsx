"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { fetchPublicConfig, type PublicConfig } from "@/lib/api/auth";
import { RegisterForm } from "./register-form";

type State = { kind: "loading" } | { kind: "error" } | { kind: "ready"; config: PublicConfig };

/**
 * Pantalla de registro (spec 03c §9, D7): el modo y la site key se piden al backend en EJECUCIÓN.
 * Fail-closed: si la consulta falla o la respuesta no se entiende, no se muestra el formulario.
 */
export function RegisterScreen() {
  const [state, setState] = useState<State>({ kind: "loading" });

  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchPublicConfig().then(
      (config) => !cancelled && setState({ kind: "ready", config }),
      () => !cancelled && setState({ kind: "error" }),
    );
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  function retry() {
    setState({ kind: "loading" });
    setAttempt((n) => n + 1);
  }

  if (state.kind === "loading") {
    return (
      <p role="status" className="text-sm text-slate-800">
        Comprobando si el registro está disponible…
      </p>
    );
  }
  if (state.kind === "error") {
    return (
      <div role="alert" className="space-y-3">
        <p className="text-sm font-medium text-red-800">
          No hemos podido comprobar si el registro está disponible. Revisa tu conexión e inténtalo de nuevo.
        </p>
        <button
          type="button"
          onClick={retry}
          className="rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900"
        >
          Reintentar
        </button>
      </div>
    );
  }
  const { registration } = state.config;
  if (!registration.open) return <ClosedNotice />;
  return (
    <RegisterForm
      captchaSiteKey={registration.captcha?.siteKey ?? null}
      onClosed={() => setState({ kind: "ready", config: { registration: { open: false, captcha: null } } })}
    />
  );
}

function ClosedNotice() {
  return (
    <div className="space-y-3" role="status">
      <p className="font-medium text-slate-900">El registro está cerrado por ahora.</p>
      <p className="text-sm text-slate-800">
        Las cuentas nuevas las crea el administrador. Si ya tienes una, puedes entrar con ella.
      </p>
      <Link href="/login" className="inline-block font-medium text-blue-800 underline">
        Iniciar sesión
      </Link>
    </div>
  );
}
