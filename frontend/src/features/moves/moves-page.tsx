"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Field, SubmitButton } from "@/components/form";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { LiveStatus } from "@/components/live-status";
import { Icon } from "@/components/ui/icons";
import { useApp } from "@/features/auth/session-context";
import { useOptionalNavigationData } from "@/features/navigation/navigation-data-context";
import { useResource } from "@/features/common/use-resource";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import type { Move } from "@/lib/api/types";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import { dateOrNull, formatMoveDate, NAME_MESSAGES, validateName } from "@/lib/inventory/text";
import { NameDialog } from "./name-dialog";

// Presentación de «Nueva mudanza» y de la lista (spec 14f) sin tocar los componentes compartidos: campos y botón de 48 px
const FORM_STYLE =
  "flex flex-col gap-4 rounded-[18px] border border-blue-200 bg-blue-100 p-5 sm:flex-row sm:items-center sm:gap-6 lg:px-6 [&_input]:min-h-12 [&_input]:rounded-xl [&_[aria-live=assertive]]:min-h-0 [&_button[type=submit]]:min-h-12 [&_button[type=submit]]:rounded-xl [&_button[type=submit]]:px-6 [&_button[type=submit]]:font-bold";
const ROW_BUTTON = "inline-flex min-h-11 items-center rounded-xl border px-4 py-1 text-sm font-semibold";

const errorText = (e: unknown) => (e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);

/** Lista de mudanzas: crear, renombrar y borrar (spec 06 §9). Los nombres se muestran como texto. */
export function MovesPage() {
  const { api } = useApp();
  const router = useRouter();
  const moves = useResource((signal) => api.listMoves(signal), "moves");
  const activeId = useOptionalNavigationData()?.active?.id ?? null;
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
      <h1 className="text-[1.75rem] font-extrabold leading-tight text-blue-950 lg:text-3xl">Mis mudanzas</h1>
      <LiveStatus message={status} />

      <form onSubmit={onCreate} noValidate aria-label="Crear una mudanza" className={FORM_STYLE}>
        <div aria-hidden="true" className="boxes-art hidden h-[111px] w-[130px] shrink-0 sm:block" />
        <div className="min-w-0 flex-1 space-y-3">
          <h2 className="text-lg font-extrabold text-blue-950">Nueva mudanza</h2>
          <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_auto]">
            <div className="sm:col-span-2 lg:col-span-1">
              <Field label="Nombre" name="name" data-help-id="move_name" inputRef={nameInput} maxLength={200} />
            </div>
            <div className="relative [&_input]:pl-10">
              <Field label="Fecha (opcional)" name="move_date" data-help-id="move_date" type="date" inputRef={dateInput} />
              <Icon name="calendar" className="pointer-events-none absolute bottom-3.5 left-3 h-5 w-5 text-slate-600" />
            </div>
            <SubmitButton pending={creating}>
              {creating ? (
                "Creando…"
              ) : (
                <span className="inline-flex items-center gap-2">
                  <Icon name="plus" className="h-5 w-5" />
                  Crear mudanza
                </span>
              )}
            </SubmitButton>
          </div>
          <Alert>{createError}</Alert>
        </div>
      </form>

      <section aria-labelledby="lista-titulo" className="space-y-3">
        <h2 id="lista-titulo" className="text-xl font-extrabold text-blue-950">
          Tus mudanzas
        </h2>
        {moves.loading && !list ? (
          <p role="status" className="rounded-2xl border border-slate-200 bg-white p-5 text-slate-700">
            Cargando tus mudanzas…
          </p>
        ) : moves.error && !list ? (
          <div className="space-y-3 rounded-2xl border border-danger bg-danger-soft p-5">
            <Alert>{moves.error.userMessage}</Alert>
            <button type="button" onClick={moves.reload} className="inline-flex min-h-11 items-center rounded-xl border border-slate-600 bg-white px-5 font-semibold text-slate-900 hover:bg-slate-100">
              Reintentar
            </button>
          </div>
        ) : list && list.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-[18px] border border-slate-200 bg-white p-6 text-center">
            <div aria-hidden="true" className="empty-art h-[108px] w-[166px]" />
            <p>Aún no tienes ninguna mudanza. Crea la primera con el formulario de arriba.</p>
          </div>
        ) : (
          <ul className="space-y-3">
            {list?.map((move) => {
              const date = formatMoveDate(move.move_date);
              return (
                <li
                  key={move.id}
                  className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-sm"
                >
                  <span aria-hidden="true" className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-blue-100 text-blue-800">
                    <Icon name="house-pin" className="h-6 w-6" />
                  </span>
                  <div className="min-w-0 flex-1 basis-40">
                    <div className="flex min-w-0 flex-wrap items-center gap-x-2.5">
                      <Link
                        href={`/moves/${move.id}`}
                        title={move.name}
                        className="inline-flex min-h-11 min-w-0 max-w-full items-center text-[1.0625rem] font-semibold text-blue-950 hover:underline"
                      >
                        <span className="truncate">{move.name}</span>
                      </Link>
                      {move.id === activeId ? (
                        <span className="inline-flex rounded-full bg-ok-soft px-2.5 py-0.5 text-xs font-bold text-ok">Mudanza activa</span>
                      ) : null}
                    </div>
                    <p className="flex items-center gap-1.5 text-[0.84rem] text-slate-600">
                      <Icon name="calendar" className="h-4 w-4 shrink-0" />
                      <span>{date ? `Fecha: ${date}` : "Sin fecha"}</span>
                    </p>
                  </div>
                  <div className="grid w-full grid-cols-2 gap-2.5 sm:ml-auto sm:flex sm:w-auto">
                    <Link
                      href={`/moves/${move.id}`}
                      aria-label={`Abrir ${move.name}`}
                      className={`${ROW_BUTTON} col-span-2 justify-center gap-2 border-blue-800 bg-blue-800 px-5 font-bold text-white hover:bg-blue-900`}
                    >
                      Abrir
                      <Icon name="arrow-right" className="h-4 w-4" />
                    </Link>
                    <button
                      type="button"
                      onClick={() => setRenaming(move)}
                      aria-label={`Renombrar la mudanza ${move.name}`}
                      className={`${ROW_BUTTON} justify-center gap-2 border-slate-300 text-blue-950 hover:bg-slate-100`}
                    >
                      <Icon name="pencil" className="h-4 w-4" />
                      Renombrar
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setDeleteError(null);
                        setDeleting(move);
                      }}
                      aria-label={`Borrar la mudanza ${move.name}`}
                      className={`${ROW_BUTTON} justify-center gap-2 border-danger text-danger hover:bg-danger-soft`}
                    >
                      <Icon name="trash" className="h-4 w-4" />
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
