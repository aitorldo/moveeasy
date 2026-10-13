"use client";

import { useState } from "react";

import { Alert } from "@/components/form";
import { useOptionalAssistant } from "@/features/assistant/assistant-context";
import { useApp } from "@/features/auth/session-context";
import { useResource } from "@/features/common/use-resource";
import { useMoveFlow } from "@/features/navigation/move-flow-provider";
import { MoveNotFound } from "@/features/navigation/move-not-found";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { ProfileSummaryCard } from "@/features/profile/profile-summary";
import type { PlannerItem } from "@/lib/api/types";
import { detailsPath } from "@/lib/navigation/steps";
import { PLANNER_MESSAGES, plannerErrorMessage } from "@/lib/planner/planner";
import { plural } from "@/lib/inventory/text";
import { PROFILE_MESSAGES } from "@/lib/profile/profile";
import { PlannerSettingsForm, type SettingsValue } from "./planner-settings-form";
import { PlannerView } from "./planner-view";

const NO_ITEMS: PlannerItem[] = [];

/** Planificador de una mudanza (spec 09): configuración inicial o checklist por fases. */
export function PlannerPage({ moveId }: { moveId: string }) {
  const { api } = useApp();
  const assistant = useOptionalAssistant();
  const flow = useMoveFlow();
  const profile = flow.profile;
  const move = useResource((signal) => api.getMove(moveId, signal), `move:${moveId}`);
  const planner = useResource((signal) => api.planner(moveId, signal), `planner:${moveId}`);
  const version = planner.data?.version ?? 0;
  const items = useResource(
    (signal) => (planner.data ? api.plannerItems(moveId, {}, signal) : Promise.resolve(NO_ITEMS)),
    `items:${moveId}:${version}`,
  );
  const [flash, setFlash] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const gone = move.error?.code === "NOT_FOUND" || planner.error?.code === "NOT_FOUND";

  const moveHref = `/moves/${encodeURIComponent(moveId)}/rooms`;
  const missing = planner.error?.code === "PLANNER_NOT_FOUND";

  if (gone) return <MoveNotFound />;
  if (profile === null) {
    return flow.profileStatus === "error" ? (
      <div role="alert" className="space-y-3">
        <p className="font-medium text-red-800">No se han podido cargar los datos de la mudanza. Comprueba tu conexión.</p>
        <button type="button" onClick={flow.reloadProfile} className="min-h-11 rounded bg-blue-800 px-4 py-2 font-medium text-white">
          Reintentar
        </button>
      </div>
    ) : (
      <p role="status" className="text-slate-700">
        {PLANNER_MESSAGES.loading}
      </p>
    );
  }
  if ((planner.loading && !planner.data && !missing) || (planner.data && items.loading && !items.data)) {
    return (
      <p role="status" className="text-slate-700">
        {PLANNER_MESSAGES.loading}
      </p>
    );
  }

  if (missing) {
    async function create(value: SettingsValue) {
      setCreating(true);
      setCreateError(null);
      try {
        const result = await api.upsertPlanner(moveId, value);
        setFlash(`Planificador creado con ${plural(result.summary.created, "tarea", "tareas")}.`);
        planner.reload();
        flow.reloadProfile(); // el servidor reenvía al perfil lo que se respondió aquí (p. ej. un ascensor)
      } catch (error) {
        setCreateError(plannerErrorMessage(error));
      } finally {
        setCreating(false);
      }
    }
    return (
      <div className="space-y-4">
        <p>
          <Link href={moveHref} className="text-blue-900 underline">
            ← Volver a la mudanza
          </Link>
        </p>
        <h1 className="text-2xl font-bold">Planificador de la mudanza</h1>
        {flash ? (
          <p role="status" className="text-sm font-medium text-green-900">
            {flash}
          </p>
        ) : null}
        <p>
          Dinos la fecha y unos pocos datos y te preparamos un checklist por fases (2 meses antes, 1 mes antes, 1 semana
          antes, el día de la mudanza y después) con fechas límite. No hace falta escribir nada personal: son solo opciones.
        </p>
        <ProfileSummaryCard moveId={moveId} profile={profile} step="planner" show="planner" />
        {profile.move_date === null ? (
          <section aria-labelledby="sin-fecha-titulo" className="space-y-2 rounded border-2 border-amber-800 bg-amber-50 p-4">
            <h2 id="sin-fecha-titulo" className="text-xl font-bold">
              Falta la fecha de la mudanza
            </h2>
            <p>{PROFILE_MESSAGES.needDate}</p>
            <p>
              <Link href={detailsPath(moveId, "planner") ?? moveHref} className="inline-flex min-h-11 items-center font-medium text-blue-900 underline">
                Ir a Datos de la mudanza
              </Link>
            </p>
          </section>
        ) : (
          <PlannerSettingsForm
            shared={profile}
            submitLabel="Crear mi planificador"
            pending={creating}
            error={createError}
            onSubmit={create}
          />
        )}
      </div>
    );
  }

  if (!planner.data || !items.data) {
    return (
      <div className="space-y-2">
        <Alert>{(planner.error ?? items.error)?.userMessage}</Alert>
        <button
          type="button"
          onClick={() => {
            planner.reload();
            items.reload();
          }}
          className="rounded border border-slate-600 px-3 py-1"
        >
          Reintentar
        </button>
      </div>
    );
  }

  return (
    <PlannerView
      moveId={moveId}
      planner={planner.data}
      profile={profile}
      initialItems={items.data}
      initialStatus={flash}
      onChanged={() => {
        planner.reload();
        flow.reloadProfile();
      }}
      onAsk={assistant ? assistant.openWith : undefined}
      onDeleted={() => {
        setFlash("Planificador eliminado.");
        planner.reload();
      }}
    />
  );
}
