import { describe, expect, it, vi } from "vitest";

import { notifyMovesChanged, onMovesChanged } from "./moves-changed";

describe("moves-changed: la lista de mudanzas cambió (R5.2: la cabecera se actualiza sin cambiar de ruta)", () => {
  it("avisa a los suscriptores y deja de avisar al darse de baja", () => {
    const listener = vi.fn();
    const off = onMovesChanged(listener);
    notifyMovesChanged();
    expect(listener).toHaveBeenCalledTimes(1);
    off();
    notifyMovesChanged();
    expect(listener).toHaveBeenCalledTimes(1);
  });
});
