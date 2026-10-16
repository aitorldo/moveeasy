"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { ApiError } from "@/lib/api/errors";
import { validateEmail } from "./password";
import { safeNext } from "./safe-next";
import { useSession } from "./session-context";
import { useCountdown } from "./use-countdown";

// Presentación propia del login (spec 14a §5.4) sin tocar los componentes compartidos: campos y botón
// de ≥ 48 px con radio 12, foco con borde de marca y errores sobre fondo `danger-soft`.
const FORM_STYLE = [
  "space-y-4",
  "[&_input]:min-h-12 [&_input]:rounded-xl [&_input:focus-visible]:border-blue-800",
  "[&_button[type=submit]]:min-h-12 [&_button[type=submit]]:w-full [&_button[type=submit]]:rounded-xl [&_button[type=submit]]:font-bold",
  "[&_[role=alert]>p]:rounded-xl [&_[role=alert]>p]:bg-danger-soft [&_[role=alert]>p]:px-3 [&_[role=alert]>p]:py-2 [&_[role=alert]>p]:text-danger",
].join(" ");

export function LoginForm({ next }: { next?: string | null }) {
  const router = useRouter();
  const { session } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [emailError, setEmailError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false); // el estado llega tarde para un doble clic: se bloquea aquí
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const { remaining, start } = useCountdown();

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || remaining > 0) return;
    const email = emailRef.current?.value ?? "";
    const password = passwordRef.current?.value ?? "";
    const invalidEmail = validateEmail(email);
    setEmailError(invalidEmail);
    if (invalidEmail || password === "") {
      setError(invalidEmail ?? "Escribe tu contraseña.");
      (invalidEmail ? emailRef : passwordRef).current?.focus();
      return;
    }
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      await session.login(email.trim(), password);
      router.replace(safeNext(next));
    } catch (e) {
      const apiError = e instanceof ApiError ? e : null;
      setError(apiError?.userMessage ?? "Algo ha ido mal. Inténtalo de nuevo en unos instantes.");
      if (apiError?.status === 429) start(apiError.retryAfterSeconds ?? 30);
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className={FORM_STYLE} aria-label="Iniciar sesión">
      <Field label="Email" type="email" name="email" data-help-id="login_email" autoComplete="username" inputRef={emailRef} error={emailError} />
      <Field label="Contraseña" type="password" name="password" data-help-id="login_password" autoComplete="current-password" inputRef={passwordRef} />
      <Alert>{error}</Alert>
      <SubmitButton pending={pending} disabled={remaining > 0}>
        {remaining > 0 ? `Espera ${remaining} s` : pending ? "Entrando…" : "Entrar"}
      </SubmitButton>
      <p className="text-sm text-slate-800">
        ¿No tienes cuenta?{" "}
        <Link href="/register" className="inline-flex min-h-11 items-center font-semibold text-blue-900 underline underline-offset-2">
          Crear cuenta
        </Link>
      </p>
    </form>
  );
}
