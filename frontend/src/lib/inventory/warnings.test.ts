import { describe, expect, it } from "vitest";

import { GENERIC_WARNING, KNOWN_WARNING_CODES, warningMessage } from "./warnings";

describe("avisos del backend", () => {
  // Todos los códigos que el backend puede devolver (AnalysisWarning, ImportResponse, PackingWarning)
  const BACKEND = [
    "NO_ITEMS_DETECTED", "LOW_CONFIDENCE_DISCARDED", "UNKNOWN_KEY_RECLASSIFIED", "ESTIMATED_ITEM_DISCARDED",
    "QUANTITY_CLAMPED", "TOO_MANY_ITEMS", "UNUSUAL_VOLUME", "UNCATALOGED_WITHOUT_VOLUME",
    "UNCATALOGED_VOLUME_CLAMPED", "ITEMS_WITHOUT_VOLUME", "VOLUME_CLAMPED", "EMPTY_PLAN",
    "ESTIMATED_ITEMS_INCLUDED", "ROOM_WITHOUT_BOXES",
  ];
  it("todos los códigos conocidos tienen mensaje en español", () => {
    for (const code of BACKEND) expect(warningMessage(code), code).not.toBe(GENERIC_WARNING);
    expect(KNOWN_WARNING_CODES.sort()).toEqual([...BACKEND].sort());
  });
  it("un código desconocido da el mensaje genérico", () => {
    expect(warningMessage("OTRO_AVISO")).toBe(GENERIC_WARNING);
  });
});
