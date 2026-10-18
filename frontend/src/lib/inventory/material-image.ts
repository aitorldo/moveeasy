/** Render del pack visual (14b) que ilustra un material de embalaje, o `null` si no tiene (spec 14i §3.6). Sin React. */

export type MaterialRender = "packing-tape" | "bubble-wrap" | "corner-guard" | "moving-label";

// Solo materiales REALES del plan (`MATERIAL_LABELS`); el resto no tiene render y usa el icono de respaldo.
const RENDER_BY_MATERIAL: Readonly<Record<string, MaterialRender>> = {
  cinta_adhesiva: "packing-tape",
  plastico_burbuja: "bubble-wrap",
  cantonera: "corner-guard",
  etiqueta: "moving-label",
};

export function materialRenderFor(material: string): MaterialRender | null {
  return Object.hasOwn(RENDER_BY_MATERIAL, material) ? (RENDER_BY_MATERIAL[material] as MaterialRender) : null;
}
