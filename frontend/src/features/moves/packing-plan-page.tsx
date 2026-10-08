"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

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
import { MATERIAL_LABELS } from "@/features/packing/packing-result";
import { BoxDetailDialog } from "./box-detail-dialog";
import { BoxLabelsDownload } from "./box-labels-download";

const LEVEL_LABELS: Record<ContentLevel, string> = { minimalista: "Minimalista", normal: "Normal", abundante: "Abundante" };
const UNIT_LABELS: Record<string, string> = { rollo: "rollo(s)", unidad: "unidad(es)", kg: "kg" };

function RoomSection({ room, boxes, showOutside, onDetail }: { room: RoomPlan; boxes: PlanBox[]; showOutside: boolean; onDetail: (box: PlanBox) => void }) {
  const titleId = `plan-${room.room_id}`;
  const exceeds = exceeding(room.estimated_content);
  return (
    <section aria-labelledby={titleId} className="space-y-3">
      <h2 id={titleId} className="text-xl font-bold">
        {room.name}
      </h2>
      <p className="text-sm text-slate-700">
        {BOX_SIZES.map((s) => `${SIZE_PLURAL[s]}: ${room.boxes_by_size[s]}`).join(" · ")} · Delicadas: {room.fragile_boxes}
      </p>
      {boxes.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[40rem] border-collapse text-left text-sm">
            <caption className="sr-only">Cajas de {room.name}</caption>
            <thead>
              <tr className="border-b border-slate-400">
                <th scope="col" className="py-2 pr-3">Caja</th>
                <th scope="col" className="py-2 pr-3">Llenado</th>
                <th scope="col" className="py-2 pr-3">Delicada</th>
                <th scope="col" className="py-2 pr-3">Contenido</th>
                <th scope="col" className="py-2">Detalle</th>
              </tr>
            </thead>
            <tbody>
              {boxes.map((box) => (
                <tr key={box.id} className="border-b border-slate-200 align-top">
                  <th scope="row" className="py-2 pr-3 font-medium">
                    {boxLabel(box)}
                  </th>
                  <td className="py-2 pr-3">
                    <meter min={0} max={100} value={Number(box.fill_percent)} aria-label={`Llenado de ${boxLabel(box)}`} className="h-3 w-24 align-middle" />{" "}
                    {fillText(box.fill_percent)} · {fillState(box.fill_percent)}
                  </td>
                  <td className="py-2 pr-3">{box.fragile ? "Delicada" : "No"}</td>
                  <td className="py-2 pr-3">
                    {plural(box.contents.length, "línea", "líneas")}
                    {box.has_provisional ? " · provisional" : ""}
                  </td>
                  <td className="py-2">
                    <button type="button" onClick={() => onDetail(box)} aria-label={`Ver detalle de ${boxLabel(box)} de ${room.name}`} className="rounded border border-slate-600 px-2 py-1 hover:bg-slate-100">
                      Ver detalle
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>Esta habitación no necesita cajas.</p>
      )}

      {showOutside && room.outside_boxes.length > 0 ? (
        <section aria-labelledby={`${titleId}-fuera`} className="space-y-1">
          <h3 id={`${titleId}-fuera`} className="font-semibold">
            Objetos fuera de cajas
          </h3>
          <ul className="list-disc pl-5 text-sm">
            {room.outside_boxes.map((o) => (
              <li key={o.item_id}>
                <strong>{o.name}</strong> (×{o.quantity}): {outsideReason(o.reason)}
                {o.provisional ? " · provisional" : ""}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {showOutside && room.estimated_content.length > 0 ? (
        <details className="rounded border border-slate-300 bg-white p-3">
          <summary className="cursor-pointer font-medium">Contenido estimado de {room.name}</summary>
          {exceeds.length > 0 ? (
            <p role="note" className="mt-2 text-sm font-medium text-amber-900">
              Tu inventario supera la estimación en: {exceeds.map((l) => kindLabel(l.kind)).join(", ")}.
            </p>
          ) : null}
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[36rem] border-collapse text-left text-sm">
              <caption className="sr-only">Contenido estimado de {room.name}</caption>
              <thead>
                <tr className="border-b border-slate-400">
                  <th scope="col" className="py-2 pr-3">Tipo</th>
                  <th scope="col" className="py-2 pr-3">Estimado</th>
                  <th scope="col" className="py-2 pr-3">Inventariado</th>
                  <th scope="col" className="py-2 pr-3">Restante</th>
                  <th scope="col" className="py-2">Estado</th>
                </tr>
              </thead>
              <tbody>
                {room.estimated_content.map((l) => (
                  <tr key={l.kind} className="border-b border-slate-200 align-top">
                    <th scope="row" className="py-2 pr-3 font-medium">{kindLabel(l.kind)}</th>
                    <td className="py-2 pr-3">{l.estimated_volume_m3} m³</td>
                    <td className="py-2 pr-3">{l.inventoried_volume_m3} m³</td>
                    <td className="py-2 pr-3">{l.remaining_volume_m3} m³</td>
                    <td className="py-2">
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
  const router = useRouter();
  const [level, setLevel] = useState<ContentLevel>("normal");
  const plan = useResource((signal) => api.packingPlan(moveId, level, signal), `${moveId}:${level}`);
  const [filters, setFilters] = useState<PlanFilters>(NO_PLAN_FILTERS);
  const [detail, setDetail] = useState<{ box: PlanBox; room: string } | null>(null);

  const gone = plan.error?.code === "NOT_FOUND";
  useEffect(() => {
    if (gone) router.replace("/moves");
  }, [gone, router]);

  const data = plan.data;
  const visible = useMemo(() => (data ? visibleRooms(data.rooms, filters) : []), [data, filters]);

  if (gone) return <p role="status">Esta mudanza ya no existe. Volviendo a tus mudanzas…</p>;
  if (plan.loading && !data) {
    return (
      <p role="status" className="text-slate-700">
        Calculando el plan de cajas…
      </p>
    );
  }
  if (!data) {
    return (
      <div className="space-y-2">
        <p role="alert" className="font-medium text-red-800">
          {plan.error?.userMessage}
        </p>
        <button type="button" onClick={plan.reload} className="rounded border border-slate-600 px-3 py-1">
          Reintentar
        </button>
      </div>
    );
  }

  const shownBoxes = visible.reduce((n, v) => n + v.boxes.length, 0);
  const filtering = filters.roomId !== "all" || filters.size !== "all" || filters.fragileOnly;
  const empty = data.rooms.length === 0;
  const moveHref = `/moves/${encodeURIComponent(moveId)}`;

  return (
    <div className="space-y-6">
      <p>
        <Link href={moveHref} className="text-blue-900 underline">
          ← Volver a la mudanza
        </Link>
      </p>
      <h1 className="text-2xl font-bold">Plan de cajas</h1>
      <p className="text-sm text-slate-700">
        Se calcula a partir de tu inventario cada vez que entras: no se guarda. Versión de reglas {data.rules_version}.
      </p>

      <div className="space-y-1">
        <label htmlFor="nivel" className="block text-sm font-medium">
          Nivel de contenido
        </label>
        <select
          id="nivel"
          data-help-id="plan_content_level"
          value={level}
          onChange={(e) => setLevel(e.target.value as ContentLevel)}
          className="block rounded border border-slate-500 bg-white px-3 py-2"
        >
          {CONTENT_LEVELS.map((l) => (
            <option key={l} value={l}>
              {LEVEL_LABELS[l]}
            </option>
          ))}
        </select>
        <p className="text-sm text-slate-700">Solo afecta al contenido estimado, no a los objetos que has inventariado.</p>
      </div>

      {data.provisional.count > 0 ? (
        <p role="note" className="rounded border border-amber-800 bg-amber-50 p-3 text-sm font-medium text-amber-950">
          El plan incluye {plural(data.provisional.count, "objeto pendiente de revisión", "objetos pendientes de revisión")} (
          {data.provisional.volume_m3} m³) como provisional{data.provisional.count === 1 ? "" : "es"}. Revísalo{data.provisional.count === 1 ? "" : "s"} para afinar el plan.
        </p>
      ) : null}
      {data.warnings.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5 text-sm text-amber-900">
          {data.warnings.map((w) => (
            <li key={w}>Aviso: {warningMessage(w)}</li>
          ))}
        </ul>
      ) : null}

      {empty ? (
        <p>
          Aún no hay objetos para encajar.{" "}
          <Link href={moveHref} className="text-blue-900 underline">
            Añade objetos a las habitaciones
          </Link>
          .
        </p>
      ) : (
        <>
          <section aria-labelledby="resumen-titulo" className="space-y-4">
            <h2 id="resumen-titulo" className="text-xl font-bold">
              Resumen
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full max-w-lg border-collapse text-left text-sm">
                <caption className="pb-1 text-left font-semibold">Cajas</caption>
                <thead>
                  <tr className="border-b border-slate-400">
                    <th scope="col" className="py-1 pr-3">Tamaño</th>
                    <th scope="col" className="py-1 pr-3">Necesarias</th>
                    <th scope="col" className="py-1">A comprar (con margen)</th>
                  </tr>
                </thead>
                <tbody>
                  {BOX_SIZES.map((size: BoxSizeKey) => (
                    <tr key={size} className="border-b border-slate-200">
                      <th scope="row" className="py-1 pr-3 font-medium">{SIZE_PLURAL[size]}</th>
                      <td className="py-1 pr-3">{data.boxes_planned[size]}</td>
                      <td className="py-1">{data.boxes_to_buy[size]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <ul className="space-y-0.5 text-sm">
              <li>Cajas delicadas: {data.fragile_boxes}</li>
              <li>
                Volumen total: <strong>{data.total_volume_m3} m³</strong> (muebles y objetos fuera de cajas: {data.furniture_volume_m3} m³ · cajas:{" "}
                {data.boxed_volume_m3} m³)
              </li>
              {outsideTotal(data.rooms) > 0 ? <li>Objetos fuera de cajas: {outsideTotal(data.rooms)}</li> : null}
            </ul>
            {data.materials.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full max-w-md border-collapse text-left text-sm">
                  <caption className="pb-1 text-left font-semibold">Materiales de embalaje</caption>
                  <thead>
                    <tr className="border-b border-slate-400">
                      <th scope="col" className="py-1 pr-3">Material</th>
                      <th scope="col" className="py-1">Cantidad</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.materials.map((m) => (
                      <tr key={m.material} className="border-b border-slate-200">
                        <th scope="row" className="py-1 pr-3 font-medium">{MATERIAL_LABELS[m.material] ?? m.material}</th>
                        <td className="py-1">
                          {m.quantity} {UNIT_LABELS[m.unit] ?? m.unit}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </section>

          <BoxLabelsDownload moveId={moveId} rooms={data.rooms} contentLevel={level} />

          <form role="search" aria-label="Filtrar cajas" onSubmit={(e) => e.preventDefault()} className="grid gap-3 sm:grid-cols-4 sm:items-end">
            <div className="space-y-1">
              <label htmlFor="f-hab" className="block text-sm font-medium">Habitación</label>
              <select id="f-hab" data-help-id="plan_filter_room" value={filters.roomId} onChange={(e) => setFilters({ ...filters, roomId: e.target.value })} className="block w-full rounded border border-slate-500 bg-white px-3 py-2">
                <option value="all">Todas</option>
                {data.rooms.map((r) => (
                  <option key={r.room_id} value={r.room_id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="f-tam" className="block text-sm font-medium">Tamaño</label>
              <select id="f-tam" data-help-id="plan_filter_size" value={filters.size} onChange={(e) => setFilters({ ...filters, size: e.target.value as BoxSizeKey | "all" })} className="block w-full rounded border border-slate-500 bg-white px-3 py-2">
                <option value="all">Todos</option>
                {BOX_SIZES.map((s) => (
                  <option key={s} value={s}>
                    {SIZE_LABELS[s]}
                  </option>
                ))}
              </select>
            </div>
            <label className="flex items-center gap-2 pb-2">
              <input type="checkbox" data-help-id="plan_only_fragile" checked={filters.fragileOnly} onChange={(e) => setFilters({ ...filters, fragileOnly: e.target.checked })} />
              Solo delicadas
            </label>
          </form>
          <p role="status" aria-live="polite" className="text-sm text-slate-700">
            {filtering ? `${plural(shownBoxes, "caja coincide", "cajas coinciden")} con el filtro.` : ""}
          </p>

          {visible.length === 0 ? (
            <p>Ninguna caja coincide con el filtro.</p>
          ) : (
            visible.map((v) => (
              <RoomSection key={v.room.room_id} room={v.room} boxes={v.boxes} showOutside={v.showOutside} onDetail={(box) => setDetail({ box, room: v.room.name })} />
            ))
          )}
        </>
      )}

      {data.omitted_rooms.length > 0 ? (
        <p className="text-sm text-slate-700">
          Habitaciones sin objetos (no se incluyen en el plan): {data.omitted_rooms.map((r) => r.name).join(", ")}.
        </p>
      ) : null}

      {detail ? <BoxDetailDialog box={detail.box} roomName={detail.room} onClose={() => setDetail(null)} /> : null}
    </div>
  );
}
