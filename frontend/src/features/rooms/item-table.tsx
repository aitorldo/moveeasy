"use client";

import type { CatalogEntry, Item, ItemGroup } from "@/lib/api/types";
import { categoryLabel, itemTags, quantityLabel } from "@/lib/inventory/items";
import { plural, volumeLabel } from "@/lib/inventory/text";

/**
 * Objetos agrupados por categoría. Tablas con cabeceras; las etiquetas llevan TEXTO (no solo
 * color). Los nombres y notas (también los del modelo) se renderizan siempre como texto.
 *
 * Móvil (spec 12 §9, AC-20): la MISMA tabla se pliega por CSS en tarjetas (`max-md:`), con todas las
 * acciones y sin scroll horizontal; cada celda lleva su etiqueta (`data-label`). Un solo DOM: no hay
 * botones duplicados.
 */
const CELL = "py-2 pr-3 max-md:block max-md:py-1 max-md:pr-0 max-md:before:block max-md:before:text-xs max-md:before:font-medium max-md:before:text-slate-700 max-md:before:content-[attr(data-label)]";
const ACTION = "min-h-11 rounded border px-3 py-2";

export function ItemGroups({
  groups,
  catalog,
  onEdit,
  onDelete,
  onResolve,
}: {
  groups: readonly ItemGroup[];
  catalog: ReadonlyMap<string, CatalogEntry>;
  onEdit: (item: Item) => void;
  onDelete: (item: Item) => void;
  onResolve: (item: Item, action: "assign" | "custom" | "discard") => void;
}) {
  return (
    <div className="space-y-6">
      {groups.map((group) => {
        const titleId = `grupo-${group.category}`;
        return (
          <section key={group.category} aria-labelledby={titleId} className="space-y-2">
            <h2 id={titleId} className="text-lg font-bold">
              {categoryLabel(group.category)}{" "}
              <span className="text-sm font-normal text-slate-700">
                ({plural(group.items.length, "objeto", "objetos")} · {volumeLabel(group.total_volume_m3)})
              </span>
            </h2>
            <div>
              <table className="w-full border-collapse text-left text-sm md:min-w-[40rem]">
                <caption className="sr-only">{categoryLabel(group.category)}</caption>
                <thead className="max-md:sr-only">
                  <tr className="border-b border-slate-400">
                    <th scope="col" className="py-2 pr-3">Objeto</th>
                    <th scope="col" className="py-2 pr-3">Cantidad</th>
                    <th scope="col" className="py-2 pr-3">Volumen total</th>
                    <th scope="col" className="py-2 pr-3">Etiquetas</th>
                    <th scope="col" className="py-2">Acciones</th>
                  </tr>
                </thead>
                <tbody className="max-md:block">
                  {group.items.map((item) => (
                    <tr key={item.id} className="border-b border-slate-200 align-top max-md:mb-3 max-md:block max-md:rounded max-md:border max-md:border-slate-300 max-md:bg-white max-md:p-3">
                      <th scope="row" className="py-2 pr-3 font-medium max-md:block max-md:py-0 max-md:pr-0 max-md:text-base">
                        {item.name}
                        {item.notes ? <span className="block text-xs font-normal text-slate-700">{item.notes}</span> : null}
                      </th>
                      <td data-label="Cantidad" className={CELL}>
                        {quantityLabel(item, item.catalog_key ? catalog.get(item.catalog_key) : undefined)}
                      </td>
                      <td data-label="Volumen total" className={CELL}>{item.total_volume_m3 ? volumeLabel(item.total_volume_m3) : "sin volumen"}</td>
                      <td data-label="Etiquetas" className={CELL}>
                        <ul className="flex flex-wrap gap-1">
                          {itemTags(item).map((tag) => (
                            <li key={tag} className="rounded border border-slate-500 px-2 py-0.5 text-xs">
                              {tag}
                            </li>
                          ))}
                        </ul>
                      </td>
                      <td data-label="Acciones" className="py-2 max-md:block max-md:pb-0 max-md:before:block max-md:before:text-xs max-md:before:font-medium max-md:before:text-slate-700 max-md:before:content-[attr(data-label)]">
                        <div className="flex flex-wrap gap-2">
                          {item.status === "needs_review" ? (
                            <>
                              <button type="button" onClick={() => onResolve(item, "assign")} aria-label={`Asignar ${item.name} al catálogo`} className={`${ACTION} border-amber-800 hover:bg-amber-50`}>
                                Asignar al catálogo
                              </button>
                              <button type="button" onClick={() => onResolve(item, "custom")} aria-label={`Aceptar ${item.name} como personalizado`} className={`${ACTION} border-amber-800 hover:bg-amber-50`}>
                                Aceptar como personalizado
                              </button>
                              <button type="button" onClick={() => onResolve(item, "discard")} aria-label={`Descartar ${item.name}`} className={`${ACTION} border-red-800 text-red-900 hover:bg-red-50`}>
                                Descartar
                              </button>
                            </>
                          ) : null}
                          <button
                            type="button"
                            onClick={() => onEdit(item)}
                            aria-label={`Editar ${item.name}`}
                            className={`${ACTION} border-slate-600 hover:bg-slate-100`}
                          >
                            Editar
                          </button>
                          <button
                            type="button"
                            onClick={() => onDelete(item)}
                            aria-label={`Borrar ${item.name}`}
                            className={`${ACTION} border-red-800 text-red-900 hover:bg-red-50`}
                          >
                            Borrar
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        );
      })}
    </div>
  );
}
