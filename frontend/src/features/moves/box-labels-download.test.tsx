import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { seriousViolations } from "@/test/axe";
import { API, apps, errorBody, renderPrivate } from "@/test/helpers";
import { server } from "@/test/server";
import { BoxLabelsDownload } from "./box-labels-download";

const ROOMS = [
  { room_id: "00000000-0000-0000-0000-00000000c001", name: "Cocina <b>grande</b>" },
  { room_id: "00000000-0000-0000-0000-00000000d002", name: "Despacho" },
];

const DESPACHO = "00000000-0000-0000-0000-00000000d002";

interface Seen {
  url: URL;
  authorization: string | null;
  accept: string | null;
}
interface Saved {
  download: string;
  href: string;
}
let seen: Seen[];
let saved: Saved[];
const firstSeen = () => seen[0] as Seen;
const firstSaved = () => saved[0] as Saved;
const pdf = () => new HttpResponse(new Uint8Array([0x25, 0x50, 0x44, 0x46]), { headers: { "content-type": "application/pdf" } });

beforeEach(() => {
  seen = [];
  saved = [];
  URL.createObjectURL = vi.fn(() => "blob:http://localhost/etiquetas");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved.push({ download: this.download, href: this.href });
  });
  server.use(
    http.get(`${API}/moves/m1/box-labels.pdf`, ({ request }) => {
      seen.push({ url: new URL(request.url), authorization: request.headers.get("authorization"), accept: request.headers.get("accept") });
      return pdf();
    }),
  );
});
afterEach(() => {
  vi.restoreAllMocks();
  apps.splice(0).forEach((a) => a.session.dispose());
});

const view = (contentLevel: "minimalista" | "normal" | "abundante" = "normal") =>
  renderPrivate(<BoxLabelsDownload moveId="m1" rooms={ROOMS} contentLevel={contentLevel} />);
const button = () => screen.findByRole("button", { name: "Descargar etiquetas (PDF)" });
/** La región aria-live que describe al botón (la app tiene otras regiones `status`). */
const liveRegion = async () => {
  const id = (await button()).getAttribute("aria-describedby") ?? "";
  return document.getElementById(id) as HTMLElement;
};

describe("controles", () => {
  it("test_ca10_ui_has_labelled_controls_and_explains_reprinting", async () => {
    view();
    await button();
    expect(screen.getByRole("region", { name: "Etiquetas de las cajas" })).toBeInTheDocument();
    expect(screen.getByLabelText("Formato de las etiquetas")).toHaveValue("sheet_a4");
    expect(screen.getByLabelText("Habitación de las etiquetas")).toHaveValue("all");
    expect(screen.getByText(/vuelve a imprimirlas/)).toBeInTheDocument();
    expect(screen.getByText(/conserva su número dentro de toda la mudanza/)).toBeInTheDocument();
  });

  it("lista las habitaciones como texto (un nombre con HTML no se interpreta)", async () => {
    const { container } = view();
    await button();
    expect(screen.getByRole("option", { name: "Cocina <b>grande</b>" })).toBeInTheDocument();
    expect(container.querySelector("b")).toBeNull();
  });

  it("test_ca10_has_no_serious_axe_violations", async () => {
    const { container } = view();
    await button();
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("descarga", () => {
  it("pide el formato por defecto con el token en la cabecera, no en la URL, y guarda con nombre fijo", async () => {
    view();
    await userEvent.click(await button());
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(firstSeen().url.searchParams.get("layout")).toBe("sheet_a4");
    expect(firstSeen().url.searchParams.get("content_level")).toBe("normal");
    expect(firstSeen().url.searchParams.has("room_id")).toBe(false);
    expect(firstSeen().authorization).toBe("Bearer tok-1");
    expect(firstSeen().accept).toBe("application/pdf");
    expect(firstSeen().url.toString()).not.toContain("tok-1");
    expect(firstSaved().download).toBe("moveeasy-etiquetas-hoja-a4.pdf");
    expect(firstSaved().href).toBe("blob:http://localhost/etiquetas");
    expect(URL.revokeObjectURL).toHaveBeenCalled();
  });

  it("test_ca4_single_a6_and_room_filter_are_sent_and_the_filename_follows_the_format", async () => {
    view("abundante");
    const u = userEvent.setup();
    await u.selectOptions(await screen.findByLabelText("Formato de las etiquetas"), "single_a6");
    await u.selectOptions(screen.getByLabelText("Habitación de las etiquetas"), DESPACHO);
    await u.click(screen.getByRole("button", { name: "Descargar etiquetas (PDF)" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    const q = firstSeen().url.searchParams;
    expect([q.get("layout"), q.get("room_id"), q.get("content_level")]).toEqual(["single_a6", DESPACHO, "abundante"]);
    expect(firstSaved().download).toBe("moveeasy-etiquetas-una-a6.pdf");
  });

  it("test_ca10_is_operable_with_the_keyboard", async () => {
    view();
    const u = userEvent.setup();
    const btn = await button();
    await u.tab(); // formato
    await u.tab(); // habitación
    await u.tab(); // botón
    expect(btn).toHaveFocus();
    await u.keyboard("{Enter}");
    await waitFor(() => expect(saved).toHaveLength(1));
    await u.keyboard(" ");
    await waitFor(() => expect(saved).toHaveLength(2));
  });
});

describe("estado anunciado (aria-live)", () => {
  it("test_ca10_announces_generating_then_done_in_a_polite_live_region", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.get(`${API}/moves/m1/box-labels.pdf`, async () => {
        await gate;
        return pdf();
      }),
    );
    view();
    const live = await liveRegion();
    expect(live).toHaveAttribute("aria-live", "polite");
    await userEvent.click(await button());
    expect(await screen.findByText("Generando etiquetas…")).toBeInTheDocument();
    expect(live).toHaveTextContent("Generando etiquetas…");
    expect(await button()).toHaveAttribute("aria-disabled", "true");
    release();
    await waitFor(() => expect(live).toHaveTextContent("Etiquetas descargadas"));
    expect(await button()).toHaveAttribute("aria-disabled", "false");
  });

  it("no lanza una segunda petición mientras hay una en curso y mantiene el foco en el botón", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    let calls = 0;
    server.use(
      http.get(`${API}/moves/m1/box-labels.pdf`, async () => {
        calls++;
        await gate;
        return pdf();
      }),
    );
    view();
    const u = userEvent.setup();
    const btn = await button();
    await u.click(btn);
    await u.click(btn);
    await u.click(btn);
    expect(btn).toHaveFocus();
    release();
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(calls).toBe(1);
  });

  it.each([
    [429, "RATE_LIMITED", /Espera 7 segundos/],
    [422, "NO_BOXES_MATCH", /No hay cajas que etiquetar/],
    [422, "TOO_MANY_BOXES", /demasiadas cajas para un solo PDF/],
    [404, "NOT_FOUND", /No se ha encontrado/],
    [500, "LABEL_RENDER_FAILED", /No se pudieron generar las etiquetas/],
  ])("test_ca10_error_%i_%s_is_announced_in_the_live_region_without_server_text", async (status, code, message) => {
    server.use(
      http.get(`${API}/moves/m1/box-labels.pdf`, () =>
        HttpResponse.json(errorBody(code), { status, headers: status === 429 ? { "retry-after": "7" } : {} }),
      ),
    );
    view();
    await userEvent.click(await button());
    const live = await liveRegion();
    await waitFor(() => expect(live).toHaveTextContent(message));
    expect(live).not.toHaveTextContent("texto crudo del servidor");
    expect(saved).toHaveLength(0);
    expect(await button()).toHaveAttribute("aria-disabled", "false"); // se puede reintentar
  });

  it("un fallo de red se anuncia y se puede reintentar", async () => {
    server.use(http.get(`${API}/moves/m1/box-labels.pdf`, () => HttpResponse.error()));
    view();
    await userEvent.click(await button());
    const live = await liveRegion();
    await waitFor(() => expect(live).toHaveTextContent(/No se puede conectar/));
  });
});
