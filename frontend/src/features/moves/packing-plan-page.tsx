"use client";

import { useMemo, useState, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/ui/icons";
import { SegmentedRadios } from "@/features/profile/segmented-radios";
import { MoveNotFound } from "@/features/navigation/move-not-found";
import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import { useApp } from "@/features/auth/session-context";
import { useResource } from "@/features/common/use-resource";
import { CONTENT_LEVELS, type ContentLevel, type PlanBox, type RoomPlan } from "@/lib/api/types";
import {
  BOX_SIZES,
  boxLabel,
  exceeding,
  fillState,
  fillText,
  kindLabel,
  MATERIAL_LABELS,
  NO_PLAN_FILTERS,
  outsideReason,
  outsideTotal,
  SIZE_LABELS,
  SIZE_PLURAL,
  visibleRooms,
  type BoxSizeKey,
  type PlanFilters,
} from "@/lib/inventory/plan";
import { plural } from "@/lib/inventory/text";
import { warningMessage } from "@/lib/inventory/warnings";
import { DecorativeImage } from "@/components/ui/decorative-image";
import { materialRenderFor } from "@/lib/inventory/material-image";
import { BoxDetailDialog } from "./box-detail-dialog";
import { BoxLabelsDownload } from "./box-labels-download";

const LEVEL_LABELS: Record<ContentLevel, string> = { minimalista: "Minimalista", normal: "Normal", abundante: "Abundante" };
const FIELD = "block min-h-11 w-full appearance-none rounded-xl border border-control-border bg-white py-2 pl-3 pr-10 text-blue-950";
const BTN_SECONDARY = "min-h-11 rounded-xl border border-control-border bg-white px-4 py-2 font-semibold text-blue-950 hover:bg-blue-100";
const EST_CELL = "py-2 pr-3 max-md:block max-md:py-1 max-md:pr-0 max-md:before:block max-md:before:text-xs max-md:before:font-medium max-md:before:text-slate-600 max-md:before:content-[attr(data-label)]";
type SummaryView = "resumen" | "detallado";
const VIEW_OPTIONS: readonly { value: SummaryView; label: string }[] = [
  { value: "resumen", label: "Resumen" },
  { value: "detallado", label: "Detallado" },
];

/** Select nativo con `chevron-down` (el control de siempre, solo cambia el aspecto). */
function SelectBox({ children }: { children: ReactNode }) {
  return (
    <div className="relative">
      {children}
      <Icon name="chevron-down" className="pointer-events-none absolute right-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-600" />
    </div>
  );
}

/** Tarjeta del resumen: círculo `brand-soft` con icono, etiqueta pequeña y cifra grande. */
function StatCard({ icon, label, children }: { icon: IconName; label: string; children: ReactNode }) {
  return (
    <li className="flex min-w-0 items-center gap-3 rounded-2xl border border-line bg-white p-4">
      <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800 max-sm:h-8 max-sm:w-8">
        <Icon name={icon} className="h-5 w-5 max-sm:h-4 max-sm:w-4" />
      </span>
      <p className="min-w-0">
        <span className="block text-sm text-slate-600">{label}</span>
        <strong className="block text-2xl font-semibold text-blue-950">{children}</strong>
      </p>
    </li>
  );
}

const UNIT_LABELS: Record<string, string> = { rollo: "rollo(s)", unidad: "unidad(es)", kg: "kg" };

function RoomSection({ room, boxes, showOutside, onDetail }: { room: RoomPlan; boxes: PlanBox[]; showOutside: boolean; onDetail: (box: PlanBox) => void }) {
  const titleId = `plan-${room.room_id}`;
  const exceeds = exceeding(room.estimated_content);
  return (
    <section aria-labelledby={titleId} className="space-y-4 rounded-[18px] border border-line bg-white p-5 shadow-sm lg:p-6">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h2 id={titleId} className="flex min-w-0 items-center gap-3 text-xl font-bold text-blue-950">
          <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
            <Icon name="box" className="h-5 w-5" />
          </span>
          <span className="min-w-0 break-words">{room.name}</span>
        </h2>
        <p className="text-sm text-slate-600">
          {BOX_SIZES.map((s) => `${SIZE_PLURAL[s]}: ${room.boxes_by_size[s]}`).join(" · ")} · Delicadas: {room.fragile_boxes}
        </p>
      </div>
      {boxes.length > 0 ? (
        <ul aria-label={`Cajas de ${room.name}`} className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(17.5rem,1fr))]">
          {boxes.map((box) => (
            <li key={box.id} className="relative min-w-0 space-y-2 rounded-[14px] border border-line bg-white p-3.5 hover:border-blue-300 hover:shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                <p className="flex min-w-0 items-center gap-2 font-semibold text-blue-950">
                  <span aria-hidden="true" className="grid h-[34px] w-[34px] shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
                    <Icon name="box" className="h-[18px] w-[18px]" />
                  </span>
                  {boxLabel(box)}
                </p>
                {box.fragile ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-warn-soft px-2.5 py-0.5 text-xs font-semibold text-warn">
                    <Icon name="fragile" className="h-3.5 w-3.5" />
                    Delicada
                  </span>
                ) : null}
              </div>
              <div className="space-y-1.5">
                <p className="flex items-baseline justify-between gap-2 text-sm">
                  <span className="text-slate-600">Llenado</span>
                  <span className="font-semibold text-blue-950">
                    {fillText(box.fill_percent)} · {fillState(box.fill_percent)}
                  </span>
                </p>
                <meter min={0} max={100} value={Number(box.fill_percent)} aria-label={`Llenado de ${boxLabel(box)}`} className="fill-meter" />
              </div>
              <p className="text-sm text-slate-600">
                {plural(box.contents.length, "línea", "líneas")}
                {box.has_provisional ? " · provisional" : ""}
              </p>
              <button
                type="button"
                onClick={() => onDetail(box)}
                aria-label={`Ver detalle de ${boxLabel(box)} de ${room.name}`}
                className="inline-flex min-h-11 items-center gap-1 rounded-lg text-sm font-semibold text-blue-800 after:absolute after:inset-0 after:rounded-[14px] after:content-[''] hover:text-blue-900 hover:underline"
              >
                Ver detalle
                <Icon name="chevron-right" className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p>Esta habitación no necesita cajas.</p>
      )}

      {showOutside && room.outside_boxes.length > 0 ? (
        <section aria-labelledby={`${titleId}-fuera`} className="space-y-1 border-t border-line pt-3">
          <h3 id={`${titleId}-fuera`} className="font-semibold text-blue-950">
            Objetos fuera de cajas
          </h3>
          <ul className="list-disc pl-5 text-sm text-slate-700">
            {room.outside_boxes.map((o) => (
              <li key={o.item_id}>
                <strong className="text-slate-900">{o.name}</strong> (×{o.quantity}): {outsideReason(o.reason)}
                {o.provisional ? " · provisional" : ""}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {showOutside && room.estimated_content.length > 0 ? (
        <details className="rounded-xl border border-line bg-slate-50 p-3">
          <summary className="min-h-11 cursor-pointer py-2 font-semibold text-blue-950">Contenido estimado de {room.name}</summary>
          {exceeds.length > 0 ? (
            <p role="note" className="mt-2 text-sm font-medium text-warn">
              Tu inventario supera la estimación en: {exceeds.map((l) => kindLabel(l.kind)).join(", ")}.
            </p>
          ) : null}
          <div className="mt-2">
            <table className="w-full border-collapse text-left text-sm md:table-fixed">
              <caption className="sr-only">Contenido estimado de {room.name}</caption>
              <thead className="max-md:sr-only">
                <tr className="border-b border-line text-xs uppercase tracking-wide text-slate-600">
                  <th scope="col" className="py-2 pr-3 font-semibold">Tipo</th>
                  <th scope="col" className="py-2 pr-3 font-semibold">Estimado</th>
                  <th scope="col" className="py-2 pr-3 font-semibold">Inventariado</th>
                  <th scope="col" className="py-2 pr-3 font-semibold">Restante</th>
                  <th scope="col" className="py-2 font-semibold">Estado</th>
                </tr>
              </thead>
              <tbody className="max-md:block">
                {room.estimated_content.map((l) => (
                  <tr key={l.kind} className="border-b border-line align-top max-md:mb-3 max-md:block max-md:rounded-xl max-md:border max-md:bg-white max-md:p-3">
                    <th scope="row" className="py-2 pr-3 font-semibold text-blue-950 max-md:block max-md:py-0">{kindLabel(l.kind)}</th>
                    <td data-label="Estimado" className={EST_CELL}>{l.estimated_volume_m3} m³</td>
                    <td data-label="Inventariado" className={EST_CELL}>{l.inventoried_volume_m3} m³</td>
                    <td data-label="Restante" className={EST_CELL}>{l.remaining_volume_m3} m³</td>
                    <td data-label="Estado" className="py-2 max-md:block max-md:py-1 max-md:before:block max-md:before:text-xs max-md:before:font-medium max-md:before:text-slate-600 max-md:before:content-[attr(data-label)]">
                      {l.note}
                      {l.inventory_exceeds_estimate ? " · tu inventario supera la estimación" : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}
    </section>
  );
}

/** Plan de cajas de una mudanza: resumen, materiales, filtros, cajas con llenado y detalle. */
export function PackingPlanPage({ moveId }: { moveId: string }) {
  const { api } = useApp();
  const [level, setLevel] = useState<ContentLevel>("normal");
  const plan = useResource((signal) => api.packingPlan(moveId, level, signal), `${moveId}:${level}`);
  const [filters, setFilters] = useState<PlanFilters>(NO_PLAN_FILTERS);
  const [view, setView] = useState<SummaryView>("detallado");
  const [detail, setDetail] = useState<{ box: PlanBox; room: string } | null>(null);

  const data = plan.data;
  const visible = useMemo(() => (data ? visibleRooms(data.rooms, filters) : []), [data, filters]);

  if (plan.error?.code === "NOT_FOUND") return <MoveNotFound />;
  if (plan.loading && !data) {
    return (
      <p role="status" className="text-slate-600">
        Calculando el plan de cajas…
      </p>
    );
  }
  if (!data) {
    return (
      <div className="space-y-2">
        <p role="alert" className="font-medium text-danger">
          {plan.error?.userMessage}
        </p>
        <button type="button" onClick={plan.reload} className={BTN_SECONDARY}>
          Reintentar
        </button>
      </div>
    );
  }

  const shownBoxes = visible.reduce((n, v) => n + v.boxes.length, 0);
  const filtering = filters.roomId !== "all" || filters.size !== "all" || filters.fragileOnly;
  const empty = data.rooms.length === 0;
  const moveHref = `/moves/${encodeURIComponent(moveId)}/rooms`;
  const toBuy = BOX_SIZES.reduce((n, size) => n + data.boxes_to_buy[size], 0);
  const outside = outsideTotal(data.rooms);

  return (
    <div className="space-y-5">
      <p>
        <Link href={moveHref} className="inline-flex min-h-11 items-center text-blue-900 underline">
          ← Volver a la mudanza
        </Link>
      </p>
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
        <div className="min-w-0 space-y-1">
          <h1 className="text-3xl font-bold text-blue-950">Plan de cajas</h1>
          <p className="text-sm text-slate-600">
            Se calcula a partir de tu inventario cada vez que entras: no se guarda. Versión de reglas {data.rules_version}.
          </p>
        </div>
        <div className="flex min-w-0 flex-wrap items-start gap-3 max-sm:w-full max-sm:flex-col">
          <div className="space-y-1 max-sm:w-full sm:w-56">
            <label htmlFor="nivel" className="block text-sm font-medium text-blue-950">
              Nivel de contenido
            </label>
            <SelectBox>
              <select id="nivel" data-help-id="plan_content_level" value={level} onChange={(e) => setLevel(e.target.value as ContentLevel)} className={FIELD}>
                {CONTENT_LEVELS.map((l) => (
                  <option key={l} value={l}>
                    {LEVEL_LABELS[l]}
                  </option>
                ))}
              </select>
            </SelectBox>
          </div>
          <div role="radiogroup" aria-labelledby="vista-titulo" className="space-y-1 max-sm:w-full">
            <p id="vista-titulo" className="text-sm font-medium text-blue-950">
              Detalle del resumen
            </p>
            <SegmentedRadios name="vista-resumen" options={VIEW_OPTIONS} value={view} onChange={setView} />
          </div>
        </div>
        <p className="w-full text-sm text-slate-600">Solo afecta al contenido estimado, no a los objetos que has inventariado.</p>
      </header>

      {data.provisional.count > 0 ? (
        <p role="note" className="flex items-start gap-3 rounded-2xl bg-warn-soft p-4 text-sm font-medium text-warn">
          <Icon name="alert" className="mt-0.5 h-5 w-5 shrink-0" />
          <span>
            El plan incluye {plural(data.provisional.count, "objeto pendiente de revisión", "objetos pendientes de revisión")} (
            {data.provisional.volume_m3} m³) como provisional{data.provisional.count === 1 ? "" : "es"}. Revísalo{data.provisional.count === 1 ? "" : "s"} para afinar el plan.
          </span>
        </p>
      ) : null}
      {data.warnings.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5 text-sm text-warn">
          {data.warnings.map((w) => (
            <li key={w}>Aviso: {warningMessage(w)}</li>
          ))}
        </ul>
      ) : null}

      {empty ? (
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-2xl border border-line bg-white p-5">
          <DecorativeImage name="empty-state" width={160} height={128} className="h-32 w-40 shrink-0 object-contain" />
          <p>
            Aún no hay objetos para encajar.{" "}
            <Link href={moveHref} className="text-blue-900 underline">
              Añade objetos a las habitaciones
            </Link>
            .
          </p>
        </div>
      ) : (
        <>
          <section aria-labelledby="resumen-titulo" className="space-y-3">
            <h2 id="resumen-titulo" className="sr-only">
              Resumen
            </h2>
            <ul className="grid grid-cols-2 gap-3 lg:grid-cols-[repeat(auto-fit,minmax(0,1fr))]">
              <StatCard icon="box" label="A comprar (con margen)">
                {toBuy}
              </StatCard>
              <StatCard icon="cube" label={BOX_SIZES.slice().reverse().map((s) => SIZE_PLURAL[s]).join(" · ")}>
                {BOX_SIZES.slice().reverse().map((s) => data.boxes_to_buy[s]).join(" · ")}
              </StatCard>
              <StatCard icon="fragile" label="Cajas delicadas">
                {data.fragile_boxes}
              </StatCard>
              {outside > 0 ? (
                <StatCard icon="sofa" label="Objetos fuera de cajas">
                  {outside}
                </StatCard>
              ) : null}
            </ul>
            {view === "detallado" ? (
              <div className="space-y-3 rounded-2xl border border-line bg-white p-4">
                <table className="w-full max-w-lg border-collapse text-left text-sm">
                  <caption className="pb-1 text-left font-semibold text-blue-950">Cajas</caption>
                  <thead>
                    <tr className="border-b border-line text-xs uppercase tracking-wide text-slate-600">
                      <th scope="col" className="py-1 pr-3 font-semibold">Tamaño</th>
                      <th scope="col" className="py-1 pr-3 font-semibold">Necesarias</th>
                      <th scope="col" className="py-1 font-semibold">A comprar (con margen)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {BOX_SIZES.map((size: BoxSizeKey) => (
                      <tr key={size} className="border-b border-line">
                        <th scope="row" className="py-1.5 pr-3 font-semibold text-blue-950">{SIZE_PLURAL[size]}</th>
                        <td className="py-1.5 pr-3">{data.boxes_planned[size]}</td>
                        <td className="py-1.5">{data.boxes_to_buy[size]}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="text-sm text-slate-700">
                  Volumen total: <strong className="text-blue-950">{data.total_volume_m3} m³</strong> (muebles y objetos fuera de cajas: {data.furniture_volume_m3} m³ · cajas:{" "}
                  {data.boxed_volume_m3} m³)
                </p>
              </div>
            ) : null}
          </section>

          <BoxLabelsDownload moveId={moveId} rooms={data.rooms} contentLevel={level} />

          <form role="search" aria-label="Filtrar cajas" onSubmit={(e) => e.preventDefault()} className="grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] md:items-end">
            <div className="space-y-1">
              <label htmlFor="f-hab" className="block text-sm font-medium text-blue-950">Habitación</label>
              <SelectBox>
                <select id="f-hab" data-help-id="plan_filter_room" value={filters.roomId} onChange={(e) => setFilters({ ...filters, roomId: e.target.value })} className={FIELD}>
                  <option value="all">Todas</option>
                  {data.rooms.map((r) => (
                    <option key={r.room_id} value={r.room_id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </SelectBox>
            </div>
            <div className="space-y-1">
              <label htmlFor="f-tam" className="block text-sm font-medium text-blue-950">Tamaño</label>
              <SelectBox>
                <select id="f-tam" data-help-id="plan_filter_size" value={filters.size} onChange={(e) => setFilters({ ...filters, size: e.target.value as BoxSizeKey | "all" })} className={FIELD}>
                  <option value="all">Todos</option>
                  {BOX_SIZES.map((s) => (
                    <option key={s} value={s}>
                      {SIZE_LABELS[s]}
                    </option>
                  ))}
                </select>
              </SelectBox>
            </div>
            <label className="group relative inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-full border border-control-border bg-white px-4 font-semibold text-blue-950 hover:bg-blue-100 has-[:checked]:border-blue-800 has-[:checked]:bg-blue-100 has-[:checked]:text-blue-900 has-[:focus-visible]:outline-[3px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-blue-900">
              <input type="checkbox" data-help-id="plan_only_fragile" checked={filters.fragileOnly} onChange={(e) => setFilters({ ...filters, fragileOnly: e.target.checked })} className="absolute inset-0 m-0 h-full w-full cursor-pointer opacity-0" />
              <Icon name="fragile" className="h-5 w-5 shrink-0" />
              Solo delicadas
            </label>
          </form>
          <p role="status" aria-live="polite" className="text-sm text-slate-600">
            {filtering ? `${plural(shownBoxes, "caja coincide", "cajas coinciden")} con el filtro.` : ""}
          </p>

          {visible.length === 0 ? (
            <p>Ninguna caja coincide con el filtro.</p>
          ) : (
            visible.map((v) => (
              <RoomSection key={v.room.room_id} room={v.room} boxes={v.boxes} showOutside={v.showOutside} onDetail={(box) => setDetail({ box, room: v.room.name })} />
            ))
          )}

          {data.materials.length > 0 ? (
            <section aria-labelledby="materiales-titulo" className="space-y-3 rounded-[18px] border border-line bg-white p-5 shadow-sm">
              <h2 id="materiales-titulo" className="flex items-center gap-3 text-lg font-bold text-blue-950">
                <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-blue-800">
                  <Icon name="tag" className="h-5 w-5" />
                </span>
                Materiales de embalaje
              </h2>
              <ul className="grid gap-x-8 sm:grid-cols-2 lg:grid-cols-[repeat(auto-fill,minmax(15rem,1fr))]">
                {data.materials.map((m) => {
                  const render = materialRenderFor(m.material);
                  return (
                    <li key={m.material} className="flex min-w-0 items-center gap-3 border-t border-line py-2">
                      {render ? (
                        <DecorativeImage name={render} width={52} height={44} className="h-11 w-[3.25rem] shrink-0 object-contain max-sm:h-10 max-sm:w-11" />
                      ) : (
                        <span aria-hidden="true" className="grid h-11 w-[3.25rem] shrink-0 place-items-center max-sm:h-10 max-sm:w-11">
                          <span className="grid h-9 w-9 place-items-center rounded-full bg-blue-100 text-blue-800">
                            <Icon name="tag" className="h-5 w-5" />
                          </span>
                        </span>
                      )}
                      <span className="min-w-0 flex-1 font-semibold text-slate-900">{MATERIAL_LABELS[m.material] ?? m.material}</span>
                      <span className="shrink-0 font-semibold text-blue-950">
                        {m.quantity} {UNIT_LABELS[m.unit] ?? m.unit}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </section>
          ) : null}
        </>
      )}

      {data.omitted_rooms.length > 0 ? (
        <p className="text-sm text-slate-600">
          Habitaciones sin objetos (no se incluyen en el plan): {data.omitted_rooms.map((r) => r.name).join(", ")}.
        </p>
      ) : null}

      {detail ? <BoxDetailDialog box={detail.box} roomName={detail.room} onClose={() => setDetail(null)} /> : null}
    </div>
  );
}
