import { describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";
import type { ImportResult } from "@/lib/api/types";
import { acceptCustom, type ProposalEntry } from "./proposal";
import { saveProposal } from "./save";

const entry = (uid: string, name: string, over: Partial<ProposalEntry> = {}): ProposalEntry => ({
  uid,
  catalogKey: null,
  name,
  quantity: 1,
  approximate: false,
  category: "otro",
  fragile: false,
  boxable: null,
  dimensions: null,
  unitVolume: null,
  confidenceLevel: "alta",
  custom: null,
  ...over,
});
const custom = (e: ProposalEntry, name = e.name) =>
  acceptCustom(e, { name, unitVolume: "0.3", dimensions: null, fragile: false, boxable: false });
const result = (ids: string[]): ImportResult => ({ added: ids.length, replaced: 0, kept_edited: 0, warnings: [], item_ids: ids });

describe("saveProposal", () => {
  it("importa UNA vez y resuelve cada personalizado con el id de su posición (nombres repetidos incluidos)", async () => {
    const entries = [custom(entry("a", "Igual")), entry("b", "Igual", { catalogKey: "silla" }), custom(entry("c", "Igual"))];
    const importItems = vi.fn(async (_room: string, _body: { mode: string }) => result(["id-a", "id-b", "id-c"]));
    const updateItem = vi.fn(async (_id: string, _body: unknown) => ({}));
    const out = await saveProposal({ importItems, updateItem }, "room1", "add", entries);
    expect(importItems).toHaveBeenCalledTimes(1);
    expect(importItems.mock.calls[0]?.[0]).toBe("room1");
    expect(importItems.mock.calls[0]?.[1]).toMatchObject({ mode: "add" });
    expect(updateItem.mock.calls.map((c) => c[0])).toEqual(["id-a", "id-c"]);
    expect(out).toMatchObject({ resolved: 2, failed: [] });
  });

  it("si un PATCH falla, ese objeto queda sin resolver, se informa y NO se repite el import", async () => {
    const entries = [custom(entry("a", "Uno")), custom(entry("b", "Dos")), custom(entry("c", "Tres"))];
    const importItems = vi.fn(async () => result(["1", "2", "3"]));
    const updateItem = vi.fn(async (id: string) => {
      if (id === "2") throw new ApiError(422, "ITEM_NOT_RESOLVABLE");
      return {};
    });
    const out = await saveProposal({ importItems, updateItem }, "r", "replace_ai", entries);
    expect(importItems).toHaveBeenCalledTimes(1);
    expect(out.resolved).toBe(2);
    expect(out.failed).toHaveLength(1);
    expect(out.failed[0]).toMatchObject({ uid: "b", name: "Dos" });
    expect(out.failed[0]?.error?.code).toBe("ITEM_NOT_RESOLVABLE");
    expect(updateItem).toHaveBeenCalledTimes(3); // sigue con los demás tras el fallo
  });

  it("un error del import se propaga y no se llega a resolver nada (no se guardó nada)", async () => {
    const importItems = vi.fn(async () => {
      throw new ApiError(409, "RESOURCE_LIMIT_REACHED");
    });
    const updateItem = vi.fn();
    await expect(saveProposal({ importItems, updateItem }, "r", "add", [custom(entry("a", "X"))])).rejects.toMatchObject({
      code: "RESOURCE_LIMIT_REACHED",
    });
    expect(updateItem).not.toHaveBeenCalled();
  });

  it("sin personalizados no hay PATCH", async () => {
    const updateItem = vi.fn();
    const out = await saveProposal({ importItems: async () => result(["1"]), updateItem }, "r", "add", [entry("a", "X", { catalogKey: "silla" })]);
    expect(updateItem).not.toHaveBeenCalled();
    expect(out).toMatchObject({ resolved: 0, failed: [] });
  });

  it("si la respuesta no trae los ids esperados, los personalizados quedan sin resolver (sin lanzar)", async () => {
    const updateItem = vi.fn();
    const out = await saveProposal({ importItems: async () => result([]), updateItem }, "r", "add", [custom(entry("a", "X"))]);
    expect(updateItem).not.toHaveBeenCalled();
    expect(out.failed).toEqual([{ uid: "a", name: "X", error: null }]);
  });

  it("un error no controlado en el PATCH también se informa", async () => {
    const out = await saveProposal(
      { importItems: async () => result(["1"]), updateItem: async () => { throw new Error("boom"); } },
      "r", "add", [custom(entry("a", "X"))],
    );
    expect(out.failed).toEqual([{ uid: "a", name: "X", error: null }]);
  });
});
