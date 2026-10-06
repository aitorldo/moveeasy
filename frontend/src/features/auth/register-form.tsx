"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { rawRegister } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { PASSWORD_MESSAGES, validateEmail, validatePassword } from "./password";
import { useSession } from "./session-context";
import { useCountdown } from "./use-countdown";

export function RegisterForm() {
  const router = useRouter();
  const { session } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const { remaining, start } = useCountdown();

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || remaining > 0) return;
    const email = emailRef.current?.value ?? "";
    const password = passwordRef.current?.value ?? "";
    const emailProblem = validateEmail(email);
    const passwordProblem = validatePassword(password);
    const errors = {
      email: emailProblem ?? undefined,
      password: passwordProblem ? PASSWORD_MESSAGES[passwordProblem] : undefined,
    };
    setFieldErrors(errors);
    if (errors.email || errors.password) {
      setError(errors.email ?? errors.password ?? null);
      (errors.email ? emailRef : passwordRef).current?.focus();
      return;
    }
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      await rawRegister(email.trim(), password);
    } catch (e) {
      const apiError = e instanceof ApiError ? e : null;
      // El servidor responde 422 igual para un email inválido y para una contraseña débil o
      // común (la lista de comunes es solo del servidor): el mensaje cubre ambos casos.
      setError(
        apiError?.code === "VALIDATION_ERROR"
          ? "Revisa el email y elige una contraseña menos común y sencilla: una contraseña común o demasiado sencilla no se admite."
          : (apiError?.userMessage ?? "Algo ha ido mal. Inténtalo de nuevo en unos instantes."),
      );
      if (apiError?.status === 429) start(apiError.retryAfterSeconds ?? 30);
      submitting.current = false;
      setPending(false);
      return;
    }
    try {
      await session.login(email.trim(), password);
      router.replace("/");
    } catch {
      setError("Cuenta creada, pero no hemos podido iniciar sesión. Inténtalo desde la pantalla de acceso.");
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4" aria-label="Crear cuenta">
      <Field label="Email" type="email" name="email" data-help-id="register_email" autoComplete="username" inputRef={emailRef} error={fieldErrors.email} />
      <Field
        label="Contraseña"
        type="password"
        name="password"
        data-help-id="register_password"
        autoComplete="new-password"
        inputRef={passwordRef}
        hint="Entre 12 y 128 caracteres. No hace falta mezclar tipos de caracteres, pero evita contraseñas comunes."
        error={fieldErrors.password}
      />
      <Alert>{error}</Alert>
      <SubmitButton pending={pending} disabled={remaining > 0}>
        {remaining > 0 ? `Espera ${remaining} s` : pending ? "Creando cuenta…" : "Crear cuenta"}
      </SubmitButton>
      <p className="text-sm text-slate-800">
        ¿Ya tienes cuenta?{" "}
        <Link href="/login" className="font-medium text-blue-800 underline">
          Iniciar sesión
        </Link>
      </p>
    </form>
  );
}
