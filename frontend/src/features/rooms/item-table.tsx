"use client";

import type { CatalogEntry, Item, ItemGroup } from "@/lib/api/types";
import { categoryLabel, itemTags, quantityLabel } from "@/lib/inventory/items";
import { plural, volumeLabel } from "@/lib/inventory/text";

/**
 * Objetos agrupados por categoría. Tablas con cabeceras; las etiquetas llevan TEXTO (no solo
 * color). Los nombres y notas (también los del modelo) se renderizan siempre como texto.
 */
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
            <div className="overflow-x-auto">
              <table className="w-full min-w-[40rem] border-collapse text-left text-sm">
                <caption className="sr-only">{categoryLabel(group.category)}</caption>
                <thead>
                  <tr className="border-b border-slate-400">
                    <th scope="col" className="py-2 pr-3">Objeto</th>
                    <th scope="col" className="py-2 pr-3">Cantidad</th>
                    <th scope="col" className="py-2 pr-3">Volumen total</th>
                    <th scope="col" className="py-2 pr-3">Etiquetas</th>
                    <th scope="col" className="py-2">Acciones</th>
                  </tr>
                </thead>
                <tbody>
                  {group.items.map((item) => (
                    <tr key={item.id} className="border-b border-slate-200 align-top">
                      <th scope="row" className="py-2 pr-3 font-medium">
                        {item.name}
                        {item.notes ? <span className="block text-xs font-normal text-slate-700">{item.notes}</span> : null}
                      </th>
                      <td className="py-2 pr-3">
                        {quantityLabel(item, item.catalog_key ? catalog.get(item.catalog_key) : undefined)}
                      </td>
                      <td className="py-2 pr-3">{item.total_volume_m3 ? volumeLabel(item.total_volume_m3) : "sin volumen"}</td>
                      <td className="py-2 pr-3">
                        <ul className="flex flex-wrap gap-1">
                          {itemTags(item).map((tag) => (
                            <li key={tag} className="rounded border border-slate-500 px-2 py-0.5 text-xs">
                              {tag}
                            </li>
                          ))}
                        </ul>
                      </td>
                      <td className="py-2">
                        <div className="flex flex-wrap gap-2">
                          {item.status === "needs_review" ? (
                            <>
                              <button type="button" onClick={() => onResolve(item, "assign")} aria-label={`Asignar ${item.name} al catálogo`} className="rounded border border-amber-800 px-2 py-1 hover:bg-amber-50">
                                Asignar al catálogo
                              </button>
                              <button type="button" onClick={() => onResolve(item, "custom")} aria-label={`Aceptar ${item.name} como personalizado`} className="rounded border border-amber-800 px-2 py-1 hover:bg-amber-50">
                                Aceptar como personalizado
                              </button>
                              <button type="button" onClick={() => onResolve(item, "discard")} aria-label={`Descartar ${item.name}`} className="rounded border border-red-800 px-2 py-1 text-red-900 hover:bg-red-50">
                                Descartar
                              </button>
                            </>
                          ) : null}
                          <button
                            type="button"
                            onClick={() => onEdit(item)}
                            aria-label={`Editar ${item.name}`}
                            className="rounded border border-slate-600 px-2 py-1 hover:bg-slate-100"
                          >
                            Editar
                          </button>
                          <button
                            type="button"
                            onClick={() => onDelete(item)}
                            aria-label={`Borrar ${item.name}`}
                            className="rounded border border-red-800 px-2 py-1 text-red-900 hover:bg-red-50"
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
