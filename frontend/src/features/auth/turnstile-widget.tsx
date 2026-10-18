"use client";

import { forwardRef, useEffect, useId, useImperativeHandle, useRef, useState } from "react";

import { loadTurnstile, REGISTER_ACTION, type TurnstileApi } from "@/lib/captcha/turnstile";

export interface TurnstileHandle {
  /** El token es de un solo uso: hay que pedir otro tras cualquier respuesta de error del servidor. */
  reset(): void;
  focus(): void;
}

type Status = "loading" | "ready" | "verified" | "expired" | "error" | "load-failed";

const STATUS_TEXT: Record<Status, string> = {
  loading: "Cargando la verificación…",
  ready: "Completa la verificación para poder crear la cuenta.",
  verified: "Verificación completada.",
  expired: "La verificación ha caducado. Complétala de nuevo.",
  error: "La verificación ha fallado. Reintenta o recarga la página.",
  "load-failed": "No se pudo cargar la verificación. Desactiva el bloqueador de contenido o reintenta.",
};

/**
 * Widget de Cloudflare Turnstile (spec 03c §9): región con nombre accesible, estados anunciados con
 * `aria-live="polite"`, reset tras error/expiración y retirada al desmontar.
 */
export const TurnstileWidget = forwardRef<
  TurnstileHandle,
  { siteKey: string; onToken: (token: string | null) => void; describedById?: string }
>(function TurnstileWidget({ siteKey, onToken, describedById }, ref) {
  const containerRef = useRef<HTMLDivElement>(null);
  const regionRef = useRef<HTMLDivElement>(null);
  const apiRef = useRef<TurnstileApi | null>(null);
  const widgetId = useRef<string | null>(null);
  const onTokenRef = useRef(onToken);
  const [status, setStatus] = useState<Status>("loading");
  const [attempt, setAttempt] = useState(0);
  const labelId = useId();

  useEffect(() => {
    onTokenRef.current = onToken;
  }, [onToken]);

  useImperativeHandle(ref, () => ({
    reset() {
      onTokenRef.current(null);
      if (apiRef.current && widgetId.current !== null) {
        setStatus("ready");
        apiRef.current.reset(widgetId.current);
      }
    },
    focus() {
      regionRef.current?.focus();
    },
  }));

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    onTokenRef.current(null);
    loadTurnstile()
      .then((api) => {
        const container = containerRef.current;
        if (cancelled || !container) return;
        apiRef.current = api;
        widgetId.current = api.render(container, {
          sitekey: siteKey,
          action: REGISTER_ACTION,
          language: "es",
          theme: "light",
          callback: (token) => {
            setStatus("verified");
            onTokenRef.current(token);
          },
          "expired-callback": () => {
            setStatus("expired");
            onTokenRef.current(null);
          },
          "timeout-callback": () => {
            setStatus("expired");
            onTokenRef.current(null);
          },
          "error-callback": () => {
            setStatus("error");
            onTokenRef.current(null);
          },
        });
        setStatus("ready");
      })
      .catch(() => {
        if (!cancelled) setStatus("load-failed");
      });
    return () => {
      cancelled = true;
      if (apiRef.current && widgetId.current !== null) {
        try {
          apiRef.current.remove(widgetId.current);
        } catch {
          // el widget ya no existía
        }
      }
      apiRef.current = null;
      widgetId.current = null;
    };
  }, [siteKey, attempt]);

  return (
    <div
      ref={regionRef}
      role="group"
      tabIndex={-1}
      aria-labelledby={labelId}
      aria-describedby={describedById}
      className="-mx-3 space-y-2 sm:mx-0 sm:rounded-xl sm:border sm:border-line sm:p-3" /* a 360 px el widget (300 px) necesita todo el ancho útil de la tarjeta */
    >
      <p id={labelId} className="text-sm font-medium text-slate-900">
        Verificación anti-robots
      </p>
      <div ref={containerRef} />
      <p aria-live="polite" className="text-sm text-slate-800">
        {STATUS_TEXT[status]}
      </p>
      {status === "load-failed" || status === "error" ? (
        <button
          type="button"
          onClick={() => setAttempt((n) => n + 1)}
          className="rounded border border-slate-600 px-3 py-1 text-sm font-medium text-slate-900"
        >
          Reintentar la verificación
        </button>
      ) : null}
    </div>
  );
});
