"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Alert } from "@/components/form";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { useApp } from "@/features/auth/session-context";
import { useCountdown } from "@/features/auth/use-countdown";
import { useResource } from "@/features/common/use-resource";
import { useMoveFlow } from "@/features/navigation/move-flow-provider";
import { MoveNotFound } from "@/features/navigation/move-not-found";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { Icon } from "@/components/ui/icons";
import { DecorativeImage } from "@/components/ui/decorative-image";
import { ProfileSummaryCard } from "@/features/profile/profile-summary";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import type { Budget, ScenarioId } from "@/lib/api/types";
import { BUDGET_MESSAGES, fromStored, toBodyFromProfile, DEFAULT_FORM, type FormState } from "@/lib/budget/budget";
import { detailsPath } from "@/lib/navigation/steps";
import { hasPlaces, placeSummary, scenarioName } from "@/lib/profile/profile";
import { BudgetForm } from "./budget-form";
import { BudgetResults } from "./budget-results";
import { ProvidersMapCard } from "./providers-map-card";

type Problem = { code: string; message: string } | null;

function problemOf(error: unknown): Problem {
  if (error instanceof ApiError) return { code: error.code, message: error.userMessage };
  return { code: "UNKNOWN", message: GENERIC_MESSAGE };
}

/** Plegar o desplegar los datos de entrada (origen, destino y formulario) cuando ya están informados. */
function ToggleDataButton({ expanded, onClick }: { expanded: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-expanded={expanded}
      aria-controls="datos-presupuesto"
      onClick={onClick}
      className="inline-flex min-h-11 items-center gap-1.5 rounded-lg px-2 font-semibold text-blue-900 hover:underline"
    >
      <Icon name="chevron-down" className={`h-4 w-4 ${expanded ? "rotate-180" : ""}`} />
      {expanded ? "Ocultar datos" : "Mostrar datos"}
    </button>
  );
}

/** Presupuesto orientativo de una mudanza (spec 11): formulario, cálculo bajo demanda y resultado. */
export function BudgetPage({ moveId }: { moveId: string }) {
  const { api } = useApp();
  const move = useResource((signal) => api.getMove(moveId, signal), `move:${moveId}`);
  const inputs = useResource((signal) => api.budgetInputs(moveId, signal), `budget-inputs:${moveId}`);
  const flow = useMoveFlow();
  const profile = flow.profile;
  const [choosing, setChoosing] = useState(false);
  const [budget, setBudget] = useState<Budget | null>(null);
  const [problem, setProblem] = useState<Problem>(null);
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState("");
  // Datos de entrada plegables una vez informados (a petición del autor): `null` = valor por defecto (plegado si ya hay escenario elegido)
  const [collapsedPref, setCollapsedPref] = useState<boolean | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const { remaining, start } = useCountdown();
  const busy = useRef(false);
  const autoDone = useRef(false);

  const gone = move.error?.code === "NOT_FOUND";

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
  const hasStored = stored !== null && profile !== null && hasPlaces(profile);
  useEffect(() => {
    if (hasStored && !autoDone.current) {
      autoDone.current = true;
      void calculate();
    }
  }, [hasStored, calculate]);

  async function onSubmit(form: FormState) {
    const body = profile ? toBodyFromProfile(form, profile) : null;
    if (busy.current || body === null) return;
    busy.current = true;
    setPending(true);
    setProblem(null);
    setStatus(BUDGET_MESSAGES.calculating);
    try {
      await api.saveBudgetInputs(moveId, body);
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

  /** Elegir o quitar el escenario (spec 13 §7.2): solo guarda la elección; no recalcula ni cambia importes. */
  async function onChoose(scenario: ScenarioId | null) {
    setChoosing(true);
    setProblem(null);
    try {
      flow.setProfile(await api.patchMoveProfile(moveId, { chosen_scenario: scenario }));
      if (scenario) setCollapsedPref(true); // ya elegido: los datos de entrada dejan de ocupar la pantalla
      setStatus(scenario ? `${BUDGET_MESSAGES.scenarioChosen} ${scenarioName(scenario)}.` : BUDGET_MESSAGES.scenarioRemoved);
    } catch (e) {
      setStatus("");
      setProblem(problemOf(e));
    } finally {
      setChoosing(false);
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

  const moveHref = `/moves/${encodeURIComponent(moveId)}/rooms`;
  if (gone) return <MoveNotFound />;
  if ((move.loading && !move.data) || (inputs.loading && !inputs.data && !missingInputs) || (profile === null && flow.profileStatus === "loading")) {
    return (
      <p role="status" className="text-slate-600">
        {BUDGET_MESSAGES.loading}
      </p>
    );
  }
  if (move.error || (inputs.error && !missingInputs) || profile === null) {
    const error = move.error ?? inputs.error;
    return (
      <div role="alert" className="space-y-3">
        <p className="font-medium text-danger">{error?.userMessage ?? "No se han podido cargar los datos de la mudanza. Comprueba tu conexión."}</p>
        <button type="button" onClick={() => { move.reload(); inputs.reload(); flow.reloadProfile(); }} className="min-h-11 rounded-xl bg-blue-800 px-4 py-2 font-semibold text-white">
          Reintentar
        </button>
      </div>
    );
  }

  const initial: FormState = stored ? fromStored(stored) : DEFAULT_FORM;
  const placesReady = hasPlaces(profile);
  const isCollapsed = collapsedPref ?? (hasStored && profile.chosen_scenario !== null);
  const roomCount = move.data?.rooms.length ?? 0;
  const dataCards = (
    <>
      <ProfileSummaryCard moveId={moveId} profile={profile} step="budget" show="budget" />

      {placesReady ? (
        <BudgetForm
          key={stored?.updated_at ?? "nuevo"}
          initial={initial}
          pending={pending}
          waitSeconds={remaining}
          onSubmit={onSubmit}
          extraActions={
            stored ? (
              <button
                type="button"
                onClick={() => setConfirmDelete(true)}
                className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-danger bg-white px-4 py-2 font-semibold text-danger hover:bg-danger-soft"
              >
                <Icon name="trash" className="h-5 w-5 shrink-0" />
                Borrar los datos del presupuesto
              </button>
            ) : null
          }
        />
      ) : (
        <section aria-labelledby="sin-datos-titulo" className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-[18px] border border-warn bg-warn-soft p-5">
          <DecorativeImage name="empty-state" width={160} height={128} className="h-32 w-40 shrink-0 object-contain" />
          <div className="space-y-2">
            <h2 id="sin-datos-titulo" className="text-xl font-bold text-blue-950">
              Faltan datos para calcular
            </h2>
            <p>{BUDGET_MESSAGES.needPlaces}</p>
            <p>
              <Link href={detailsPath(moveId, "budget") ?? moveHref} className="inline-flex min-h-11 items-center font-semibold text-blue-900 underline">
                Ir a Datos de la mudanza
              </Link>
            </p>
          </div>
        </section>
      )}
    </>
  );
  return (
    <div className="space-y-5">
      <p>
        <Link href={moveHref} className="inline-flex min-h-11 items-center text-blue-900 underline">
          ← {move.data?.name ?? "Mi mudanza"}
        </Link>
      </p>
      <header className="space-y-1">
        <h1 className="text-3xl font-bold text-blue-950">Presupuesto orientativo</h1>
        <p className="text-slate-600">
          Compara tres formas de hacer la mudanza con rangos de precio. Es una estimación, no una oferta.
        </p>
      </header>

      {hasStored ? (
        <div className="space-y-3">
          {isCollapsed ? (
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-2xl border border-line bg-white px-4 py-2 shadow-sm">
              <p className="flex min-w-0 items-center gap-2 text-sm text-slate-700">
                <Icon name="pin" className="h-5 w-5 shrink-0 text-blue-800" />
                <span className="min-w-0 break-words">
                  {placeSummary(profile.origin)} <span aria-hidden="true">→</span> {placeSummary(profile.destination)}
                </span>
              </p>
              <ToggleDataButton expanded={false} onClick={() => setCollapsedPref(false)} />
            </div>
          ) : (
            <div className="flex justify-end">
              <ToggleDataButton expanded onClick={() => setCollapsedPref(true)} />
            </div>
          )}
          <div id="datos-presupuesto" hidden={isCollapsed} className="space-y-5">
            {dataCards}
          </div>
        </div>
      ) : (
        dataCards
      )}

      <p aria-live="polite" className="min-h-6 text-sm text-slate-600">
        {status}
      </p>
      {problem ? (
        <div role="alert" className="space-y-2 rounded-2xl border border-danger bg-danger-soft p-4">
          <p className="flex items-start gap-2 font-medium text-danger">
            <Icon name="alert" className="mt-0.5 h-5 w-5 shrink-0" />
            {problem.message}
          </p>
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

      {budget && placesReady ? (
        <BudgetResults budget={budget} moveHref={moveHref} roomCount={roomCount} chosen={profile.chosen_scenario} choosing={choosing} onChoose={onChoose} />
      ) : null}

      <ProvidersMapCard municipality={profile.origin.municipality?.name} province={profile.origin.municipality?.province_name} />

      {confirmDelete ? (
        <ConfirmDialog
          title="Borrar los datos del presupuesto"
          confirmLabel="Borrar"
          pending={deleting}
          error={deleteError}
          onConfirm={() => void onDelete()}
          onCancel={() => setConfirmDelete(false)}
        >
          <p>
            Se borrarán los ayudantes, la distancia y demás datos del presupuesto. Los datos de la mudanza (fecha, origen y destino)
            y tu inventario no cambian.
          </p>
        </ConfirmDialog>
      ) : null}
    </div>
  );
}
