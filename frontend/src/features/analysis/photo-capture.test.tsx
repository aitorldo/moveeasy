/** PhotoCapture: cámara/galería, una foto cada vez, sustituir y quitar (spec 10, CA-1 a CA-7, CA-12). */
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProfileProvider } from "@/features/account/profile-context";
import { RequireAuth } from "@/features/auth/require-auth";
import { AppProvider } from "@/features/auth/session-context";
import { PlanProvider } from "@/features/plan/plan-context";
import { createApp } from "@/lib/app";
import { PhotoError, type PhotoProcessor, type ProcessedPhoto } from "@/lib/photo/browser";
import { seriousViolations } from "@/test/axe";
import { apps, errorBody, loggedIn, resetNav } from "@/test/helpers";
import { ORIGIN, server } from "@/test/server";
import { AnalyzePage } from "./analyze-page";

const ME = `${ORIGIN}/api/v1/users/me`;
const ANALYZE = `${ORIGIN}/api/v1/rooms/analyze`;
const profile = { id: "u1", email: "a@example.com", created_at: "2026-10-01T10:00:00Z", analysis_quota: { limit: 20, used: 0, resets_at: "2026-10-04T00:00:00Z" } };
const analysis = { room_type: "salon", catalog_version: "1.0.0", total_volume_m3: "0.00", warnings: ["NO_ITEMS_DETECTED"], items: [] };

const original = (name = "IMG_Juan_Calle.jpg", type = "image/jpeg") => new File([new Uint8Array(8)], name, { type });
const processed = (small = false): ProcessedPhoto => ({
  file: new File([new Uint8Array(1200)], "foto.jpg", { type: "image/jpeg" }),
  width: 1600,
  height: 1200,
  small,
});

function renderWith(photo?: PhotoProcessor) {
  const app = createApp(photo ? { photo } : {});
  apps.push(app);
  return {
    app,
    ...render(
      <AppProvider app={app}>
        <RequireAuth>
          <ProfileProvider>
            <PlanProvider>
              <AnalyzePage />
            </PlanProvider>
          </ProfileProvider>
        </RequireAuth>
      </AppProvider>,
    ),
  };
}

const user = () => userEvent.setup({ applyAccept: false });
const gallery = () => screen.findByTestId("photo-gallery-input");

function coarse(matches: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: matches && query.includes("coarse"),
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }));
}

beforeEach(() => {
  resetNav();
  loggedIn();
  server.use(http.get(ME, () => HttpResponse.json(profile)));
});
afterEach(() => {
  apps.splice(0).forEach((a) => a.session.dispose());
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("controles (CA-1, CA-2)", () => {
  it("en móvil (puntero táctil) hay «Hacer foto» con la cámara trasera y una sola foto por toque", async () => {
    coarse(true);
    renderWith();
    const camera = await screen.findByTestId("photo-camera-input");
    expect(camera).toHaveAttribute("accept", "image/*");
    expect(camera).toHaveAttribute("capture", "environment");
    expect(camera).not.toHaveAttribute("multiple");
    expect(screen.getByRole("button", { name: /hacer foto de la habitación/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /elegir foto de la galería/i })).toBeInTheDocument();
    expect(await gallery()).not.toHaveAttribute("capture");
    expect(await gallery()).not.toHaveAttribute("multiple");
  });

  it("los botones abren los selectores del sistema", async () => {
    coarse(true);
    const clicks: string[] = [];
    vi.spyOn(HTMLInputElement.prototype, "click").mockImplementation(function (this: HTMLInputElement) {
      clicks.push(this.getAttribute("capture") ? "camera" : "gallery");
    });
    const u = user();
    renderWith();
    await u.click(await screen.findByRole("button", { name: /hacer foto/i }));
    await u.click(screen.getByRole("button", { name: /elegir foto de la galería/i }));
    expect(clicks).toEqual(["camera", "gallery"]);
  });

  it("en escritorio no se ofrece «Hacer foto» (CA-2)", async () => {
    coarse(false);
    renderWith();
    expect(await screen.findByRole("button", { name: /elegir archivo/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /hacer foto/i })).not.toBeInTheDocument();
  });

  it("los botones son táctiles (>= 44 px) y tienen nombre accesible (CA-12)", async () => {
    coarse(true);
    renderWith();
    for (const button of [await screen.findByRole("button", { name: /hacer foto/i }), screen.getByRole("button", { name: /galería/i })]) {
      expect(button.className).toMatch(/min-h-11/);
      expect(button.className).toMatch(/min-w-11/);
    }
  });
});

describe("una foto cada vez", () => {
  it("foto de la cámara: se procesa, queda lista y el foco vuelve al botón de origen (WCAG 2.4.3)", async () => {
    coarse(true);
    vi.spyOn(HTMLInputElement.prototype, "click").mockImplementation(() => {});
    const u = user();
    renderWith();
    const button = await screen.findByRole("button", { name: /hacer foto de la habitación/i });
    await u.click(button);
    await u.upload(await screen.findByTestId("photo-camera-input"), original());
    expect(await screen.findByRole("img", { name: /vista previa/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /analizar/i })).toBeEnabled();
    expect(button).toHaveFocus();
  });

  it("al sustituir mientras se procesa, la primera se cancela y solo cuenta la segunda (caso 9.14, CA-6)", async () => {
    const signals: AbortSignal[] = [];
    const resolvers: Array<(p: ProcessedPhoto) => void> = [];
    const photo: PhotoProcessor = {
      process: (_file, options) =>
        new Promise<ProcessedPhoto>((resolve) => {
          signals.push(options?.signal as AbortSignal);
          resolvers.push(resolve);
        }),
    };
    const revoke = vi.spyOn(URL, "revokeObjectURL");
    const u = user();
    renderWith(photo);
    await u.upload(await gallery(), original("a.jpg"));
    expect(await screen.findByText(/procesando la foto/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /analizar/i })).toBeDisabled(); // CA-7
    await u.upload(await gallery(), original("b.jpg"));
    expect(signals[0]?.aborted).toBe(true);
    await act(async () => {
      resolvers[0]?.(processed()); // llega tarde: se ignora
    });
    expect(screen.queryByRole("img", { name: /vista previa/i })).not.toBeInTheDocument();
    await act(async () => {
      resolvers[1]?.(processed());
    });
    expect(await screen.findByRole("img", { name: /vista previa/i })).toBeInTheDocument();
    expect(screen.getAllByRole("img", { name: /vista previa/i })).toHaveLength(1);
    expect(revoke).not.toHaveBeenCalledWith(expect.stringMatching(/undefined/));
  });

  it("«Quitar foto» la elimina, libera la miniatura y lo anuncia (CA-6)", async () => {
    const revoke = vi.spyOn(URL, "revokeObjectURL");
    const u = user();
    renderWith();
    await u.upload(await gallery(), original());
    const img = await screen.findByRole("img", { name: /vista previa/i });
    const src = img.getAttribute("src");
    await u.click(screen.getByRole("button", { name: /quitar foto/i }));
    expect(screen.queryByRole("img", { name: /vista previa/i })).not.toBeInTheDocument();
    expect(revoke).toHaveBeenCalledWith(src);
    expect(screen.getByRole("status", { name: "" })).toHaveTextContent(/foto quitada/i);
    expect(screen.getByRole("button", { name: /analizar/i })).toBeDisabled();
  });

  it("«Cambiar foto» aparece con una foto lista y sustituye a la anterior con aviso (CA-5)", async () => {
    const u = user();
    renderWith();
    await u.upload(await gallery(), original("a.jpg"));
    await screen.findByRole("img", { name: /vista previa/i });
    expect(screen.getByRole("button", { name: /cambiar foto/i })).toBeInTheDocument();
    await u.upload(await gallery(), original("b.jpg"));
    expect(await screen.findByText(/foto sustituida/i)).toBeInTheDocument();
    expect(screen.getAllByRole("img", { name: /vista previa/i })).toHaveLength(1);
  });

  it("al desmontar se libera la miniatura", async () => {
    const revoke = vi.spyOn(URL, "revokeObjectURL");
    const u = user();
    const view = renderWith();
    await u.upload(await gallery(), original());
    const src = (await screen.findByRole("img", { name: /vista previa/i })).getAttribute("src");
    view.unmount();
    expect(revoke).toHaveBeenCalledWith(src);
  });

  it("cancelar el selector (sin archivo) no toca la foto actual", async () => {
    const u = user();
    renderWith();
    await u.upload(await gallery(), original());
    await screen.findByRole("img", { name: /vista previa/i });
    await u.upload(await gallery(), []);
    expect(screen.getByRole("img", { name: /vista previa/i })).toBeInTheDocument();
  });
});

describe("fallos del preprocesado (D6, CA-7)", () => {
  it.each([
    ["DECODE_FAILED", /formato no compatible/i],
    ["PROCESS_FAILED", /no se pudo procesar la foto/i],
  ] as const)("%s: error claro, no se envía nada y «Analizar» sigue deshabilitado", async (code, message) => {
    let called = false;
    server.use(http.post(ANALYZE, () => ((called = true), HttpResponse.json(analysis))));
    const photo: PhotoProcessor = { process: () => Promise.reject(new PhotoError(code)) };
    const u = user();
    renderWith(photo);
    await u.upload(await gallery(), original());
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByRole("button", { name: /analizar/i })).toBeDisabled();
    expect(called).toBe(false);
  });

  it("el error no muestra el nombre del archivo original (caso 9.15)", async () => {
    const photo: PhotoProcessor = { process: () => Promise.reject(new PhotoError("DECODE_FAILED")) };
    const u = user();
    renderWith(photo);
    await u.upload(await gallery(), original("IMG_Juan_Calle.jpg"));
    expect(await screen.findByRole("alert")).not.toHaveTextContent(/juan/i);
  });
});

describe("foto pequeña (caso 9.4)", () => {
  it("avisa con icono y texto, sin bloquear", async () => {
    const photo: PhotoProcessor = { process: async () => processed(true) };
    const u = user();
    renderWith(photo);
    await u.upload(await gallery(), original());
    expect(await screen.findByText(/foto pequeña: puede perderse detalle/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /analizar/i })).toBeEnabled();
  });
});

describe("envío (CA-3, CA-10, casos 9.17 y 9.18)", () => {
  async function analyzeWith(handler: Parameters<typeof http.post>[1], photo?: PhotoProcessor) {
    server.use(http.post(ANALYZE, handler));
    const u = user();
    const { app } = renderWith(photo);
    const sent = vi.spyOn(app.api, "analyzeRoom");
    await u.upload(await gallery(), original("IMG_Juan_Calle.jpg"));
    await screen.findByRole("img", { name: /vista previa/i });
    await u.click(screen.getByRole("button", { name: /analizar/i }));
    return { u, sent };
  }

  it("sube el JPEG reducido con nombre normalizado, nunca el original", async () => {
    let seen: { body: string; length: number } | undefined;
    const { sent } = await analyzeWith(async ({ request }) => {
      const buffer = await request.arrayBuffer();
      seen = { body: Buffer.from(buffer).toString("latin1"), length: buffer.byteLength };
      return HttpResponse.json(analysis);
    });
    await screen.findAllByText(/no se ha detectado ningún objeto/i);
    const [file] = sent.mock.calls[0] as unknown as [File];
    expect([file.name, file.type, file.size]).toEqual(["foto.jpg", "image/jpeg", 1000]); // la foto reducida (1000 bytes simulados)
    expect(seen?.body).toMatch(/content-type: image\/jpeg/i);
    expect(seen?.body).not.toMatch(/Juan|IMG_/);
    expect(seen?.length).toBeLessThan(5000); // va la foto reducida, no un original
  });

  it("429/cuota o red: el mensaje es claro y la foto sigue ahí para reintentar", async () => {
    await analyzeWith(() => HttpResponse.json(errorBody("RATE_LIMITED"), { status: 429, headers: { "retry-after": "5" } }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/demasiados intentos/i);
    expect(screen.getByRole("img", { name: /vista previa/i })).toBeInTheDocument();
  });

  it("error de red: recuperable con la foto conservada", async () => {
    await analyzeWith(() => HttpResponse.error());
    expect(await screen.findByRole("alert")).toHaveTextContent(/no se puede conectar/i);
    expect(screen.getByRole("img", { name: /vista previa/i })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: /analizar/i })).toBeEnabled());
  });
});

describe("accesibilidad (CA-12)", () => {
  it("sin violaciones graves con la foto lista", async () => {
    coarse(true);
    const u = user();
    const view = renderWith();
    await u.upload(await gallery(), original());
    await screen.findByRole("img", { name: /vista previa/i });
    expect(await seriousViolations(view.container)).toEqual([]);
  });

  it("las entradas reales están ocultas al árbol de accesibilidad y fuera del orden de tabulación", async () => {
    renderWith();
    for (const input of [await gallery(), screen.getByTestId("photo-camera-input")]) {
      expect(input).toHaveAttribute("aria-hidden", "true");
      expect(input).toHaveAttribute("tabindex", "-1");
    }
  });

  it("se puede usar solo con teclado: los botones reciben foco", async () => {
    const u = user();
    renderWith();
    await screen.findByRole("button", { name: /elegir archivo/i });
    await u.tab(); // tipo de habitación
    await u.tab(); // primer control de foto: los inputs ocultos no entran en la tabulación
    expect(screen.getByRole("button", { name: /elegir archivo/i })).toHaveFocus();
  });
});
