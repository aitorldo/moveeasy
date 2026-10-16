"use client";

import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { useProfile } from "@/features/account/profile-context";
import { QuotaPanel } from "@/features/account/quota-panel";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { useSharedNavigationData } from "@/features/navigation/navigation-data-context";
import { buildMoveSummary, type Field, type MoveSummary } from "@/lib/home/summary";
import { formatMoveDate } from "@/lib/inventory/text";
import { createLastMove, pickDefaultMove, type MoveRef } from "@/lib/navigation/last-move";
import { notifyMovesChanged } from "@/lib/navigation/moves-changed";
import { useMoveSummary } from "./use-move-summary";
import { Icon } from "@/components/ui/icons";

const PRIMARY =
  "inline-flex min-h-11 w-full items-center justify-center rounded bg-blue-800 px-5 py-2 font-medium text-white hover:bg-blue-900 sm:w-auto";
const CARD = "space-y-4 rounded border border-slate-300 bg-white p-4";
const LINK = "inline-flex min-h-11 min-w-0 max-w-full items-center text-blue-900 underline";

const TUTORIAL = [
  { title: "Crea tu mudanza", text: "Ponle nombre y, si ya la sabes, la fecha." },
  { title: "Añade habitaciones y fotos", text: "Sube una foto de cada habitación o añade los objetos a mano." },
  { title: "Calcula y planifica", text: "Cajas y materiales, presupuesto orientativo y un checklist con fechas." },
] as const;

function Onboarding() {
  return (
    <section aria-labelledby="tutorial-titulo" className={CARD}>
      <h2 id="tutorial-titulo" className="text-xl font-bold">
        Empieza tu mudanza
      </h2>
      <ol aria-label="Cómo funciona" className="space-y-3">
        {TUTORIAL.map((step, index) => (
          <li key={step.title} className="flex gap-3">
            <span aria-hidden="true" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 border-blue-800 font-bold text-blue-900">
              {index + 1}
            </span>
            <span>
              <strong className="block">{step.title}</strong>
              <span className="text-sm text-slate-700">{step.text}</span>
            </span>
          </li>
        ))}
      </ol>
      <Link href="/moves" data-primary className={PRIMARY}>
        Nueva mudanza
      </Link>
    </section>
  );
}

function dateText(move: MoveRef): string {
  return formatMoveDate(move.moveDate) ?? "Sin fecha";
}

function MoveLinks({ moves, label }: { moves: readonly MoveRef[]; label: string }) {
  return (
    <ul aria-label={label} className="space-y-1">
      {moves.map((move) => (
        <li key={move.id} className="flex min-w-0 flex-wrap items-center justify-between gap-x-3">
          <Link href={`/moves/${move.id}`} title={move.name} className={`${LINK} truncate`}>
            <span className="truncate">{move.name}</span>
          </Link>
          <span className="text-sm text-slate-700">{dateText(move)}</span>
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
      <p role="alert" className="font-medium text-red-800">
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

function Value({ field }: { field: Field }) {
  // El estado va SIEMPRE en texto; el icono es decorativo
  return (
    <dd className={field.state === "ok" ? "" : "text-slate-800"}>
      {field.state === "unavailable" ? <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom" /> : null}
      {field.text}
    </dd>
  );
}

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0 space-y-0.5">
      <dt className="text-sm font-medium text-slate-700">{label}</dt>
      {children}
    </div>
  );
}

function SummaryBody({ summary }: { summary: MoveSummary }) {
  const { date, checklist } = summary;
  return (
    <dl className="grid gap-3 sm:grid-cols-2">
      <Item label="Fecha">
        <dd>
          <span>{date.text}</span>
          {date.daysText ? <span className="ml-2 font-medium">{date.daysText}</span> : null}
        </dd>
      </Item>
      <Item label="Volumen total">
        <Value field={summary.volume} />
      </Item>
      <Item label="Revisión">
        <Value field={summary.pending} />
      </Item>
      <Item label="Cajas estimadas">
        <Value field={summary.boxes} />
      </Item>
      <Item label="Presupuesto orientativo">
        <Value field={summary.budget} />
      </Item>
      <Item label="Checklist">
        {checklist.percent !== null ? (
          <dd className="space-y-1">
            <progress
              value={checklist.percent}
              max={100}
              aria-valuenow={checklist.percent}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Progreso del checklist"
              className="block h-3 w-full"
            />
            <span className="mr-2 font-medium">{checklist.percent} %</span>
            <span>{checklist.text}</span>
          </dd>
        ) : (
          <Value field={checklist} />
        )}
      </Item>
    </dl>
  );
}

function SummaryCard({ move, onGone }: { move: MoveRef; onGone: (id: string) => void }) {
  const titleId = useId();
  const state = useMoveSummary(move.id);
  const now = useState(() => new Date())[0];
  const summary = useMemo(() => buildMoveSummary(state.raw, now), [state.raw, now]);

  // CL9: la mudanza ya no existe (404): se descarta lastMove y la cabecera revalida la lista
  useEffect(() => {
    if (!state.notFound) return;
    createLastMove().clear();
    notifyMovesChanged();
    onGone(move.id);
  }, [state.notFound, move.id, onGone]);

  return (
    <section aria-labelledby={titleId} aria-busy={state.busy} className={CARD}>
      <h2 id={titleId} title={move.name} className="truncate text-xl font-bold">
        {move.name}
      </h2>
      <SummaryBody summary={summary} />
      {state.hasFailures ? (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <p>Algunos datos no se han podido cargar.</p>
          <button
            type="button"
            onClick={state.retry}
            className="min-h-11 rounded border border-slate-600 px-4 py-2 hover:bg-slate-100"
          >
            Reintentar
          </button>
        </div>
      ) : null}
      {summary.cta?.href ? (
        <Link href={summary.cta.href} data-primary className={PRIMARY}>
          {summary.cta.label}
        </Link>
      ) : null}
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

  return (
    <div className="space-y-6 pb-20">
      <h1 className="text-2xl font-bold">Inicio</h1>
      {profile ? (
        <p>
          Has iniciado sesión como <strong>{profile.email}</strong>.
        </p>
      ) : loading ? (
        <p role="status" className="text-slate-700">
          Cargando tu cuenta…
        </p>
      ) : (
        <div className="space-y-3">
          <p role="alert" className="font-medium text-red-800">
            {error?.userMessage}
          </p>
          <button type="button" onClick={reload} className="min-h-11 rounded border border-slate-600 px-3 py-1">
            Reintentar
          </button>
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_20rem] md:items-start">
        <div className="min-w-0 md:col-start-1">
          {nav.listFailed ? (
            <ListError onRetry={nav.refresh} />
          ) : moves === null ? (
            <p role="status" className="text-slate-700">
              Cargando tus mudanzas…
            </p>
          ) : active ? (
            <SummaryCard key={active.id} move={active} onGone={markGone} />
          ) : (
            <Onboarding />
          )}
        </div>
        {profile ? (
          <div className="md:col-start-2 md:row-span-2 md:row-start-1">
            <QuotaPanel quota={profile.analysis_quota} />
          </div>
        ) : null}
        {others.length > 0 ? (
          <section aria-labelledby="otras-titulo" className="min-w-0 space-y-2 md:col-start-1">
            <h2 id="otras-titulo" className="text-lg font-bold">
              Otras mudanzas
            </h2>
            <MoveLinks moves={others} label="Otras mudanzas" />
          </section>
        ) : null}
      </div>
    </div>
  );
}
