"use client";

import { DIALOG_BTN_SECONDARY, Modal } from "@/components/modal";
import type { PlanBox } from "@/lib/api/types";
import { boxLabel, fillState, fillText } from "@/lib/inventory/plan";

const unitName = (n: number) => (n === 1 ? "unidad" : "unidades");

/** Detalle de una caja: contenido, llenado y objetos delicados. Los nombres son texto. */
export function BoxDetailDialog({ box, roomName, onClose }: { box: PlanBox; roomName: string; onClose: () => void }) {
  return (
    <Modal title={`Caja ${boxLabel(box)} · ${roomName}`} onClose={onClose} wide icon="box" closeButton={false}>
      <div className="space-y-4">
        <p>
          Llenado: <strong>{fillText(box.fill_percent)}</strong> ({fillState(box.fill_percent)}) · {box.used_volume_m3} m³ de{" "}
          {box.capacity_m3} m³ útiles.
        </p>
        <p className={box.fragile ? "font-medium text-warn" : ""}>
          {box.fragile ? "Caja delicada: lleva solo objetos delicados." : "Caja sin objetos delicados."}
        </p>
        {box.fragile_items.length > 0 ? (
          <section aria-labelledby="delicados-titulo" className="space-y-1">
            <h3 id="delicados-titulo" className="font-semibold">
              Objetos delicados
            </h3>
            <ul className="list-disc pl-5">
              {box.fragile_items.map((i) => (
                <li key={i.item_id}>{i.name}</li>
              ))}
            </ul>
          </section>
        ) : null}
        {box.has_provisional ? (
          <p role="note" className="text-sm font-medium text-warn">
            Esta caja incluye objetos pendientes de revisión (provisionales).
          </p>
        ) : null}
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <caption className="pb-1 text-left font-semibold">Contenido</caption>
            <thead>
              <tr className="border-b border-slate-400">
                <th scope="col" className="py-2 pr-3">Objeto</th>
                <th scope="col" className="py-2 pr-3">Cantidad</th>
                <th scope="col" className="py-2 pr-3">Volumen</th>
                <th scope="col" className="py-2">Notas</th>
              </tr>
            </thead>
            <tbody>
              {box.contents.map((c, i) => (
                <tr key={`${c.item_id ?? "est"}-${i}`} className="border-b border-slate-200">
                  <th scope="row" className="py-2 pr-3 font-medium">
                    {c.name}
                  </th>
                  <td className="py-2 pr-3">{c.estimated ? "—" : `${c.quantity} ${unitName(c.quantity)}`}</td>
                  <td className="py-2 pr-3">{c.volume_m3} m³</td>
                  <td className="py-2">
                    {[c.estimated ? "Contenido estimado" : null, c.provisional ? "Provisional" : null, c.fragile ? "Delicado" : null]
                      .filter(Boolean)
                      .join(", ") || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex justify-end">
          <button type="button" data-autofocus onClick={onClose} className={DIALOG_BTN_SECONDARY}>
            Cerrar
          </button>
        </div>
      </div>
    </Modal>
  );
}
