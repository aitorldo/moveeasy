"use client";

import { Icon } from "@/components/ui/icons";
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
 *
 * Spec 14h §5: tabla por grupo con `table-fixed` y `<colgroup>` de anchos COMPARTIDOS (las columnas alinean
 * entre grupos); acciones de editar/borrar como botones de icono con su nombre accesible de siempre.
 */
const CELL = "px-3 py-3 [overflow-wrap:anywhere] max-md:block max-md:px-0 max-md:py-1 max-md:before:block max-md:before:text-xs max-md:before:font-medium max-md:before:text-slate-600 max-md:before:content-[attr(data-label)]";
const HEAD = "px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-600";
const RESOLVE = "min-h-11 rounded-xl border px-3 py-2 text-sm font-semibold";
const ICON_BTN = "inline-grid h-11 min-h-11 w-11 min-w-11 place-items-center rounded-xl text-slate-600";
/** Anchos compartidos por TODAS las tablas de la lista (md+), para que las columnas alineen entre grupos. Porcentajes: con anchos fijos la columna del nombre se colapsa en contenedores estrechos (1024–1279 px). */
export const ITEM_COLUMN_WIDTHS = ["", "md:w-[18%]", "md:w-[13%]", "md:w-[24%]", "md:w-[14%]"] as const;

const TAG_STYLE: Record<string, string> = {
  Revisar: "bg-warn-soft text-warn",
  "Clave retirada del catálogo": "bg-warn-soft text-warn",
  Manual: "bg-blue-100 text-blue-900",
};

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
          <section key={group.category} aria-labelledby={titleId} className="space-y-1">
            <h2 id={titleId} className="flex flex-wrap items-center gap-x-2 text-base font-semibold text-blue-950">
              <Icon name="box" className="h-5 w-5 shrink-0 text-blue-800" />
              {categoryLabel(group.category)}
              <span className="text-sm font-normal text-slate-600">
                ({plural(group.items.length, "objeto", "objetos")} · {volumeLabel(group.total_volume_m3)})
              </span>
            </h2>
            <div>
              <table className="w-full border-collapse text-left text-sm md:table-fixed">
                <caption className="sr-only">{categoryLabel(group.category)}</caption>
                <colgroup className="max-md:hidden">
                  {ITEM_COLUMN_WIDTHS.map((w, i) => (
                    <col key={i} className={w} />
                  ))}
                </colgroup>
                <thead className="max-md:sr-only">
                  <tr className="border-b border-line">
                    <th scope="col" className={HEAD}>Objeto</th>
                    <th scope="col" className={HEAD}>Cantidad</th>
                    <th scope="col" className={HEAD}>Volumen total</th>
                    <th scope="col" className={HEAD}>Etiquetas</th>
                    <th scope="col" className={`${HEAD} md:px-1 md:text-right`}>Acciones</th>
                  </tr>
                </thead>
                <tbody className="max-md:block">
                  {group.items.map((item) => (
                    <tr key={item.id} className="border-b border-line align-middle max-md:mb-3 max-md:block max-md:rounded-2xl max-md:border max-md:border-line max-md:bg-white max-md:p-3">
                      <th scope="row" className="min-w-0 break-words px-3 py-3 font-semibold text-blue-950 max-md:block max-md:px-0 max-md:py-0 max-md:text-base">
                        {item.name}
                        {item.notes ? <span className="block text-xs font-normal text-slate-600">{item.notes}</span> : null}
                        {item.status === "needs_review" ? (
                          <span className="mt-2 flex flex-wrap gap-2 font-normal">
                            <button type="button" onClick={() => onResolve(item, "assign")} aria-label={`Asignar ${item.name} al catálogo`} className={`${RESOLVE} border-warn text-warn hover:bg-warn-soft`}>
                              Asignar al catálogo
                            </button>
                            <button type="button" onClick={() => onResolve(item, "custom")} aria-label={`Aceptar ${item.name} como personalizado`} className={`${RESOLVE} border-warn text-warn hover:bg-warn-soft`}>
                              Aceptar como personalizado
                            </button>
                            <button type="button" onClick={() => onResolve(item, "discard")} aria-label={`Descartar ${item.name}`} className={`${RESOLVE} border-danger text-danger hover:bg-danger-soft`}>
                              Descartar
                            </button>
                          </span>
                        ) : null}
                      </th>
                      <td data-label="Cantidad" className={CELL}>
                        {quantityLabel(item, item.catalog_key ? catalog.get(item.catalog_key) : undefined)}
                      </td>
                      <td data-label="Volumen total" className={CELL}>{item.total_volume_m3 ? volumeLabel(item.total_volume_m3) : "sin volumen"}</td>
                      <td data-label="Etiquetas" className={CELL}>
                        <ul className="flex flex-wrap gap-1">
                          {itemTags(item).map((tag) => (
                            <li key={tag} className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${TAG_STYLE[tag] ?? "bg-slate-100 text-slate-700"}`}>
                              {tag}
                            </li>
                          ))}
                        </ul>
                      </td>
                      <td data-label="Acciones" className="px-3 py-1 max-md:block max-md:px-0 max-md:pb-0 md:text-right">
                        <div className="flex justify-end gap-1 max-md:justify-start">
                          <button
                            type="button"
                            onClick={() => onEdit(item)}
                            aria-label={`Editar ${item.name}`}
                            className={`${ICON_BTN} hover:bg-blue-100 hover:text-blue-900`}
                          >
                            <Icon name="pencil" className="h-5 w-5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => onDelete(item)}
                            aria-label={`Borrar ${item.name}`}
                            className={`${ICON_BTN} hover:bg-danger-soft hover:text-danger`}
                          >
                            <Icon name="trash" className="h-5 w-5" />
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
