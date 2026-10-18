"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useMemo,
  useState,
  type ComponentProps,
  type ReactNode,
} from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";

interface GuardValue {
  /** Marca (o desmarca) una fuente de cambios sin guardar. */
  setDirty: (source: string, dirty: boolean) => void;
  /** Ejecuta `action` ya, o tras confirmar si hay cambios sin guardar. */
  confirmLeave: (action: () => void) => void;
  dirty: boolean;
}

const GuardContext = createContext<GuardValue | null>(null);

/**
 * Aviso al salir con cambios sin guardar (spec 06 §9). Cubre recargar y cerrar la pestaña
 * (`beforeunload`) y la navegación DENTRO de la app (`GuardedLink`, cierre de sesión). El botón
 * Atrás/Adelante del navegador no se puede interceptar en el App Router: queda sin proteger.
 */
export function NavigationGuardProvider({ children }: { children: ReactNode }) {
  const [sources, setSources] = useState<ReadonlySet<string>>(new Set());
  const [waiting, setWaiting] = useState<(() => void) | null>(null);
  const dirty = sources.size > 0;

  const setDirty = useCallback((source: string, isDirty: boolean) => {
    setSources((current) => {
      if (current.has(source) === isDirty) return current;
      const next = new Set(current);
      if (isDirty) next.add(source);
      else next.delete(source);
      return next;
    });
  }, []);

  const confirmLeave = useCallback(
    (action: () => void) => {
      if (dirty) setWaiting(() => action);
      else action();
    },
    [dirty],
  );

  useEffect(() => {
    if (!dirty) return;
    function onBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = ""; // el navegador muestra su propio aviso
    }
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  const value = useMemo(() => ({ setDirty, confirmLeave, dirty }), [setDirty, confirmLeave, dirty]);
  return (
    <GuardContext value={value}>
      {children}
      {waiting ? (
        <ConfirmDialog
          title="Tienes cambios sin guardar"
          icon="alert"
          iconTone="warn"
          confirmLabel="Salir sin guardar"
          pending={false}
          onCancel={() => setWaiting(null)}
          onConfirm={() => {
            const action = waiting;
            setWaiting(null);
            action();
          }}
        >
          <p>
            Has analizado fotos y la propuesta aún no está guardada en la habitación. Si sales, seguirá en esta
            sesión y, si recargas la página, podrás recuperarla en esta pestaña; si cierras sesión se perderá. El
            análisis ya ha consumido cuota.
          </p>
        </ConfirmDialog>
      ) : null}
    </GuardContext>
  );
}

const NO_GUARD: GuardValue = { setDirty: () => undefined, confirmLeave: (a) => a(), dirty: false };

export function useNavigationGuard(): GuardValue {
  return useContext(GuardContext) ?? NO_GUARD;
}

/** Registra «hay cambios sin guardar» mientras `dirty` sea verdadero. */
export function useUnsavedGuard(dirty: boolean): void {
  const { setDirty } = useNavigationGuard();
  const source = useId();
  useEffect(() => {
    setDirty(source, dirty);
    return () => setDirty(source, false);
  }, [dirty, setDirty, source]);
}

/** Enlace interno que pide confirmación si hay cambios sin guardar. */
export function GuardedLink({ href, onClick, ...props }: ComponentProps<typeof Link>) {
  const { dirty, confirmLeave } = useNavigationGuard();
  const router = useRouter();
  const target = typeof href === "string" ? href : (href.pathname ?? "/");
  return (
    <Link
      href={href}
      onClick={(event) => {
        onClick?.(event);
        if (event.defaultPrevented || !dirty) return;
        // Un clic con modificador (nueva pestaña o ventana) no abandona esta pantalla
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        confirmLeave(() => router.push(target));
      }}
      {...props}
    />
  );
}
