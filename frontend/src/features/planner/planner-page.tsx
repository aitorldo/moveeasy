"use client";

import { useState } from "react";

import { Alert } from "@/components/form";
import { Icon } from "@/components/ui/icons";
import { DecorativeImage } from "@/components/ui/decorative-image";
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
        <p className="font-medium text-danger">No se han podido cargar los datos de la mudanza. Comprueba tu conexión.</p>
        <button type="button" onClick={flow.reloadProfile} className="min-h-11 rounded-xl bg-blue-800 px-4 py-2 font-semibold text-white">
          Reintentar
        </button>
      </div>
    ) : (
      <p role="status" className="text-slate-600">
        {PLANNER_MESSAGES.loading}
      </p>
    );
  }
  if ((planner.loading && !planner.data && !missing) || (planner.data && items.loading && !items.data)) {
    return (
      <p role="status" className="text-slate-600">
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
      <div className="space-y-5">
        <p>
          <Link href={moveHref} className="inline-flex min-h-11 items-center text-blue-900 underline">
            ← Volver a la mudanza
          </Link>
        </p>
        <h1 className="text-3xl font-bold text-blue-950">Planificador de la mudanza</h1>
        {flash ? (
          <p role="status" className="text-sm font-medium text-ok">
            {flash}
          </p>
        ) : null}
        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="min-w-0 space-y-5">
            <p className="text-slate-700">
              Dinos la fecha y unos pocos datos y te preparamos un checklist por fases (2 meses antes, 1 mes antes, 1 semana
              antes, el día de la mudanza y después) con fechas límite. No hace falta escribir nada personal: son solo opciones.
            </p>
            {profile.move_date === null ? (
              <section aria-labelledby="sin-fecha-titulo" className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-[18px] border border-warn bg-warn-soft p-5">
                <DecorativeImage name="empty-state" width={160} height={128} className="h-32 w-40 shrink-0 object-contain" />
                <div className="space-y-2">
                  <h2 id="sin-fecha-titulo" className="text-xl font-bold text-blue-950">
                    Falta la fecha de la mudanza
                  </h2>
                  <p>{PROFILE_MESSAGES.needDate}</p>
                  <p>
                    <Link href={detailsPath(moveId, "planner") ?? moveHref} className="inline-flex min-h-11 items-center font-semibold text-blue-900 underline">
                      Ir a Datos de la mudanza
                    </Link>
                  </p>
                </div>
              </section>
            ) : (
              <section aria-labelledby="datos-planificador-titulo" className="space-y-4 rounded-[18px] border border-line bg-white p-5 shadow-sm lg:p-6">
                <h2 id="datos-planificador-titulo" className="flex items-center gap-3 text-lg font-bold text-blue-950">
                  <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
                    <Icon name="checklist" className="h-5 w-5" />
                  </span>
                  Datos del planificador
                </h2>
                <PlannerSettingsForm
                  shared={profile}
                  submitLabel="Crear mi planificador"
                  pending={creating}
                  error={createError}
                  onSubmit={create}
                />
              </section>
            )}
          </div>
          <aside className="min-w-0">
            <ProfileSummaryCard moveId={moveId} profile={profile} step="planner" show="planner" />
          </aside>
        </div>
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
