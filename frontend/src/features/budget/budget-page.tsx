"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Alert } from "@/components/form";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { useApp } from "@/features/auth/session-context";
import { useCountdown } from "@/features/auth/use-countdown";
import { useResource } from "@/features/common/use-resource";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import type { Budget } from "@/lib/api/types";
import { BUDGET_MESSAGES, fromStored, toBody, DEFAULT_FORM } from "@/lib/budget/budget";
import { BudgetForm, type BudgetFormValue } from "./budget-form";
import { BudgetResults } from "./budget-results";
import { ProvidersMapCard } from "./providers-map-card";

type Problem = { code: string; message: string } | null;

function problemOf(error: unknown): Problem {
  if (error instanceof ApiError) return { code: error.code, message: error.userMessage };
  return { code: "UNKNOWN", message: GENERIC_MESSAGE };
}

/** Presupuesto orientativo de una mudanza (spec 11): formulario, cálculo bajo demanda y resultado. */
export function BudgetPage({ moveId }: { moveId: string }) {
  const { api } = useApp();
  const router = useRouter();
  const move = useResource((signal) => api.getMove(moveId, signal), `move:${moveId}`);
  const inputs = useResource((signal) => api.budgetInputs(moveId, signal), `budget-inputs:${moveId}`);
  const [budget, setBudget] = useState<Budget | null>(null);
  const [problem, setProblem] = useState<Problem>(null);
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const { remaining, start } = useCountdown();
  const busy = useRef(false);
  const autoDone = useRef(false);

  const gone = move.error?.code === "NOT_FOUND";
  useEffect(() => {
    if (gone) router.replace("/moves");
  }, [gone, router]);

  const calculate = useCallback(async () => {
    setPending(true);
    setProblem(null);
    setStatus(BUDGET_MESSAGES.calculating);
    try {
      setBudget(await api.budget(moveId));
      setStatus(BUDGET_MESSAGES.calculated);
    } catch (e) {
      setBudget(null);
      setStatus("");
      setProblem(problemOf(e));
      if (e instanceof ApiError && e.status === 429) start(e.retryAfterSeconds ?? 30);
    } finally {
      setPending(false);
    }
  }, [api, moveId, start]);

  // `useResource` conserva el dato anterior tras un 404: lo borrado ya no cuenta como guardado
  const missingInputs = inputs.error?.code === "BUDGET_INPUTS_NOT_FOUND";
  const stored = missingInputs ? null : inputs.data;

  // Con datos ya guardados se calcula al entrar (siempre desde el plan actual)
  const hasStored = stored !== null;
  useEffect(() => {
    if (hasStored && !autoDone.current) {
      autoDone.current = true;
      void calculate();
    }
  }, [hasStored, calculate]);

  async function onSubmit(value: BudgetFormValue) {
    if (busy.current || !value.origin || !value.destination) return;
    busy.current = true;
    setPending(true);
    setProblem(null);
    setStatus(BUDGET_MESSAGES.calculating);
    try {
      await api.saveBudgetInputs(moveId, toBody(value.form, value.origin.ine_code, value.destination.ine_code));
      inputs.reload();
      autoDone.current = true; // calculamos aquí mismo: que no se repita al recargar las entradas
      await calculate();
    } catch (e) {
      setBudget(null);
      setStatus("");
      setProblem(problemOf(e));
      if (e instanceof ApiError && e.status === 429) start(e.retryAfterSeconds ?? 30);
      setPending(false);
    } finally {
      busy.current = false;
    }
  }

  async function onDelete() {
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteBudgetInputs(moveId);
      setBudget(null);
      setProblem(null);
      setConfirmDelete(false);
      autoDone.current = false;
      inputs.reload();
      setStatus("Datos del presupuesto borrados.");
    } catch (e) {
      setDeleteError(problemOf(e)?.message ?? GENERIC_MESSAGE);
    } finally {
      setDeleting(false);
    }
  }

  const moveHref = `/moves/${encodeURIComponent(moveId)}`;
  if (gone) return <p role="status">Esta mudanza ya no existe. Volviendo a tus mudanzas…</p>;
  if ((move.loading && !move.data) || (inputs.loading && !inputs.data && !missingInputs)) {
    return (
      <p role="status" className="text-slate-700">
        {BUDGET_MESSAGES.loading}
      </p>
    );
  }
  if (move.error || (inputs.error && !missingInputs)) {
    const error = move.error ?? inputs.error;
    return (
      <div role="alert" className="space-y-3">
        <p className="font-medium text-red-800">{error?.userMessage}</p>
        <button type="button" onClick={() => { move.reload(); inputs.reload(); }} className="min-h-11 rounded bg-blue-800 px-4 py-2 font-medium text-white">
          Reintentar
        </button>
      </div>
    );
  }

  const initial: BudgetFormValue = {
    origin: stored?.origin ?? null,
    destination: stored?.destination ?? null,
    form: stored ? fromStored(stored) : DEFAULT_FORM,
  };
  const roomCount = move.data?.rooms.length ?? 0;
  return (
    <div className="space-y-6">
      <p>
        <Link href={moveHref} className="text-blue-900 underline">
          ← {move.data?.name ?? "Mi mudanza"}
        </Link>
      </p>
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">Presupuesto orientativo</h1>
        <p className="text-slate-800">
          Compara tres formas de hacer la mudanza con rangos de precio. Es una estimación, no una oferta.
        </p>
      </header>

      <BudgetForm key={stored?.updated_at ?? "nuevo"} initial={initial} pending={pending} waitSeconds={remaining} onSubmit={onSubmit} />

      <p aria-live="polite" className="min-h-6 text-sm text-slate-800">
        {status}
      </p>
      {problem ? (
        <div role="alert" className="space-y-2 rounded border border-red-300 bg-red-50 p-3">
          <p className="font-medium text-red-800">{problem.message}</p>
          {problem.code === "NO_INVENTORY" ? (
            <p>
              <Link href={moveHref} className="font-medium text-blue-900 underline">
                Añadir o analizar habitaciones
              </Link>
            </p>
          ) : null}
        </div>
      ) : (
        <Alert />
      )}

      {budget ? <BudgetResults budget={budget} moveHref={moveHref} roomCount={roomCount} /> : null}

      <ProvidersMapCard municipality={stored?.origin?.name} province={stored?.origin?.province_name} />

      {stored ? (
        <p>
          <button type="button" onClick={() => setConfirmDelete(true)} className="min-h-11 rounded border border-red-800 px-4 py-2 font-medium text-red-900 hover:bg-red-50">
            Borrar los datos del presupuesto
          </button>
        </p>
      ) : null}
      {confirmDelete ? (
        <ConfirmDialog
          title="Borrar los datos del presupuesto"
          confirmLabel="Borrar"
          pending={deleting}
          error={deleteError}
          onConfirm={() => void onDelete()}
          onCancel={() => setConfirmDelete(false)}
        >
          <p>Se borrarán los municipios, plantas y demás datos que indicaste. Tu inventario no cambia.</p>
        </ConfirmDialog>
      ) : null}
    </div>
  );
}
