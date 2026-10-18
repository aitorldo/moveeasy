"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useMemo, useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { LiveStatus } from "@/components/live-status";
import { useApp } from "@/features/auth/session-context";
import { useResource } from "@/features/common/use-resource";
import { GuardedLink as Link, useUnsavedGuard } from "@/features/navigation/navigation-guard";
import { NameDialog } from "@/features/moves/name-dialog";
import { useProposals } from "@/features/proposals/proposal-context";
import { ApiError, GENERIC_MESSAGE } from "@/lib/api/errors";
import { ROOM_TYPES, type UpdateItemBody, type CatalogEntry, type Item, type ItemCategory, type RoomAnalysis, type RoomType } from "@/lib/api/types";
import {
  categoryLabel,
  FILTER_LABELS,
  filterGroups,
  NO_FILTERS,
  type ItemFilter,
} from "@/lib/inventory/items";
import { proposalFromAnalysis, type Custom } from "@/lib/inventory/proposal";
import type { SaveResult } from "@/lib/inventory/save";
import { plural, volumeLabel } from "@/lib/inventory/text";
import { warningMessage } from "@/lib/inventory/warnings";
import { ROOM_LABELS } from "@/lib/inventory/text";
import { createLastRoom } from "@/lib/rooms/last-room";
import { parseRoomTab, ROOM_TAB_LABELS, roomHref, type RoomTab } from "@/lib/rooms/tab";
import { AddItemDialog } from "./add-item-dialog";
import { AnalyzeRoomPanel } from "./analyze-room-panel";
import { EditItemDialog } from "./edit-item-dialog";
import { ItemGroups } from "./item-table";
import { ProposalPanel } from "./proposal-panel";
import { AssignDialog, CustomDialog } from "./resolve-dialogs";
import { panelId, RoomTabs, tabId } from "./room-tabs";
import { RoomSwitcher } from "./room-switcher";
import { useRoomDraft, type RoomState } from "./use-room-draft";
import { Icon } from "@/components/ui/icons";
import { EmptyState, ErrorBlock, LoadingBlock } from "@/components/state-blocks";

/**
 * Detalle de una habitación (spec 12 §8): conmutador de habitaciones, pestañas «Objetos» y «Analizar
 * con IA» (en la URL, `?tab=`), borrador recuperable de la propuesta y última habitación abierta.
 * Se remonta al cambiar de mudanza o de habitación, así que nada del estado local se arrastra.
 */
const FIELD = "block min-h-11 w-full rounded-xl border border-control-border bg-white px-3 py-2";
const ITEMS_CARD = "rounded-[18px] border border-line bg-white p-4 shadow-sm md:p-5";

export function RoomPage(props: { moveId: string; roomId: string }) {
  return <RoomScreen key={`${props.moveId}:${props.roomId}`} {...props} />;
}

function RoomScreen({ moveId, roomId }: { moveId: string; roomId: string }) {
  const { api } = useApp();
  const router = useRouter();
  const searchParams = useSearchParams();
  const urlTab = parseRoomTab(searchParams.get("tab"));
  const [tab, setTab] = useState<RoomTab>(urlTab);
  // La URL manda (atrás/adelante, enlaces): se sincroniza durante el render, no en un efecto
  const [seenUrlTab, setSeenUrlTab] = useState(urlTab);
  if (urlTab !== seenUrlTab) {
    setSeenUrlTab(urlTab);
    setTab(urlTab);
  }
  const tabsBase = useId();
  const room = useResource((signal) => api.getRoom(roomId, signal), roomId);
  const catalogRes = useResource((signal) => api.catalog(undefined, signal), "catalog");
  const [filters, setFilters] = useState(NO_FILTERS);
  const [status, setStatus] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Item | null>(null);
  const [deleting, setDeleting] = useState<Item | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [roomType, setRoomType] = useState<RoomType>("salon");
  const [deletingRoom, setDeletingRoom] = useState(false);
  const [pending, setPending] = useState(false);
  const [dialogError, setDialogError] = useState<string | null>(null);
  const proposals = useProposals();
  const proposal = proposals.get(roomId);
  const [report, setReport] = useState<SaveResult | null>(null);
  const [resolving, setResolving] = useState<{ item: Item; action: "assign" | "custom" } | null>(null);
  useUnsavedGuard(proposal.entries.length > 0); // aviso al salir con la propuesta sin guardar

  const gone = room.error?.code === "NOT_FOUND";
  // La habitación debe ser de ESTA mudanza: el id de la URL no es de confianza (A01)
  const foreign = room.data !== null && room.data.move_id !== moveId;
  const roomState: RoomState = gone || foreign ? "invalid" : room.data ? "ok" : "loading";
  const draft = useRoomDraft(moveId, roomId, roomState);

  useEffect(() => {
    if (!gone) return;
    createLastRoom().clear(moveId); // borrada (p. ej. desde otra pestaña): se descarta
    router.replace(`/moves/${encodeURIComponent(moveId)}/rooms?aviso=habitacion-borrada`);
  }, [gone, router, moveId]);

  // Última habitación abierta de esta mudanza (R8.3): solo conveniencia, validada al usarla
  useEffect(() => {
    if (roomState === "ok") createLastRoom().remember(moveId, roomId);
  }, [roomState, moveId, roomId]);

  const roomName = room.data?.name;
  useEffect(() => {
    if (roomName) document.title = `${roomName} · ${ROOM_TAB_LABELS[tab]}`; // R10.5
  }, [roomName, tab]);

  function selectTab(next: RoomTab) {
    setTab(next);
    const href = roomHref(moveId, roomId, next);
    if (href) router.replace(href, { scroll: false });
  }

  const catalog = useMemo(
    () => new Map<string, CatalogEntry>((catalogRes.data?.items ?? []).map((e) => [e.key, e])),
    [catalogRes.data],
  );
  const data = room.data;
  const visible = useMemo(() => (data ? filterGroups(data.groups, filters) : []), [data, filters]);

  if (gone) return <p role="status">Esta habitación ya no existe. Volviendo a la mudanza…</p>;
  if (room.loading && !data) {
    return (
      <LoadingBlock>Cargando la habitación…</LoadingBlock>
    );
  }
  if (!data) {
    return (
      <ErrorBlock message={room.error?.userMessage} onRetry={room.reload} />
    );
  }

  const shown = visible.reduce((n, g) => n + g.items.length, 0);
  const filtering = filters.text.trim() !== "" || filters.category !== "all" || filters.kind !== "all";
  const { totals } = data;

  async function onDeleteItem() {
    if (!deleting || pending) return;
    setPending(true);
    setDialogError(null);
    try {
      await api.deleteItem(deleting.id);
    } catch (e) {
      if (!(e instanceof ApiError && e.code === "NOT_FOUND")) {
        setDialogError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
        setPending(false);
        return;
      }
    }
    setStatus(`Objeto «${deleting.name}» borrado.`);
    setDeleting(null);
    setPending(false);
    room.reload();
  }

  async function onDeleteRoom() {
    if (pending) return;
    setPending(true);
    setDialogError(null);
    try {
      await api.deleteRoom(roomId);
    } catch (e) {
      if (!(e instanceof ApiError && e.code === "NOT_FOUND")) {
        setDialogError(e instanceof ApiError ? e.userMessage : GENERIC_MESSAGE);
        setPending(false);
        return;
      }
    }
    router.push(`/moves/${encodeURIComponent(moveId)}/rooms`);
  }

  async function resolveItem(item: Item, body: UpdateItemBody, done: string) {
    try {
      await api.updateItem(item.id, body);
      setStatus(done);
      setResolving(null);
      room.reload();
    } catch (e) {
      if (e instanceof ApiError && e.code === "NOT_FOUND") room.reload();
      throw e;
    }
  }

  return (
    <div className="space-y-5">
      <p>
        <Link
          href={`/moves/${encodeURIComponent(moveId)}/rooms`}
          className="inline-flex min-h-11 items-center text-sm text-slate-600 underline hover:text-blue-900"
        >
          ← Volver a la mudanza
        </Link>
      </p>
      <RoomSwitcher moveId={moveId} roomId={roomId} tab={tab} />
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
        <div className="min-w-0 space-y-1 max-sm:w-full">
          <h1 className="truncate text-3xl font-bold text-blue-950" title={data.name}>
            {data.name}
          </h1>
          <p className="text-slate-600">
            {ROOM_LABELS[data.room_type]} · {plural(totals.item_count, "objeto", "objetos")} ·{" "}
            <strong className="font-semibold">{volumeLabel(totals.total_volume_m3)}</strong>
            {totals.pending_review > 0 ? (
              <>
                {" "}
                ·{" "}
                <span className="font-semibold text-warn">
                  {plural(totals.pending_review, "objeto pendiente de revisión", "objetos pendientes de revisión")} (
                  {volumeLabel(totals.provisional_volume_m3)} provisionales)
                </span>
              </>
            ) : null}
          </p>
        </div>
        <div className="grid min-w-0 grid-cols-2 gap-3 max-sm:w-full sm:flex sm:flex-wrap [&>button]:inline-flex [&>button]:min-h-11 [&>button]:items-center [&>button]:justify-center [&>button]:gap-2 [&>button]:rounded-xl [&>button]:px-4 [&>button]:py-2 [&>button]:font-semibold">
          <button
            type="button"
            onClick={() => setAdding(true)}
            className="col-span-2 bg-blue-800 text-white hover:bg-blue-900"
          >
            <Icon name="plus" className="h-5 w-5" />
            Añadir objeto
          </button>
          <button
            type="button"
            onClick={() => {
              setRoomType(data.room_type);
              setRenaming(true);
            }}
            className="border border-control-border bg-white text-blue-950 hover:bg-blue-100"
          >
            <Icon name="pencil" className="h-5 w-5 shrink-0" />
            Renombrar habitación
          </button>
          <button
            type="button"
            onClick={() => {
              setDialogError(null);
              setDeletingRoom(true);
            }}
            className="border border-danger bg-white text-danger hover:bg-danger-soft"
          >
            <Icon name="trash" className="h-5 w-5 shrink-0" />
            Borrar habitación
          </button>
        </div>
      </header>
      <LiveStatus message={status} />

      {draft.offer ? (
        <div
          role="status"
          aria-label="Propuesta sin guardar"
          className="space-y-2 rounded-2xl border border-warn bg-warn-soft p-4 text-sm text-slate-900"
        >
          <p>
            <Icon name="alert" className="mr-1 inline-block h-4 w-4 align-text-bottom text-warn" />
            Hay una propuesta de IA sin guardar de esta habitación ({plural(draft.offer.entries.length, "objeto", "objetos")}).
            Puedes recuperarla sin volver a analizar la foto, así que no gasta cuota.
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                draft.recover();
                selectTab("analyze");
                setStatus("Propuesta recuperada (sin guardar).");
              }}
              className="min-h-11 rounded-xl bg-blue-800 px-4 py-2 font-semibold text-white hover:bg-blue-900"
            >
              Recuperar propuesta
            </button>
            <button
              type="button"
              onClick={draft.discard}
              className="min-h-11 rounded-xl border border-control-border bg-white px-4 py-2 font-semibold text-blue-950 hover:bg-blue-100"
            >
              Eliminar borrador
            </button>
          </div>
        </div>
      ) : null}

      {report ? (
        <section aria-labelledby="informe-titulo" className="space-y-2 rounded-2xl border border-ok bg-ok-soft p-4 text-sm">
          <h2 id="informe-titulo" className="font-semibold text-ok">
            Resultado del guardado
          </h2>
          <p>
            {plural(report.result.added, "objeto guardado", "objetos guardados")}
            {report.result.replaced > 0 ? `, ${plural(report.result.replaced, "objeto de la IA reemplazado", "objetos de la IA reemplazados")}` : ""}
            {report.result.kept_edited > 0 ? `, ${plural(report.result.kept_edited, "objeto editado respetado", "objetos editados respetados")}` : ""}.
          </p>
          {report.result.warnings.length > 0 ? (
            <ul className="list-disc pl-5 text-warn">
              {report.result.warnings.map((w) => (
                <li key={w}>Aviso: {warningMessage(w)}</li>
              ))}
            </ul>
          ) : null}
          {report.failed.length > 0 ? (
            <div role="alert" className="font-medium text-danger">
              <p>
                No se pudo marcar como personalizado: {report.failed.map((f) => f.name).join(", ")}. Se han guardado y siguen
                en «sin catalogar»: resuélvelos desde la lista.
              </p>
            </div>
          ) : null}
        </section>
      ) : null}

      <RoomTabs base={tabsBase} active={tab} onSelect={selectTab} proposalPending={proposal.entries.length > 0} />

      <div
        role="tabpanel"
        id={panelId(tabsBase, "objects")}
        aria-labelledby={tabId(tabsBase, "objects")}
        hidden={tab !== "objects"}
        className="space-y-6"
      >
      <form role="search" aria-label="Filtrar objetos" onSubmit={(e) => e.preventDefault()} className="grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-1">
          <label htmlFor="filtro-texto" className="block text-sm font-medium">
            Buscar por nombre
          </label>
          <div className="relative">
            <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-600" />
            <input
              id="filtro-texto"
              type="search"
              value={filters.text}
              onChange={(e) => setFilters({ ...filters, text: e.target.value })}
              className={`${FIELD} pl-10`}
            />
          </div>
        </div>
        <div className="space-y-1">
          <label htmlFor="filtro-categoria" className="block text-sm font-medium">
            Categoría
          </label>
          <div className="relative">
            <select
              id="filtro-categoria"
              value={filters.category}
              onChange={(e) => setFilters({ ...filters, category: e.target.value as ItemCategory | "all" })}
              className={`${FIELD} appearance-none pr-10`}
            >
              <option value="all">Todas</option>
              {data.groups.map((g) => (
                <option key={g.category} value={g.category}>
                  {categoryLabel(g.category)}
                </option>
              ))}
            </select>
            <Icon name="chevron-down" className="pointer-events-none absolute right-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-600" />
          </div>
        </div>
        <div className="space-y-1">
          <label htmlFor="filtro-tipo" className="block text-sm font-medium">
            Mostrar
          </label>
          <div className="relative">
            <select
              id="filtro-tipo"
              value={filters.kind}
              onChange={(e) => setFilters({ ...filters, kind: e.target.value as ItemFilter })}
              className={`${FIELD} appearance-none pr-10`}
            >
              {(Object.keys(FILTER_LABELS) as ItemFilter[]).map((k) => (
                <option key={k} value={k}>
                  {FILTER_LABELS[k]}
                </option>
              ))}
            </select>
            <Icon name="chevron-down" className="pointer-events-none absolute right-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-600" />
          </div>
        </div>
      </form>
      <p role="status" aria-live="polite" className="text-sm text-slate-600">
        {filtering ? `${plural(shown, "objeto coincide", "objetos coinciden")} con el filtro.` : ""}
      </p>

      {totals.item_count === 0 ? (
        <EmptyState
          art={
            <>
              <div aria-hidden="true" className="items-art-books h-24 w-[101px] max-sm:hidden" />
              <div aria-hidden="true" className="items-art-lamp h-24 w-[91px] max-sm:h-[72px] max-sm:w-[68px]" />
              <div aria-hidden="true" className="items-art-photo h-24 w-[88px] max-sm:h-[72px] max-sm:w-[66px]" />
            </>
          }
        >
          <p>Esta habitación aún no tiene objetos. Añade el primero.</p>
        </EmptyState>
      ) : shown === 0 ? (
        <p className={ITEMS_CARD}>Ningún objeto coincide con el filtro.</p>
      ) : (
        <div className={ITEMS_CARD}>
        <ItemGroups
          groups={visible}
          catalog={catalog}
          onEdit={setEditing}
          onDelete={(i) => {
            setDialogError(null);
            setDeleting(i);
          }}
          onResolve={(item, action) => {
            if (action === "discard") void resolveItem(item, { action: "discard" }, `Objeto «${item.name}» descartado.`);
            else setResolving({ item, action });
          }}
        />
        </div>
      )}

      </div>

      <div
        role="tabpanel"
        id={panelId(tabsBase, "analyze")}
        aria-labelledby={tabId(tabsBase, "analyze")}
        hidden={tab !== "analyze"}
        className="space-y-6"
      >
      <AnalyzeRoomPanel
        roomType={data.room_type}
        onAnalysis={(analysis: RoomAnalysis) => {
          proposals.append(roomId, proposalFromAnalysis(analysis, () => crypto.randomUUID()), analysis.warnings);
          setReport(null);
          setStatus(`Foto analizada: ${plural(analysis.items.length, "objeto añadido", "objetos añadidos")} a la propuesta (sin guardar).`);
        }}
      >
      {proposal.entries.length > 0 ? (
        <ProposalPanel
          roomId={roomId}
          entries={proposal.entries}
          warnings={proposal.warnings}
          catalog={catalog}
          onChange={(change) => proposals.update(roomId, change)}
          onDiscardAll={() => {
            proposals.clear(roomId);
            setStatus("Propuesta descartada.");
          }}
          onSaved={(saved) => {
            proposals.clear(roomId);
            setReport(saved);
            setStatus("Propuesta guardada en la habitación.");
            selectTab("objects"); // los objetos guardados se ven en la pestaña «Objetos»
            room.reload();
          }}
        />
      ) : null}
      </AnalyzeRoomPanel>

      </div>

      {adding ? (
        <AddItemDialog
          roomId={roomId}
          onClose={() => setAdding(false)}
          onAdded={(item) => {
            setStatus(`Objeto «${item.name}» añadido.`);
            setAdding(false);
            room.reload();
          }}
        />
      ) : null}
      {editing ? (
        <EditItemDialog
          item={editing}
          entry={editing.catalog_key ? catalog.get(editing.catalog_key) : undefined}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            setStatus(saved ? `Objeto «${saved.name}» guardado.` : "Sin cambios que guardar.");
            setEditing(null);
            if (saved) room.reload();
          }}
        />
      ) : null}
      {deleting ? (
        <ConfirmDialog
          title="Borrar objeto"
          confirmLabel="Borrar objeto"
          pending={pending}
          error={dialogError}
          onConfirm={() => void onDeleteItem()}
          onCancel={() => setDeleting(null)}
        >
          <p>
            Se borrará <strong>{deleting.name}</strong> de esta habitación.
          </p>
        </ConfirmDialog>
      ) : null}
      {resolving?.action === "assign" ? (
        <AssignDialog
          name={resolving.item.name}
          onClose={() => setResolving(null)}
          onAssign={(cat) =>
            resolveItem(resolving.item, { action: "assign_catalog", catalog_key: cat.key }, `Objeto «${cat.name}» asignado al catálogo.`)
          }
        />
      ) : null}
      {resolving?.action === "custom" ? (
        <CustomDialog
          initialName={resolving.item.name}
          onClose={() => setResolving(null)}
          onAccept={(c: Custom) =>
            resolveItem(
              resolving.item,
              {
                action: "accept_custom",
                name: c.name,
                fragile: c.fragile,
                boxable: c.boxable,
                ...(c.dimensions ? { dimensions_cm: c.dimensions } : { unit_volume_m3: c.unitVolume }),
              },
              `Objeto «${c.name}» aceptado como personalizado.`,
            )
          }
        />
      ) : null}
      {renaming ? (
        <NameDialog
          title="Renombrar habitación"
          helpId="room_name"
          label="Nombre de la habitación"
          initial={data.name}
          submitLabel="Guardar"
          onClose={() => setRenaming(false)}
          onSubmit={async (name) => {
            await api.updateRoom(roomId, { name, room_type: roomType });
            setStatus(`Habitación guardada como «${name}».`);
            setRenaming(false);
            room.reload();
          }}
        >
          <div className="space-y-1">
            <label htmlFor="edit-room-type" className="block text-sm font-medium">
              Tipo de habitación
            </label>
            <select
              id="edit-room-type"
              data-help-id="room_type"
              value={roomType}
              onChange={(e) => setRoomType(e.target.value as RoomType)}
              className="block rounded border border-slate-500 bg-white px-3 py-2"
            >
              {ROOM_TYPES.map((t) => (
                <option key={t} value={t}>
                  {ROOM_LABELS[t]}
                </option>
              ))}
            </select>
          </div>
        </NameDialog>
      ) : null}
      {deletingRoom ? (
        <ConfirmDialog
          title="Borrar habitación"
          confirmLabel="Borrar habitación"
          pending={pending}
          error={dialogError}
          onConfirm={() => void onDeleteRoom()}
          onCancel={() => setDeletingRoom(false)}
        >
          <p>
            Se borrará la habitación <strong>{data.name}</strong> con todos sus objetos. Esta acción no se puede deshacer.
          </p>
        </ConfirmDialog>
      ) : null}
    </div>
  );
}

