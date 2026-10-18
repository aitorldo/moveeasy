"use client";

import { useCallback, useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { useProfile } from "@/features/account/profile-context";
import { QuotaPanel } from "@/features/account/quota-panel";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { useSharedNavigationData } from "@/features/navigation/navigation-data-context";
import { buildMoveSummary } from "@/lib/home/summary";
import { formatMoveDate } from "@/lib/inventory/text";
import { createLastMove, pickDefaultMove, type MoveRef } from "@/lib/navigation/last-move";
import { STEP_LABELS } from "@/lib/navigation/breadcrumbs";
import { STEP_ORDER, type StepKey } from "@/lib/navigation/steps";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import { useMoveSummary } from "./use-move-summary";
import { HomeHero } from "./home-hero";
import { HomeSteps } from "./home-steps";
import { HomeSummary, PlannerProgress } from "./home-summary";
import { Icon } from "@/components/ui/icons";
import { ErrorBlock, LoadingBlock } from "@/components/state-blocks";

const PRIMARY =
  "inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-blue-800 px-6 py-2 font-bold text-white hover:bg-blue-900 sm:w-auto";
const CARD = "space-y-4 rounded-[18px] border border-slate-200 bg-white p-5 shadow-sm";
const LINK = "inline-flex min-h-11 min-w-0 max-w-full items-center font-semibold text-blue-900 underline";
/** ≥ 1280 px: columna principal + columna derecha de 320 px (cuota y otras mudanzas); por debajo, apiladas en ese orden */
const COLUMNS = "grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(17.5rem,20rem)] xl:items-start";

const TUTORIAL = [
  { title: "Crea tu mudanza", text: "Ponle nombre y, si ya la sabes, la fecha." },
  { title: "Añade habitaciones y fotos", text: "Sube una foto de cada habitación o añade los objetos a mano." },
  { title: "Calcula y planifica", text: "Cajas y materiales, presupuesto orientativo y un checklist con fechas." },
] as const;

const STEP_ART: Record<StepKey, string> = {
  details: "step-art-details",
  rooms: "step-art-rooms",
  packing: "step-art-packing",
  budget: "step-art-budget",
  planner: "step-art-planner",
};

/**
 * Inicio sin mudanzas (spec 14n §4, fila 01): hero con el título, el tutorial de 3 pasos y el CTA de siempre,
 * y «Tu mudanza en 5 pasos» con un render por paso. Aún no hay mudanza: las tarjetas no son enlaces (los pasos
 * se activan al crear una) y no llevan estado.
 */
function Onboarding() {
  return (
    <div className="min-w-0 space-y-6">
      <section
        aria-labelledby="tutorial-titulo"
        className="relative isolate overflow-hidden rounded-3xl border border-blue-200 bg-linear-to-r from-blue-50 via-blue-100 to-blue-200"
      >
        <div className="relative z-10 flex flex-col items-start gap-3 px-5 pt-5 lg:min-h-[14.5rem] lg:max-w-[55%] lg:justify-center lg:px-8 lg:py-8">
          <h2 id="tutorial-titulo" className="text-[1.6rem] font-extrabold leading-tight text-blue-950 lg:text-3xl">
            Empieza tu mudanza
          </h2>
          <ol aria-label="Cómo funciona" className="space-y-3">
            {TUTORIAL.map((step, index) => (
              <li key={step.title} className="flex gap-3">
                <span aria-hidden="true" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 border-blue-800 bg-white font-bold text-blue-900">
                  {index + 1}
                </span>
                <span>
                  <strong className="block">{step.title}</strong>
                  <span className="text-sm text-slate-800">{step.text}</span>
                </span>
              </li>
            ))}
          </ol>
          <Link href="/moves" data-primary className={PRIMARY}>
            Nueva mudanza
          </Link>
        </div>
        <div aria-hidden="true" className="hero-art hero-art--cover mt-3 h-28 w-full lg:absolute lg:inset-y-0 lg:right-0 lg:mt-0 lg:h-auto lg:w-[45%]" />
      </section>
      <section aria-labelledby="pasos-intro-titulo" className="space-y-3">
        <h2 id="pasos-intro-titulo" className="text-lg font-extrabold text-blue-950">
          Tu mudanza en 5 pasos
        </h2>
        <ol aria-labelledby="pasos-intro-titulo" className="divide-y divide-slate-200 overflow-hidden rounded-[18px] border border-slate-200 bg-white sm:grid sm:grid-cols-5 sm:gap-2.5 sm:divide-y-0 sm:overflow-visible sm:rounded-none sm:border-0 sm:bg-transparent">
          {STEP_ORDER.map((step, index) => (
            <li key={step} className="flex min-h-14 items-center gap-3 px-4 py-2.5 sm:min-h-0 sm:flex-col sm:items-start sm:gap-2.5 sm:rounded-2xl sm:border sm:border-slate-200 sm:bg-white sm:p-3.5">
              <span aria-hidden="true" className={`step-art ${STEP_ART[step]} h-12 w-12 shrink-0 sm:h-[60px] sm:w-[60px]`} />
              <span className="min-w-0 flex-1 break-words text-sm font-bold text-slate-900">
                {index + 1}. {STEP_LABELS[step]}
              </span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function dateText(move: MoveRef): string {
  return formatMoveDate(move.moveDate) ?? "Sin fecha";
}

function MoveLinks({ moves, label }: { moves: readonly MoveRef[]; label: string }) {
  return (
    <ul aria-label={label} className="divide-y divide-slate-200">
      {moves.map((move) => (
        <li key={move.id}>
          <Link href={`/moves/${move.id}`} title={move.name} className="flex min-h-14 min-w-0 items-center gap-3 py-2 hover:bg-blue-50">
            <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-blue-100 text-blue-900">
              <Icon name="house-pin" className="h-[18px] w-[18px]" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-bold text-slate-900">{move.name}</span>
              <span className="block text-xs font-semibold text-slate-600">{dateText(move)}</span>
            </span>
            <Icon name="chevron-right" className="h-5 w-5 shrink-0 text-slate-600" />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function ListError({ onRetry }: { onRetry: () => void }) {
  return (
    <section aria-labelledby="error-titulo" className={CARD}>
      <h2 id="error-titulo" className="text-xl font-bold">
        Tus mudanzas
      </h2>
      <p role="alert" className="font-medium text-danger">
        No se han podido cargar tus mudanzas. Comprueba tu conexión e inténtalo de nuevo.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" onClick={onRetry} className="min-h-11 rounded border border-slate-600 px-4 py-2 hover:bg-slate-100">
          Reintentar
        </button>
        <Link href="/moves" className={LINK}>
          Ir a mis mudanzas
        </Link>
      </div>
    </section>
  );
}

function SummaryCard({ move, onGone, aside }: { move: MoveRef; onGone: (id: string) => void; aside: ReactNode }) {
  const titleId = useId();
  const state = useMoveSummary(move.id);
  const now = useState(() => new Date())[0];
  const summary = useMemo(() => buildMoveSummary(state.raw, now), [state.raw, now]);
  const pending = state.raw.move.status === "ok" ? state.raw.move.data.pending_review : 0;

  // CL9: la mudanza ya no existe (404): se descarta lastMove y la cabecera revalida la lista
  useEffect(() => {
    if (!state.notFound) return;
    createLastMove().clear();
    notifyMovesChanged();
    onGone(move.id);
  }, [state.notFound, move.id, onGone]);

  return (
    <section aria-labelledby={titleId} aria-busy={state.busy} className="space-y-5">
      <HomeHero name={move.name} titleId={titleId} summary={summary} />
      <div className={COLUMNS}>
        <div className="min-w-0 space-y-6">
          <HomeSteps moveId={move.id} />
          <HomeSummary moveId={move.id} summary={summary} pending={pending} />
          {state.hasFailures ? (
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <p>Algunos datos no se han podido cargar.</p>
              <button
                type="button"
                onClick={state.retry}
                className="min-h-11 rounded-xl border border-slate-600 px-4 py-2 hover:bg-slate-100"
              >
                Reintentar
              </button>
            </div>
          ) : null}
          <PlannerProgress moveId={move.id} pending={pending} checklist={summary.checklist} />
        </div>
        <div className="min-w-0 space-y-4">{aside}</div>
      </div>
    </section>
  );
}

/**
 * Inicio (spec 12 §7). Con mudanzas, siempre el resumen de la activa: la última abierta válida o, si
 * no la hay, la modificada más recientemente (R5.12, AC-28); sin mudanzas, el tutorial; y si falla el
 * listado, un error recuperable (CL13), nunca el tutorial. La lista y la validación de `lastMove`
 * vienen de la cabecera; solo se pide el resumen de la activa y nunca el de las demás (sin N+1).
 */
export function HomePage() {
  const nav = useSharedNavigationData();
  const { profile, error, loading, reload } = useProfile();
  // Mudanzas cuyo resumen respondió 404 (CL9): se descartan y se pasa a la siguiente por defecto
  const [gone, setGone] = useState<readonly string[]>([]);
  const markGone = useCallback((id: string) => setGone((current) => (current.includes(id) ? current : [...current, id])), []);

  const moves = nav.moves && nav.moves.filter((m) => !gone.includes(m.id));
  const active = nav.active && !gone.includes(nav.active.id) ? nav.active : pickDefaultMove(moves ?? []);
  const others = moves && active ? moves.filter((m) => m.id !== active.id) : [];

  // Columna derecha: cuota y otras mudanzas (tras el resumen en el DOM: en móvil quedan debajo)
  const aside = (
    <>
      {profile ? <QuotaPanel quota={profile.analysis_quota} /> : null}
      {others.length > 0 ? (
        <section aria-labelledby="otras-titulo" className="min-w-0 space-y-1 rounded-[18px] border border-slate-200 bg-white p-5 shadow-sm">
          <h2 id="otras-titulo" className="flex items-center gap-2 text-base font-extrabold text-blue-950">
            <Icon name="home" className="h-5 w-5 text-blue-900" />
            Otras mudanzas
          </h2>
          <MoveLinks moves={others} label="Otras mudanzas" />
        </section>
      ) : null}
    </>
  );

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <h1 className="text-[1.75rem] font-extrabold leading-tight text-blue-950 lg:text-3xl">Inicio</h1>
        {profile ? (
          <p className="text-slate-600">
            Has iniciado sesión como <strong className="text-slate-900">{profile.email}</strong>.
          </p>
        ) : loading ? (
          <LoadingBlock>Cargando tu cuenta…</LoadingBlock>
        ) : (
          <ErrorBlock message={error?.userMessage} onRetry={reload} />
        )}
      </div>

      {nav.listFailed ? (
        <ListError onRetry={nav.refresh} />
      ) : moves === null ? (
        <LoadingBlock>Cargando tus mudanzas…</LoadingBlock>
      ) : active ? (
        <SummaryCard key={active.id} move={active} onGone={markGone} aside={aside} />
      ) : (
        <div className={COLUMNS}>
          <Onboarding />
          <div className="min-w-0 space-y-4">{aside}</div>
        </div>
      )}
    </div>
  );
}
