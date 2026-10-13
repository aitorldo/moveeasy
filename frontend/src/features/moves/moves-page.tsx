"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { LiveStatus } from "@/components/live-status";
import { useApp } from "@/features/auth/session-context";
import { useResource } from "@/features/common/use-resource";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import type { Move } from "@/lib/api/types";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import { dateOrNull, formatMoveDate, NAME_MESSAGES, validateName } from "@/lib/inventory/text";
import { NameDialog } from "./name-dialog";

const errorText = (e: unknown) => (e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);

/** Lista de mudanzas: crear, renombrar y borrar (spec 06 §9). Los nombres se muestran como texto. */
export function MovesPage() {
  const { api } = useApp();
  const router = useRouter();
  const moves = useResource((signal) => api.listMoves(signal), "moves");
  const [status, setStatus] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<Move | null>(null);
  const [deleting, setDeleting] = useState<Move | null>(null);
  const [deletePending, setDeletePending] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const submitting = useRef(false);
  const nameInput = useRef<HTMLInputElement>(null);
  const dateInput = useRef<HTMLInputElement>(null);

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const name = nameInput.current?.value ?? "";
    const problem = validateName(name);
    if (problem) {
      setCreateError(NAME_MESSAGES[problem]);
      nameInput.current?.focus();
      return;
    }
    submitting.current = true;
    setCreating(true);
    setCreateError(null);
    try {
      const created = await api.createMove({ name: name.trim(), move_date: dateOrNull(dateInput.current?.value ?? "") });
      setStatus(`Mudanza «${created.name}» creada.`);
      if (nameInput.current) nameInput.current.value = "";
      if (dateInput.current) dateInput.current.value = "";
      moves.reload();
      notifyMovesChanged();
      router.push(`/moves/${encodeURIComponent(created.id)}/details`); // R5.7 (spec 13): primero los datos de la mudanza
    } catch (e) {
      setCreateError(errorText(e));
    } finally {
      submitting.current = false;
      setCreating(false);
    }
  }

  async function onDelete() {
    if (!deleting || deletePending) return;
    setDeletePending(true);
    setDeleteError(null);
    try {
      await api.deleteMove(deleting.id);
    } catch (e) {
      // Ya borrada en otra pestaña: el resultado es el que se pedía
      if (!(e instanceof ApiError && e.code === "NOT_FOUND")) {
        setDeleteError(errorText(e));
        setDeletePending(false);
        return;
      }
    }
    setStatus(`Mudanza «${deleting.name}» borrada.`);
    setDeleting(null);
    setDeletePending(false);
    moves.reload();
    notifyMovesChanged();
  }

  const list = moves.data;
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Mis mudanzas</h1>
      <LiveStatus message={status} />

      <form
        onSubmit={onCreate}
        noValidate
        aria-label="Crear una mudanza"
        className="space-y-3 rounded border border-slate-300 bg-white p-4"
      >
        <h2 className="font-semibold">Nueva mudanza</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Nombre" name="name" data-help-id="move_name" inputRef={nameInput} maxLength={200} />
          <Field label="Fecha (opcional)" name="move_date" data-help-id="move_date" type="date" inputRef={dateInput} />
        </div>
        <Alert>{createError}</Alert>
        <SubmitButton pending={creating}>{creating ? "Creando…" : "Crear mudanza"}</SubmitButton>
      </form>

      <section aria-labelledby="lista-titulo" className="space-y-3">
        <h2 id="lista-titulo" className="text-xl font-bold">
          Tus mudanzas
        </h2>
        {moves.loading && !list ? (
          <p role="status" className="text-slate-700">
            Cargando tus mudanzas…
          </p>
        ) : moves.error && !list ? (
          <div className="space-y-2">
            <Alert>{moves.error.userMessage}</Alert>
            <button type="button" onClick={moves.reload} className="rounded border border-slate-600 px-3 py-1">
              Reintentar
            </button>
          </div>
        ) : list && list.length === 0 ? (
          <p>Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.</p>
        ) : (
          <ul className="space-y-2">
            {list?.map((move) => {
              const date = formatMoveDate(move.move_date);
              return (
                <li
                  key={move.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded border border-slate-300 bg-white p-3"
                >
                  <div>
                    <Link href={`/moves/${move.id}`} className="font-semibold text-blue-900 underline">
                      {move.name}
                    </Link>
                    <p className="text-sm text-slate-700">{date ? `Fecha: ${date}` : "Sin fecha"}</p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setRenaming(move)}
                      aria-label={`Renombrar la mudanza ${move.name}`}
                      className="rounded border border-slate-600 px-3 py-1 text-sm hover:bg-slate-100"
                    >
                      Renombrar
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setDeleteError(null);
                        setDeleting(move);
                      }}
                      aria-label={`Borrar la mudanza ${move.name}`}
                      className="rounded border border-red-800 px-3 py-1 text-sm text-red-900 hover:bg-red-50"
                    >
                      Borrar
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {renaming ? (
        <NameDialog
          title="Renombrar mudanza"
          helpId="move_name"
          label="Nombre"
          initial={renaming.name}
          submitLabel="Guardar"
          onClose={() => setRenaming(null)}
          onSubmit={async (name) => {
            await api.updateMove(renaming.id, { name });
            setStatus(`Mudanza renombrada a «${name}».`);
            setRenaming(null);
            moves.reload();
            notifyMovesChanged();
          }}
        />
      ) : null}

      {deleting ? (
        <ConfirmDialog
          title="Borrar mudanza"
          confirmLabel="Borrar mudanza"
          pending={deletePending}
          error={deleteError}
          onConfirm={() => void onDelete()}
          onCancel={() => setDeleting(null)}
        >
          <p>
            Se borrará la mudanza <strong>{deleting.name}</strong> con todas sus habitaciones y objetos. Esta acción
            no se puede deshacer.
          </p>
        </ConfirmDialog>
      ) : null}
    </div>
  );
}
