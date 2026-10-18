"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { DIALOG_BTN_SECONDARY, Modal } from "@/components/modal";
import { useApp, useSession } from "@/features/auth/session-context";
import { useCountdown } from "@/features/auth/use-countdown";
import { ApiError } from "@/lib/api/errors";
import { ProfileGate } from "./profile-gate";
import { QuotaPanel } from "./quota-panel";

function DeleteAccountDialog({ onClose }: { onClose: () => void }) {
  const { api } = useApp();
  const { session } = useSession();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const passwordRef = useRef<HTMLInputElement>(null);
  const { remaining, start } = useCountdown();

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || remaining > 0) return;
    const password = passwordRef.current?.value ?? "";
    if (password === "") {
      setError("Escribe tu contraseña para confirmar.");
      passwordRef.current?.focus();
      return;
    }
    submitting.current = true;
    setPending(true);
    setError(null);
    try {
      await api.deleteAccount(password);
      session.endSession(); // limpia esta pestaña y expulsa a las demás
      router.replace("/login");
    } catch (e) {
      const apiError = e instanceof ApiError ? e : null;
      setError(
        apiError?.status === 403
          ? "La contraseña no es correcta. No se ha borrado nada."
          : (apiError?.userMessage ?? "Algo ha ido mal. Inténtalo de nuevo en unos instantes."),
      );
      if (apiError?.status === 429) start(apiError.retryAfterSeconds ?? 30);
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }

  return (
    <Modal title="Borrar la cuenta" onClose={onClose} icon="alert" tone="danger">
      <p className="text-[14.5px] text-slate-600">
        Se eliminarán tu cuenta y tus datos. <strong className="text-blue-950">Esto no se puede deshacer.</strong> Confirma con tu contraseña.
      </p>
      <form onSubmit={onSubmit} noValidate className="space-y-4" aria-label="Confirmar borrado de la cuenta">
        <Field label="Contraseña" type="password" name="password" data-help-id="delete_account_password" autoComplete="current-password" inputRef={passwordRef} data-autofocus />
        <Alert>{error}</Alert>
        {/* Orden actual: la acción primero y «Cancelar» después (se mantiene); en móvil apiladas con la acción arriba */}
        <div className="flex gap-3 max-sm:flex-col [&>*]:max-sm:w-full">
          <SubmitButton pending={pending} disabled={remaining > 0} tone="danger">
            {remaining > 0 ? `Espera ${remaining} s` : "Borrar cuenta"}
          </SubmitButton>
          <button type="button" onClick={onClose} className={DIALOG_BTN_SECONDARY}>
            Cancelar
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function AccountPage() {
  const { session } = useSession();
  const [deleting, setDeleting] = useState(false);

  return (
    <div className="mx-auto max-w-[720px] space-y-6">
      <h1 className="text-2xl font-bold">Cuenta</h1>
      <ProfileGate>
        {(profile) => (
          <>
            <section aria-labelledby="perfil-titulo" className="space-y-1 rounded border border-slate-300 bg-white p-4">
              <h2 id="perfil-titulo" className="font-semibold">
                Perfil
              </h2>
              <p>
                Email: <strong>{profile.email}</strong>
              </p>
              <p className="text-sm text-slate-700">
                Miembro desde{" "}
                {new Intl.DateTimeFormat("es-ES", { dateStyle: "long" }).format(new Date(profile.created_at))}.
              </p>
            </section>
            <QuotaPanel quota={profile.analysis_quota} />
          </>
        )}
      </ProfileGate>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={() => void session.logout()}
          className="min-h-11 rounded-xl border border-control-border bg-white px-4 py-2 font-semibold text-blue-950 hover:bg-blue-100"
        >
          Cerrar sesión
        </button>
        <button
          type="button"
          onClick={() => setDeleting(true)}
          className="min-h-11 rounded-xl border border-danger bg-white px-4 py-2 font-semibold text-danger hover:bg-danger-soft"
        >
          Borrar mi cuenta
        </button>
      </div>
      {deleting ? <DeleteAccountDialog onClose={() => setDeleting(false)} /> : null}
    </div>
  );
}
