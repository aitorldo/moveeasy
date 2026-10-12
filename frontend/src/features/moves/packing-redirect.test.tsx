import { waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { LAST_MOVE_KEY } from "@/lib/navigation/last-move";
import { API, apps, renderPrivate, resetNav, router } from "@/test/helpers";
import { server } from "@/test/server";
import { PackingRedirect } from "./packing-redirect";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
const FOREIGN = "44444444-4444-4444-8444-444444444444";
const MOVES = [
  { id: A, name: "Piso", move_date: null },
  { id: B, name: "Trastero", move_date: null },
];

const serve = (moves: unknown[] = MOVES) => server.use(http.get(`${API}/moves`, () => HttpResponse.json(moves)));

beforeEach(() => {
  resetNav();
  localStorage.clear();
});
afterEach(() => apps.splice(0).forEach((a) => a.session.dispose()));

describe("/packing suelto redirige (spec 12 §4.1)", () => {
  it("AC-01: con una última mudanza válida → /moves/{id}/packing", async () => {
    localStorage.setItem(LAST_MOVE_KEY, B);
    serve();
    renderPrivate(<PackingRedirect />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith(`/moves/${B}/packing`));
    expect(router.replace).toHaveBeenCalledTimes(1);
  });

  it("AC-01: sin última mudanza guardada → /moves", async () => {
    serve();
    renderPrivate(<PackingRedirect />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/moves"));
  });

  it("CL2/AC-05: última mudanza inexistente o de otro usuario → /moves y se descarta", async () => {
    localStorage.setItem(LAST_MOVE_KEY, FOREIGN);
    serve();
    renderPrivate(<PackingRedirect />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/moves"));
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBeNull();
  });

  it("CL1: usuario sin mudanzas → /moves", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    serve([]);
    renderPrivate(<PackingRedirect />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/moves"));
  });

  it("A01: un valor manipulado en el almacenamiento nunca llega a la ruta", async () => {
    localStorage.setItem(LAST_MOVE_KEY, "../../evil");
    serve();
    renderPrivate(<PackingRedirect />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/moves"));
    expect(router.replace).not.toHaveBeenCalledWith(expect.stringContaining("evil"));
  });

  it("CL12: error de red al validar → /moves (nunca se fía del id guardado) y no borra lo guardado", async () => {
    localStorage.setItem(LAST_MOVE_KEY, A);
    server.use(http.get(`${API}/moves`, () => HttpResponse.error()));
    renderPrivate(<PackingRedirect />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/moves"));
    expect(localStorage.getItem(LAST_MOVE_KEY)).toBe(A);
  });
});
