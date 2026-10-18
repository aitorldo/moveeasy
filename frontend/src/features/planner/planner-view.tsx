"use client";

import { useEffect, useId, useState } from "react";

import { Alert } from "@/components/form";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Icon } from "@/components/ui/icons";
import { LiveStatus } from "@/components/live-status";
import { useApp } from "@/features/auth/session-context";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { ApiError } from "@/lib/api/errors";
import type { MoveProfile, Planner, PlannerItem, PlannerItemPatch, PlannerPhase, PlannerStatus, PlannerSummary, PlannerUrgency } from "@/lib/api/types";
import { PLANNER_PHASES } from "@/lib/api/types";
import {
  applyFilters,
  computeCounts,
  phaseProgress,
  formatDate,
  NO_FILTERS,
  PHASE_LABELS,
  plannerErrorMessage,
  regenerateText,
  sortItems,
  splitItems,
  STATUS_LABELS,
  summaryText,
  toggleAnnouncement,
  URGENCY_LABELS,
  type Filters,
} from "@/lib/planner/planner";
import { CustomItemForm } from "./custom-item-form";
import { ProfileSummaryCard } from "@/features/profile/profile-summary";
import { changedSharedFields, plannerBody } from "@/lib/profile/profile";
import { PlannerItemRow, type RowActions } from "./planner-item-row";
import { PlannerProgress } from "./planner-progress";
import { PlannerSettingsForm, type SettingsValue } from "./planner-settings-form";
import { SharedChangedNotice } from "./shared-changed-notice";

interface Props {
  moveId: string;
  planner: Planner;
  /** Datos compartidos de la mudanza (spec 13), del `MoveFlowProvider` */
  profile: MoveProfile;
  initialItems: PlannerItem[];
  initialStatus: string | null;
  /** Recarga planificador y tareas (cambió la versión o hubo un conflicto). */
  onChanged: () => void;
  onDeleted: () => void;
  /** Abre el chat con la pregunta escrita y sin enviarla (spec 09 §8). */
  onAsk?: (prompt: string) => void;
}

const select = "block min-h-11 w-full appearance-none rounded-xl border border-control-border bg-white py-2 pl-3 pr-10 text-blue-950";
const CARD = "space-y-3 rounded-[18px] border border-line bg-white p-5 shadow-sm lg:p-6";
const HEADER_BTN = "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border bg-white px-4 py-2 font-semibold disabled:cursor-not-allowed max-sm:flex-1";

function SelectBox({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative">
      {children}
      <Icon name="chevron-down" className="pointer-events-none absolute right-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-600" />
    </div>
  );
}

/** El planificador ya creado: progreso, filtros, tareas por fase y edición (spec 09 §8). */
export function PlannerView({ moveId, planner, profile, initialItems, initialStatus, onChanged, onDeleted, onAsk }: Props) {
  const { api } = useApp();
  const uid = useId();
  const [items, setItems] = useState<PlannerItem[]>(initialItems);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [busy, setBusy] = useState<ReadonlySet<string>>(new Set());
  const [rowErrors, setRowErrors] = useState<Record<string, string>>({});
  const [status, setStatus] = useState<string | null>(initialStatus);
  const [problem, setProblem] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState<{ value: SettingsValue; summary: PlannerSummary } | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [pending, setPending] = useState(false);
  const [adding, setAdding] = useState(false);
  // Fases plegadas (a petición del autor, spec 14k): todas desplegadas por defecto
  const [folded, setFolded] = useState<ReadonlySet<PlannerPhase>>(new Set());
  const [customError, setCustomError] = useState<string | null>(null);

  useEffect(() => setItems(initialItems), [initialItems]);
  useEffect(() => setStatus(initialStatus), [initialStatus]);

  const changed = changedSharedFields(profile, planner);
  // Lo que pasaría al aplicar los datos actuales; nada se envía hasta que el usuario lo confirma (D8)
  const reviewShared = () => review(plannerBody(profile, planner.profile, planner.profile));

  const visible = applyFilters(items, filters);
  const { overdue, phases } = splitItems(visible);
  const counts = computeCounts(items);

  function replace(updated: PlannerItem): PlannerItem[] {
    return sortItems(items.map((i) => (i.id === updated.id ? updated : i)));
  }

  /** Ejecuta una acción sobre una tarea: marca ocupada, gestiona el error de esa fila y anuncia. */
  async function act(itemId: string, run: () => Promise<PlannerItem>, announce?: (next: PlannerItem[], updated: PlannerItem) => string) {
    setBusy((b) => new Set(b).add(itemId));
    setRowErrors((e) => ({ ...e, [itemId]: "" }));
    try {
      const updated = await run();
      const next = replace(updated);
      setItems(next);
      if (announce) setStatus(announce(next, updated));
    } catch (error) {
      setRowErrors((e) => ({ ...e, [itemId]: plannerErrorMessage(error) }));
    } finally {
      setBusy((b) => {
        const rest = new Set(b);
        rest.delete(itemId);
        return rest;
      });
    }
  }

  const patch = (itemId: string, body: Partial<PlannerItemPatch>, announce?: (next: PlannerItem[], updated: PlannerItem) => string) =>
    act(itemId, () => api.updatePlannerItem(moveId, itemId, body), announce);

  function actionsFor(item: PlannerItem): RowActions {
    return {
      setStatus: (s: PlannerStatus) => patch(item.id, { status: s }, (next, u) => toggleAnnouncement(u.status, computeCounts(next))),
      saveNote: (note) => patch(item.id, { note }, () => "Nota guardada."),
      reschedule: (date) => patch(item.id, { due_date: date }, (_n, u) => `Fecha cambiada al ${formatDate(u.due_date)}.`),
      resetDate: () => patch(item.id, { reset_due_date: true }, (_n, u) => `Fecha restablecida al ${formatDate(u.due_date)}.`),
      remove: () => void removeCustom(item),
      ask: onAsk,
    };
  }

  async function removeCustom(item: PlannerItem) {
    setBusy((b) => new Set(b).add(item.id));
    try {
      await api.deletePlannerItem(moveId, item.id);
      setItems((current) => current.filter((i) => i.id !== item.id));
      setStatus("Tarea borrada.");
    } catch (error) {
      setRowErrors((e) => ({ ...e, [item.id]: plannerErrorMessage(error) }));
    } finally {
      setBusy((b) => {
        const rest = new Set(b);
        rest.delete(item.id);
        return rest;
      });
    }
  }

  function failedSave(error: unknown) {
    const message = plannerErrorMessage(error);
    if (error instanceof ApiError && error.code === "VERSION_CONFLICT") {
      setConfirm(null);
      setEditing(false);
      onChanged(); // otra pestaña se adelantó: se recarga y se avisa
    }
    setProblem(message);
  }

  async function review(value: SettingsValue) {
    setPending(true);
    setProblem(null);
    try {
      const preview = await api.upsertPlanner(moveId, { ...value, expected_version: planner.version }, true);
      setConfirm({ value, summary: preview.summary });
    } catch (error) {
      failedSave(error);
    } finally {
      setPending(false);
    }
  }

  async function apply() {
    if (!confirm) return;
    setPending(true);
    setProblem(null);
    try {
      const result = await api.upsertPlanner(moveId, { ...confirm.value, expected_version: planner.version });
      setConfirm(null);
      setEditing(false);
      setStatus(`Planificador actualizado. ${regenerateText(result.summary)}`);
      onChanged();
    } catch (error) {
      failedSave(error);
    } finally {
      setPending(false);
    }
  }

  async function regenerate() {
    setPending(true);
    setProblem(null);
    try {
      const result = await api.regeneratePlanner(moveId);
      setStatus(regenerateText(result.summary));
      onChanged();
    } catch (error) {
      failedSave(error);
    } finally {
      setPending(false);
    }
  }

  async function removePlanner() {
    setPending(true);
    setProblem(null);
    try {
      await api.deletePlanner(moveId);
      setDeleting(false);
      onDeleted();
    } catch (error) {
      setProblem(plannerErrorMessage(error));
    } finally {
      setPending(false);
    }
  }

  async function addCustom(value: { title: string; due_date: string; note: string }): Promise<boolean> {
    setAdding(true);
    setCustomError(null);
    try {
      const created = await api.createPlannerItem(moveId, value);
      setItems((current) => sortItems([...current, created]));
      setStatus("Tarea añadida.");
      return true;
    } catch (error) {
      setCustomError(plannerErrorMessage(error));
      return false;
    } finally {
      setAdding(false);
    }
  }

  const rowFor = (item: PlannerItem) => (
    <PlannerItemRow
      key={item.id}
      item={item}
      moveId={moveId}
      moveDate={planner.move_date}
      busy={busy.has(item.id)}
      error={rowErrors[item.id] || null}
      actions={actionsFor(item)}
    />
  );

  return (
    <div className="space-y-5">
      <p>
        <Link href={`/moves/${encodeURIComponent(moveId)}/rooms`} className="inline-flex min-h-11 items-center text-blue-900 underline">
          ← Volver a la mudanza
        </Link>
      </p>
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
        <div className="min-w-0 space-y-1">
          <h1 className="text-3xl font-bold text-blue-950">Planificador de la mudanza</h1>
          <p className="text-slate-600">
            {changed.includes("date") ? "Fecha con la que se calcularon las tareas" : "Fecha de la mudanza"}:{" "}
            <strong className="font-semibold text-blue-950">{formatDate(planner.move_date)}</strong>
          </p>
        </div>
        <div className="flex min-w-0 flex-wrap gap-3 max-sm:w-full">
          <button type="button" onClick={() => setEditing((v) => !v)} aria-expanded={editing} className={`${HEADER_BTN} border-blue-800 text-blue-800 hover:bg-blue-100`}>
            <Icon name="pencil" className="h-5 w-5 shrink-0" />
            Cambiar datos del planificador
          </button>
          <button type="button" onClick={regenerate} disabled={pending} className={`${HEADER_BTN} border-control-border text-blue-950 hover:bg-blue-100`}>
            <Icon name="refresh" className="h-5 w-5 shrink-0" />
            Actualizar con mi plan de cajas
          </button>
          <button type="button" onClick={() => setDeleting(true)} className={`${HEADER_BTN} border-danger text-danger hover:bg-danger-soft`}>
            <Icon name="trash" className="h-5 w-5 shrink-0" />
            Eliminar planificador
          </button>
        </div>
      </header>
      <p className="text-sm text-slate-600">
        «Actualizar con mi plan de cajas» añade las tareas que dependen de tus cajas (por ejemplo, protección para objetos
        frágiles) cuando ya las has calculado. Nunca toca lo que ya has marcado, omitido o reprogramado.
      </p>
      <LiveStatus message={status} />
      {!editing && !confirm ? <Alert>{problem}</Alert> : null}

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0 space-y-5">
          <SharedChangedNotice changed={changed} pending={pending} onReview={() => void reviewShared()} />

          {editing ? (
            <section aria-labelledby={`${uid}-editar`} className={CARD}>
              <h2 id={`${uid}-editar`} className="flex items-center gap-3 text-lg font-bold text-blue-950">
                <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
                  <Icon name="checklist" className="h-5 w-5" />
                </span>
                Cambiar datos del planificador
              </h2>
              <PlannerSettingsForm
                shared={profile}
                initial={planner.profile}
                submitLabel="Revisar cambios"
                pending={pending}
                error={confirm ? null : problem}
                onSubmit={review}
                onCancel={() => {
                  setEditing(false);
                  setProblem(null);
                }}
              />
            </section>
          ) : null}

          <PlannerProgress items={items}>
            <form role="search" aria-label="Filtrar tareas" onSubmit={(e) => e.preventDefault()} className="grid gap-3 md:grid-cols-3">
              <div className="space-y-1">
                <label htmlFor={`${uid}-f-fase`} className="block text-sm font-medium text-blue-950">Fase</label>
                <SelectBox>
                  <select id={`${uid}-f-fase`} className={select} value={filters.phase} onChange={(e) => setFilters({ ...filters, phase: e.target.value as PlannerPhase | "all" })}>
                    <option value="all">Todas</option>
                    {PLANNER_PHASES.map((p) => (
                      <option key={p} value={p}>{PHASE_LABELS[p]}</option>
                    ))}
                  </select>
                </SelectBox>
              </div>
              <div className="space-y-1">
                <label htmlFor={`${uid}-f-estado`} className="block text-sm font-medium text-blue-950">Estado</label>
                <SelectBox>
                  <select id={`${uid}-f-estado`} className={select} value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value as PlannerStatus | "all" })}>
                    <option value="all">Todos</option>
                    {(Object.keys(STATUS_LABELS) as PlannerStatus[]).map((s) => (
                      <option key={s} value={s}>{STATUS_LABELS[s]}</option>
                    ))}
                  </select>
                </SelectBox>
              </div>
              <div className="space-y-1">
                <label htmlFor={`${uid}-f-urgencia`} className="block text-sm font-medium text-blue-950">Urgencia</label>
                <SelectBox>
                  <select id={`${uid}-f-urgencia`} className={select} value={filters.urgency} onChange={(e) => setFilters({ ...filters, urgency: e.target.value as PlannerUrgency | "all" })}>
                    <option value="all">Todas</option>
                    {(Object.keys(URGENCY_LABELS) as PlannerUrgency[]).map((u) => (
                      <option key={u} value={u}>{URGENCY_LABELS[u].text}</option>
                    ))}
                  </select>
                </SelectBox>
              </div>
            </form>
            <p role="status" aria-live="polite" className="text-sm text-slate-600">
              Mostrando {visible.length} de {counts.total} tareas.
            </p>
          </PlannerProgress>

          {visible.length === 0 ? <p>Ninguna tarea coincide con el filtro.</p> : null}

          {overdue.length > 0 ? (
            <section aria-labelledby={`${uid}-vencidas`} className="space-y-1 rounded-[18px] border border-warn bg-warn-soft p-5 shadow-sm lg:p-6">
              <h2 id={`${uid}-vencidas`} className="flex items-center gap-2 text-lg font-bold text-warn">
                <Icon name="alert" className="h-5 w-5 shrink-0" />
                Vencidas ({overdue.length})
              </h2>
              <ul className="rounded-xl bg-white px-4">{overdue.map(rowFor)}</ul>
            </section>
          ) : null}

          {phases.map((group) => {
            const allDone = group.items.every((i) => i.status === "done");
            const open = !folded.has(group.phase);
            const own = phaseProgress(items).find((p) => p.phase === group.phase);
            const listId = `${uid}-lista-${group.phase}`;
            return (
              <section key={group.phase} aria-labelledby={`${uid}-fase-${group.phase}`} className={`${CARD} space-y-1`}>
                <h2 id={`${uid}-fase-${group.phase}`} className="text-xl font-bold text-blue-950">
                  <button
                    type="button"
                    aria-expanded={open}
                    aria-controls={listId}
                    onClick={() =>
                      setFolded((current) => {
                        const next = new Set(current);
                        if (next.has(group.phase)) next.delete(group.phase);
                        else next.add(group.phase);
                        return next;
                      })
                    }
                    className="flex min-h-11 w-full items-center gap-3 rounded-lg text-left"
                  >
                    <span aria-hidden="true" className={`grid h-10 w-10 shrink-0 place-items-center rounded-full ${allDone ? "bg-ok-soft text-ok" : "bg-blue-100 text-blue-800"}`}>
                      <Icon name={allDone ? "check" : "calendar"} className="h-5 w-5" />
                    </span>
                    <span className="min-w-0 flex-1">{PHASE_LABELS[group.phase]}</span>
                    {own ? (
                      <span aria-hidden="true" className="text-sm font-normal text-slate-600">
                        {own.done} de {own.total}
                      </span>
                    ) : null}
                    <Icon name="chevron-down" className={`h-5 w-5 shrink-0 text-slate-600 ${open ? "rotate-180" : ""}`} />
                  </button>
                </h2>
                <ul id={listId} hidden={!open}>
                  {group.items.map(rowFor)}
                </ul>
              </section>
            );
          })}
        </div>

        <aside className="min-w-0 space-y-5">
          <ProfileSummaryCard moveId={moveId} profile={profile} step="planner" show="planner" />

          <section aria-labelledby={`${uid}-propia`} className={CARD}>
            <h2 id={`${uid}-propia`} className="flex items-center gap-3 text-lg font-bold text-blue-950">
              <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
                <Icon name="plus" className="h-5 w-5" />
              </span>
              Añadir una tarea propia
            </h2>
            <CustomItemForm moveDate={planner.move_date} pending={adding} error={customError} onSubmit={addCustom} />
          </section>
        </aside>
      </div>

      {confirm ? (
        <ConfirmDialog
          title="Confirmar los cambios"
          confirmLabel="Aplicar cambios"
          pendingLabel="Aplicando…"
          tone="primary"
          pending={pending}
          error={problem}
          onConfirm={apply}
          onCancel={() => {
            setConfirm(null);
            setProblem(null);
          }}
        >
          <p>{summaryText(confirm.summary)}</p>
        </ConfirmDialog>
      ) : null}
      {deleting ? (
        <ConfirmDialog
          title="Eliminar el planificador"
          confirmLabel="Eliminar"
          pending={pending}
          error={problem}
          onConfirm={removePlanner}
          onCancel={() => {
            setDeleting(false);
            setProblem(null);
          }}
        >
          <p>Se borrarán todas las tareas, tus notas y tus tareas propias de esta mudanza. No se puede deshacer.</p>
        </ConfirmDialog>
      ) : null}
    </div>
  );
}
