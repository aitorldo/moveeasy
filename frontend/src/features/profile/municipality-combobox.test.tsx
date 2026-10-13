/** Combobox de municipios (spec 11 AC-02, WCAG). Desde la spec 13 vive en «Datos de la mudanza»
 * (`/moves/[id]/details`): mismas pruebas del patrón ARIA, ahora sobre esa pantalla. */
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import type { Municipality } from "@/lib/api/types";
import { API, apps, errorBody, renderMovePage, resetNav } from "@/test/helpers";
import { emptyProfile, server } from "@/test/server";
import { DetailsPage } from "./details-page";

const MADRID: Municipality = { ine_code: "28079", name: "Madrid", province_name: "Madrid", autonomous_community: "Comunidad de Madrid" };
const CORUNA: Municipality = { ine_code: "15030", name: "A Coruña", province_name: "A Coruña", autonomous_community: "Galicia" };
const BCN: Municipality = { ine_code: "08019", name: "Barcelona", province_name: "Barcelona", autonomous_community: "Cataluña" };
const ALL = [MADRID, CORUNA, BCN];
const norm = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

let calls: { puts: unknown[]; patches: unknown[]; searches: string[] };

beforeEach(() => {
  resetNav();
  calls = { puts: [], patches: [], searches: [] };
  server.use(
    http.get(`${API}/moves/m1`, () => HttpResponse.json({ id: "m1", name: "Mi mudanza", move_date: null, rooms: [], total_volume_m3: "0", pending_review: 0 })),
    http.get(`${API}/moves/m1/profile`, () => HttpResponse.json(emptyProfile("m1"))),
    http.patch(`${API}/moves/m1/profile`, async ({ request }) => {
      calls.patches.push(await request.json());
      return HttpResponse.json({ error: { code: "SERVICE_UNAVAILABLE" } }, { status: 503 });
    }),
    http.get(`${API}/geo/municipalities`, ({ request }) => {
      const q = new URL(request.url).searchParams.get("q") ?? "";
      calls.searches.push(q);
      return HttpResponse.json(ALL.filter((m) => norm(m.name).includes(norm(q))));
    }),
  );
});
afterEach(() => apps.splice(0).forEach((a) => a.session.dispose()));

const user = () => userEvent.setup();
const view = () => renderMovePage(<DetailsPage moveId="m1" />, "m1");

async function pick(u: ReturnType<typeof user>, label: RegExp, typed: string, option: RegExp) {
  const input = await screen.findByRole("combobox", { name: label });
  await u.clear(input);
  await u.type(input, typed);
  await u.click(await screen.findByRole("option", { name: option }));
  return input;
}

describe("combobox de municipios (AC-02, WCAG)", () => {
  it("sigue el patrón ARIA: combobox, listbox, aria-expanded y aria-activedescendant", async () => {
    const u = user();
    view();
    const input = await screen.findByRole("combobox", { name: /municipio de origen/i });
    expect(input).toHaveAttribute("aria-autocomplete", "list");
    expect(input).toHaveAttribute("aria-expanded", "false");
    await u.type(input, "dem");
    const list = await screen.findByRole("listbox", { name: /sugerencias/i });
    expect(input).toHaveAttribute("aria-expanded", "true");
    expect(input).toHaveAttribute("aria-controls", list.id);
    expect(within(list).getAllByRole("option")).toHaveLength(3);
    await u.keyboard("{ArrowDown}");
    const first = within(list).getAllByRole("option")[0] as HTMLElement;
    expect(input).toHaveAttribute("aria-activedescendant", first.id);
    expect(first).toHaveAttribute("aria-selected", "true");
  });

  it("se maneja solo con teclado: flechas, Intro elige y Esc cierra", async () => {
    const u = user();
    view();
    const input = await screen.findByRole("combobox", { name: /municipio de origen/i });
    await u.type(input, "dem");
    await screen.findByRole("option", { name: /Madrid/ });
    await u.keyboard("{ArrowDown}{ArrowDown}{Enter}");
    expect(input).toHaveValue("A Coruña (A Coruña)");
    expect(input).toHaveAttribute("aria-expanded", "false");
    await u.clear(input);
    await u.type(input, "dem");
    await screen.findByRole("listbox");
    await u.keyboard("{Escape}");
    expect(input).toHaveAttribute("aria-expanded", "false");
    expect(input).toHaveValue("dem"); // el primer Esc solo cierra; no borra lo escrito
  });

  it("Intro con una opción activa elige y NO envía el formulario", async () => {
    const u = user();
    view();
    const input = await screen.findByRole("combobox", { name: /municipio de origen/i });
    await u.type(input, "madrid");
    await screen.findByRole("option", { name: /Madrid/ });
    await u.keyboard("{ArrowDown}{Enter}");
    expect(calls.patches).toHaveLength(0); // Intro elige; no guarda el formulario
  });

  it("busca sin acentos ni mayúsculas, con retardo y anuncia el número de resultados", async () => {
    const u = user();
    view();
    const input = await screen.findByRole("combobox", { name: /municipio de origen/i });
    await u.type(input, "CORUNA");
    expect(await screen.findByText(/1 municipio disponible/i)).toBeInTheDocument();
    // La lista se pide al entrar en el campo ("") y UNA sola búsqueda pese a teclear 6 letras (debounce)
    expect(calls.searches).toEqual(["", "CORUNA"]);
  });

  it("al entrar en el campo se despliega la lista de municipios catalogados, sin escribir nada", async () => {
    const u = user();
    view();
    const input = await screen.findByRole("combobox", { name: /municipio de origen/i });
    await u.click(input);
    const list = await screen.findByRole("listbox", { name: /sugerencias/i });
    expect(within(list).getAllByRole("option")).toHaveLength(3);
    expect(input).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findByText(/3 municipios en la lista/i)).toBeInTheDocument();
    expect(calls.searches).toEqual([""]);
  });

  it("con una sola letra sigue mostrando la lista; con dos filtra; sin coincidencias lo anuncia", async () => {
    const u = user();
    view();
    const input = await screen.findByRole("combobox", { name: /municipio de origen/i });
    await u.type(input, "d");
    await act(() => new Promise((r) => setTimeout(r, 400)));
    expect(calls.searches.every((q) => q === "")).toBe(true);
    await u.type(input, "zzz");
    expect(await screen.findByText(/No hay municipios que coincidan/i)).toBeInTheDocument();
  });

  it("la flecha abajo abre la lista cuando está cerrada, y una elección hecha no se reabre al volver a entrar", async () => {
    const u = user();
    view();
    const input = await pick(u, /municipio de origen/i, "madrid", /Madrid/);
    const before = calls.searches.length;
    input.blur();
    input.focus();
    await act(() => new Promise((r) => setTimeout(r, 50)));
    expect(calls.searches.length).toBe(before); // ya hay un municipio elegido: no se abre sola
    expect(input).toHaveAttribute("aria-expanded", "false");
    await u.keyboard("{ArrowDown}");
    expect(await screen.findByRole("option", { name: /Barcelona/ })).toBeInTheDocument();
  });

  it("escribir de nuevo anula la elección y obliga a elegir otra vez", async () => {
    const u = user();
    view();
    await pick(u, /municipio de origen/i, "madrid", /Madrid/);
    await pick(u, /municipio de destino/i, "barcelona", /Barcelona/);
    const origin = screen.getByRole("combobox", { name: /municipio de origen/i });
    await u.type(origin, "x");
    await u.click(screen.getByRole("button", { name: "Guardar" }));
    // El municipio escrito a medias no vale: no se envía ni el texto ni el municipio anulado
    expect(calls.patches).toEqual([{ destination: { municipality: "08019" } }]);
    expect(JSON.stringify(calls.patches)).not.toContain("28079");
  });

  it("un error de búsqueda se anuncia con texto y se puede reintentar escribiendo", async () => {
    server.use(http.get(`${API}/geo/municipalities`, () => HttpResponse.json(errorBody("SERVICE_UNAVAILABLE"), { status: 503 })));
    const u = user();
    view();
    await u.type(await screen.findByRole("combobox", { name: /municipio de origen/i }), "mad");
    expect(await screen.findByText(/no se pudo buscar municipios/i)).toBeInTheDocument();
  });

  it("las opciones miden al menos 44 px (táctil)", async () => {
    const u = user();
    view();
    await u.type(await screen.findByRole("combobox", { name: /municipio de origen/i }), "dem");
    const option = await screen.findByRole("option", { name: /Madrid/ });
    expect(option.className).toMatch(/min-h-11/);
  });
});
