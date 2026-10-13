"use client";

import { useEffect, useId, useState } from "react";

import { Alert } from "@/components/form";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { LiveStatus } from "@/components/live-status";
import { useApp } from "@/features/auth/session-context";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { ApiError } from "@/lib/api/errors";
import type { MoveProfile, Planner, PlannerItem, PlannerItemPatch, PlannerPhase, PlannerStatus, PlannerSummary, PlannerUrgency } from "@/lib/api/types";
import { PLANNER_PHASES } from "@/lib/api/types";
import {
  applyFilters,
  computeCounts,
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

const select = "block w-full rounded border border-slate-500 bg-white px-3 py-2";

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
    <div className="space-y-6">
      <p>
        <Link href={`/moves/${encodeURIComponent(moveId)}/rooms`} className="text-blue-900 underline">
          ← Volver a la mudanza
        </Link>
      </p>
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">Planificador de la mudanza</h1>
        <p>
          {changed.includes("date") ? "Fecha con la que se calcularon las tareas" : "Fecha de la mudanza"}:{" "}
          <strong>{formatDate(planner.move_date)}</strong>
        </p>
      </header>

      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => setEditing((v) => !v)} aria-expanded={editing} className="rounded border border-blue-800 px-4 py-2 font-medium text-blue-900 hover:bg-blue-50">
          Cambiar datos del planificador
        </button>
        <button type="button" onClick={regenerate} disabled={pending} className="rounded border border-slate-600 px-4 py-2 hover:bg-slate-100 disabled:cursor-not-allowed">
          Actualizar con mi plan de cajas
        </button>
        <button type="button" onClick={() => setDeleting(true)} className="rounded border border-red-800 px-4 py-2 text-red-900 hover:bg-red-50">
          Eliminar planificador
        </button>
      </div>
      <p className="text-sm text-slate-700">
        «Actualizar con mi plan de cajas» añade las tareas que dependen de tus cajas (por ejemplo, protección para objetos
        frágiles) cuando ya las has calculado. Nunca toca lo que ya has marcado, omitido o reprogramado.
      </p>
      <LiveStatus message={status} />
      {!editing && !confirm ? <Alert>{problem}</Alert> : null}

      <ProfileSummaryCard moveId={moveId} profile={profile} step="planner" show="planner" />
      <SharedChangedNotice changed={changed} pending={pending} onReview={() => void reviewShared()} />

      {editing ? (
        <section aria-labelledby={`${uid}-editar`} className="space-y-3 rounded border border-slate-300 bg-white p-4">
          <h2 id={`${uid}-editar`} className="text-xl font-bold">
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

      <PlannerProgress items={items} />

      <form role="search" aria-label="Filtrar tareas" onSubmit={(e) => e.preventDefault()} className="grid gap-3 sm:grid-cols-3">
        <div className="space-y-1">
          <label htmlFor={`${uid}-f-fase`} className="block text-sm font-medium">Fase</label>
          <select id={`${uid}-f-fase`} className={select} value={filters.phase} onChange={(e) => setFilters({ ...filters, phase: e.target.value as PlannerPhase | "all" })}>
            <option value="all">Todas</option>
            {PLANNER_PHASES.map((p) => (
              <option key={p} value={p}>{PHASE_LABELS[p]}</option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor={`${uid}-f-estado`} className="block text-sm font-medium">Estado</label>
          <select id={`${uid}-f-estado`} className={select} value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value as PlannerStatus | "all" })}>
            <option value="all">Todos</option>
            {(Object.keys(STATUS_LABELS) as PlannerStatus[]).map((s) => (
              <option key={s} value={s}>{STATUS_LABELS[s]}</option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor={`${uid}-f-urgencia`} className="block text-sm font-medium">Urgencia</label>
          <select id={`${uid}-f-urgencia`} className={select} value={filters.urgency} onChange={(e) => setFilters({ ...filters, urgency: e.target.value as PlannerUrgency | "all" })}>
            <option value="all">Todas</option>
            {(Object.keys(URGENCY_LABELS) as PlannerUrgency[]).map((u) => (
              <option key={u} value={u}>{URGENCY_LABELS[u].text}</option>
            ))}
          </select>
        </div>
      </form>
      <p role="status" aria-live="polite" className="text-sm text-slate-700">
        Mostrando {visible.length} de {counts.total} tareas.
      </p>

      {visible.length === 0 ? <p>Ninguna tarea coincide con el filtro.</p> : null}

      {overdue.length > 0 ? (
        <section aria-labelledby={`${uid}-vencidas`} className="space-y-2 rounded border-2 border-red-800 bg-red-50 p-3">
          <h2 id={`${uid}-vencidas`} className="text-xl font-bold text-red-900">
            <span aria-hidden="true">⚠ </span>Vencidas ({overdue.length})
          </h2>
          <ul className="space-y-2">{overdue.map(rowFor)}</ul>
        </section>
      ) : null}

      {phases.map((group) => (
        <section key={group.phase} aria-labelledby={`${uid}-fase-${group.phase}`} className="space-y-2">
          <h2 id={`${uid}-fase-${group.phase}`} className="text-xl font-bold">
            {PHASE_LABELS[group.phase]}
          </h2>
          <ul className="space-y-2">{group.items.map(rowFor)}</ul>
        </section>
      ))}

      <section aria-labelledby={`${uid}-propia`} className="space-y-3 rounded border border-slate-300 bg-white p-4">
        <h2 id={`${uid}-propia`} className="text-xl font-bold">
          Añadir una tarea propia
        </h2>
        <CustomItemForm moveDate={planner.move_date} pending={adding} error={customError} onSubmit={addCustom} />
      </section>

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
