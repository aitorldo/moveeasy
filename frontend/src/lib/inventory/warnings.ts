/** Avisos del backend (análisis, importación y plan) traducidos. Un código nuevo: mensaje genérico. */

export const GENERIC_WARNING = "Hay un aviso del servidor que no se puede mostrar con detalle.";

const WARNINGS: Record<string, string> = {
  // Análisis (spec 01 §4.1 y spec 06 RN-2)
  NO_ITEMS_DETECTED: "No se ha detectado ningún objeto en la foto.",
  LOW_CONFIDENCE_DISCARDED: "Se han descartado detecciones de poca confianza.",
  UNKNOWN_KEY_RECLASSIFIED: "Algún objeto no estaba en el catálogo y queda pendiente de revisión.",
  ESTIMATED_ITEM_DISCARDED: "Se ha descartado algún objeto sin un volumen válido.",
  QUANTITY_CLAMPED: "Alguna cantidad o volumen era excesivo y se ha limitado.",
  TOO_MANY_ITEMS: "La foto tenía demasiados objetos distintos: solo se muestran los más seguros.",
  UNUSUAL_VOLUME: "El volumen total es inusualmente grande. Revisa las cantidades.",
  UNCATALOGED_WITHOUT_VOLUME: "Hay objetos sin catalogar y sin medidas: no suman volumen hasta que los revises.",
  UNCATALOGED_VOLUME_CLAMPED: "El volumen de algún objeto sin catalogar se ha acotado a un valor razonable.",
  // Importación
  ITEMS_WITHOUT_VOLUME: "Algún objeto se ha guardado sin volumen: revísalo para que cuente en el plan.",
  VOLUME_CLAMPED: "El volumen de algún objeto se ha acotado a un valor razonable.",
  // Plan de cajas (spec 02 §4.1)
  EMPTY_PLAN: "No hay nada que encajar todavía: añade objetos a las habitaciones.",
  ESTIMATED_ITEMS_INCLUDED: "El plan incluye objetos con volumen estimado.",
  ROOM_WITHOUT_BOXES: "Alguna habitación no necesita cajas.",
};

export const warningMessage = (code: string): string => WARNINGS[code] ?? GENERIC_WARNING;
export const KNOWN_WARNING_CODES = Object.keys(WARNINGS);
