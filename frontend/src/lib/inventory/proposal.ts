/**
 * Propuesta de un análisis (spec 06 RN-9): vive SOLO en memoria hasta guardarla. Lógica pura, sin
 * React ni almacenamiento. El volumen que se ve es orientativo: al guardar lo calcula el backend.
 */

import type {
  CatalogEntry,
  DimensionsBody,
  ItemCategory,
  ProposalItemBody,
  RoomAnalysis,
  UpdateItemBody,
} from "@/lib/api/types";
import { MAX_BULK_QUANTITY, MAX_QUANTITY } from "./items";

/** Un objeto sin catalogar que el usuario acepta como personalizado (se aplica al guardar). */
export interface Custom {
  name: string;
  /** Volumen por unidad en m³ (cadena con punto) o medidas: uno de los dos. */
  unitVolume: string | null;
  dimensions: DimensionsBody | null;
  fragile: boolean;
  boxable: boolean;
}

export interface ProposalEntry {
  uid: string;
  catalogKey: string | null; // null = sin catalogar
  name: string;
  quantity: number;
  approximate: boolean;
  category: ItemCategory | null;
  fragile: boolean;
  boxable: boolean | null; // null = el del catálogo
  dimensions: DimensionsBody | null;
  unitVolume: string | null; // exacto; null = desconocido
  confidenceLevel: string;
  custom: Custom | null;
}

/** ¿Sigue pendiente de revisión? (sin catalogar y sin aceptar como personalizado) */
export const needsReview = (e: ProposalEntry): boolean => e.catalogKey === null && e.custom === null;

export function proposalFromAnalysis(analysis: RoomAnalysis, newUid: () => string): ProposalEntry[] {
  return analysis.items.map((item) => {
    const uncataloged = item.status === "needs_review";
    const d = item.dimensions_cm ?? null;
    return {
      uid: newUid(),
      catalogKey: uncataloged ? null : item.catalog_key,
      name: item.label?.trim() || item.name,
      quantity: item.quantity,
      approximate: item.approximate,
      category: (item.category as ItemCategory | null | undefined) ?? null,
      fragile: item.fragile,
      boxable: uncataloged ? null : item.boxable,
      dimensions: d ? { width_cm: d.width_cm, depth_cm: d.depth_cm, height_cm: d.height_cm } : null,
      unitVolume: item.unit_volume_known ? (item.unit_volume_exact_m3 ?? item.unit_volume_m3) : null,
      confidenceLevel: item.confidence_level,
      custom: null,
    };
  });
}

export const maxQuantityFor = (entry: CatalogEntry | undefined): number => (entry?.bulk ? MAX_BULK_QUANTITY : MAX_QUANTITY);

/** Asigna un objeto sin catalogar a una entrada del catálogo (RN-8 a): adopta su volumen y atributos. */
export function assignToCatalog(entry: ProposalEntry, catalog: CatalogEntry): ProposalEntry {
  return {
    ...entry,
    catalogKey: catalog.key,
    name: catalog.name,
    quantity: Math.min(entry.quantity, maxQuantityFor(catalog)),
    approximate: false,
    category: catalog.category as ItemCategory,
    fragile: catalog.fragile_default,
    boxable: null,
    dimensions: null,
    unitVolume: catalog.volume_m3,
    custom: null,
  };
}

/** Acepta como personalizado (RN-8 b): se confirma al guardar. */
export function acceptCustom(entry: ProposalEntry, custom: Custom): ProposalEntry {
  return {
    ...entry,
    name: custom.name,
    fragile: custom.fragile,
    boxable: custom.boxable,
    dimensions: custom.dimensions,
    unitVolume: custom.unitVolume,
    custom,
  };
}

/** Corregir la cantidad la hace exacta (deja de ser aproximada, RN-1). */
export const withQuantity = (entry: ProposalEntry, quantity: number): ProposalEntry =>
  quantity === entry.quantity ? entry : { ...entry, quantity, approximate: false };

/** Volumen total orientativo (2 decimales) o null si no se conoce. */
export function totalVolume(entry: ProposalEntry): string | null {
  if (entry.unitVolume === null) return null;
  return (Number(entry.unitVolume) * entry.quantity).toFixed(2);
}

/** Cuerpo de `items/import`: SIN volúmenes (los calcula el backend). */
export function toImportItems(entries: readonly ProposalEntry[]): ProposalItemBody[] {
  return entries.map((e) => {
    const uncataloged = e.catalogKey === null;
    const body: ProposalItemBody = {
      catalog_key: e.catalogKey,
      name: e.name,
      quantity: e.quantity,
      approximate: !uncataloged && e.approximate,
      fragile: e.fragile,
      notes: "",
    };
    if (e.category) body.category = e.category;
    if (e.boxable !== null) body.boxable = e.boxable;
    // un objeto aceptado como personalizado con medidas las lleva ya al importar
    if (uncataloged && e.dimensions) body.dimensions_cm = e.dimensions;
    return body;
  });
}

/** Resoluciones que hay que aplicar con `PATCH accept_custom` tras importar (índice = posición). */
export function customPatches(entries: readonly ProposalEntry[]): { index: number; uid: string; name: string; body: UpdateItemBody }[] {
  const out: { index: number; uid: string; name: string; body: UpdateItemBody }[] = [];
  entries.forEach((e, index) => {
    if (!e.custom) return;
    const body: UpdateItemBody = {
      action: "accept_custom",
      name: e.custom.name,
      fragile: e.custom.fragile,
      boxable: e.custom.boxable,
    };
    if (e.custom.dimensions) body.dimensions_cm = e.custom.dimensions;
    else if (e.custom.unitVolume) body.unit_volume_m3 = e.custom.unitVolume;
    out.push({ index, uid: e.uid, name: e.custom.name, body });
  });
  return out;
}
