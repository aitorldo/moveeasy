"use client";

import Link from "next/link";
import { ACCESS_FORM_STYLE } from "./access-layout";
import { useRouter } from "next/navigation";
import { useId, useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { rawRegister } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { PASSWORD_MESSAGES, validateEmail, validatePassword } from "./password";
import { useSession } from "./session-context";
import { useCountdown } from "./use-countdown";
import { TurnstileWidget, type TurnstileHandle } from "./turnstile-widget";

/** `captchaSiteKey` null = sin captcha (solo dev, spec 03c §4.2). */
export function RegisterForm({ captchaSiteKey = null, onClosed }: { captchaSiteKey?: string | null; onClosed?: () => void }) {
  const router = useRouter();
  const { session } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const { remaining, start } = useCountdown();
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const widgetRef = useRef<TurnstileHandle>(null);
  const captchaHintId = useId();
  const needsCaptcha = captchaSiteKey !== null;

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || remaining > 0) return;
    if (needsCaptcha && captchaToken === null) {
      setError("Completa la verificación anti-robots antes de crear la cuenta.");
      widgetRef.current?.focus();
      return;
    }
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
      await rawRegister(email.trim(), password, undefined, needsCaptcha ? (captchaToken ?? undefined) : undefined);
    } catch (e) {
      const apiError = e instanceof ApiError ? e : null;
      if (apiError?.code === "REGISTRATION_CLOSED") {
        onClosed?.(); // el modo cambió mientras tanto: la pantalla pasa a "cerrado"
        submitting.current = false;
        setPending(false);
        return;
      }
      if (needsCaptcha) {
        // El token es de un solo uso: tras CUALQUIER error del servidor hay que pedir otro
        widgetRef.current?.reset();
        if (apiError?.code === "CAPTCHA_FAILED" || apiError?.code === "CAPTCHA_REQUIRED") widgetRef.current?.focus();
      }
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
    <form onSubmit={onSubmit} noValidate className={ACCESS_FORM_STYLE} aria-label="Crear cuenta">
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
      {needsCaptcha ? (
        <TurnstileWidget ref={widgetRef} siteKey={captchaSiteKey} onToken={setCaptchaToken} describedById={captchaHintId} />
      ) : null}
      <Alert>{error}</Alert>
      {needsCaptcha && captchaToken === null ? (
        <p id={captchaHintId} className="text-sm text-slate-800">
          El botón «Crear cuenta» se activa cuando completes la verificación anti-robots.
        </p>
      ) : null}
      <SubmitButton pending={pending} disabled={remaining > 0 || (needsCaptcha && captchaToken === null)}>
        {remaining > 0 ? `Espera ${remaining} s` : pending ? "Creando cuenta…" : "Crear cuenta"}
      </SubmitButton>
      {needsCaptcha ? (
        <p className="text-sm text-slate-700">
          Privacidad: para evitar registros automáticos usamos un servicio de terceros, Cloudflare Turnstile, que
          analiza tu navegador al crear la cuenta. Más información en la{" "}
          <a href="https://www.cloudflare.com/privacypolicy/" target="_blank" rel="noopener noreferrer" className="underline">
            política de privacidad de Cloudflare
          </a>
          .
        </p>
      ) : null}
      <p className="text-sm text-slate-800">
        ¿Ya tienes cuenta?{" "}
        <Link href="/login" className="font-medium text-blue-800 underline inline-flex min-h-11 items-center">
          Iniciar sesión
        </Link>
      </p>
    </form>
  );
}
