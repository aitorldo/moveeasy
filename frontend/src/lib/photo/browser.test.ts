/** Adaptador de navegador con un entorno simulado (jsdom no tiene canvas ni createImageBitmap). */
import { describe, expect, it, vi } from "vitest";

import { createPhotoProcessor, PhotoError, type BitmapLike, type CanvasLike, type PhotoEnv } from "./browser";
import { MAX_INPUT_BYTES } from "./config";

function fakeEnv(options: { width?: number; height?: number; decodeFails?: number | "always"; blob?: Blob | null } = {}) {
  const { width = 4000, height = 3000 } = options;
  const log: string[] = [];
  const bitmap: BitmapLike = { width, height, close: vi.fn(() => log.push("close")) };
  const canvas = {
    width: 0,
    height: 0,
    sizes: [] as string[],
    getContext: () => ({
      fillStyle: "",
      fillRect() {
        log.push("fill");
      },
      drawImage() {
        log.push("draw");
      },
    }),
    toBlob(cb: (b: Blob | null) => void, type?: string, quality?: number) {
      log.push(`toBlob:${type}:${quality}`);
      cb(options.blob === undefined ? new Blob([new Uint8Array(500)], { type: "image/jpeg" }) : options.blob);
    },
  };
  let decodes = 0;
  const decode = vi.fn(async (_blob: Blob, orientation: boolean) => {
    decodes++;
    log.push(`decode:${orientation}`);
    if (options.decodeFails === "always" || (typeof options.decodeFails === "number" && decodes <= options.decodeFails)) {
      throw new Error("no decodificable");
    }
    return bitmap;
  });
  const env: PhotoEnv = { decode, createCanvas: () => canvas as unknown as CanvasLike };
  return { env, bitmap, canvas, decode, log };
}

const jpeg = (name = "IMG_Juan_Calle.jpg", type = "image/jpeg", size = 2_000_000) => {
  const f = new File([new Uint8Array(8)], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
};

describe("createPhotoProcessor", () => {
  it("reduce 4000×3000 a 1600×1200, reencoda a JPEG y normaliza el nombre (CA-3, CA-10)", async () => {
    const { env, canvas, log } = fakeEnv();
    const result = await createPhotoProcessor(env).process(jpeg());
    expect([result.width, result.height]).toEqual([1600, 1200]);
    expect(result.file.name).toBe("foto.jpg");
    expect(result.file.type).toBe("image/jpeg");
    expect(JSON.stringify(result)).not.toContain("Juan");
    expect(log).toContain("toBlob:image/jpeg:0.8");
    expect(canvas.width).toBe(0); // liberado al terminar
  });

  it("decodifica pidiendo la orientación EXIF (caso 9.1)", async () => {
    const { env, decode } = fakeEnv();
    await createPhotoProcessor(env).process(jpeg());
    expect(decode).toHaveBeenCalledWith(expect.anything(), true);
  });

  it("si el navegador no acepta la opción de orientación, reintenta sin ella", async () => {
    const { env, decode } = fakeEnv({ decodeFails: 1 });
    await createPhotoProcessor(env).process(jpeg());
    expect(decode.mock.calls.map((c) => c[1])).toEqual([true, false]);
  });

  it("pinta fondo blanco antes de dibujar (PNG con transparencia, caso 9.5)", async () => {
    const { env, log } = fakeEnv();
    await createPhotoProcessor(env).process(jpeg("a.png", "image/png"));
    expect(log.indexOf("fill")).toBeGreaterThan(-1);
    expect(log.indexOf("fill")).toBeLessThan(log.indexOf("draw"));
  });

  it("no amplía una foto pequeña y la marca como pequeña (caso 9.4)", async () => {
    const { env } = fakeEnv({ width: 500, height: 400 });
    const result = await createPhotoProcessor(env).process(jpeg());
    expect([result.width, result.height, result.small]).toEqual([500, 400, true]);
    const big = await createPhotoProcessor(fakeEnv().env).process(jpeg());
    expect(big.small).toBe(false);
  });

  it("usa el objetivo y la calidad indicados (calibración)", async () => {
    const { env, log } = fakeEnv();
    const result = await createPhotoProcessor(env).process(jpeg(), { targetLongSidePx: 1280, quality: 0.7 });
    expect([result.width, result.height]).toEqual([1280, 960]);
    expect(log).toContain("toBlob:image/jpeg:0.7");
  });

  it("libera el bitmap siempre: en éxito y en fallo (CA-6)", async () => {
    const ok = fakeEnv();
    await createPhotoProcessor(ok.env).process(jpeg());
    expect(ok.bitmap.close).toHaveBeenCalledTimes(1);
    const bad = fakeEnv({ blob: null });
    await expect(createPhotoProcessor(bad.env).process(jpeg())).rejects.toMatchObject({ code: "PROCESS_FAILED" });
    expect(bad.bitmap.close).toHaveBeenCalledTimes(1);
  });

  it("rechaza ANTES de decodificar un tipo no compatible, un archivo vacío o uno enorme (caso 9.8, 9.6)", async () => {
    const { env, decode } = fakeEnv();
    const processor = createPhotoProcessor(env);
    await expect(processor.process(jpeg("a.heic", "image/heic"))).rejects.toMatchObject({ code: "BAD_TYPE" });
    await expect(processor.process(jpeg("a.jpg", "image/jpeg", 0))).rejects.toMatchObject({ code: "EMPTY" });
    await expect(processor.process(jpeg("a.jpg", "image/jpeg", MAX_INPUT_BYTES + 1))).rejects.toMatchObject({
      code: "TOO_LARGE_INPUT",
    });
    expect(decode).not.toHaveBeenCalled();
  });

  it("si no se puede decodificar: DECODE_FAILED, sin subir el original (D6)", async () => {
    const { env } = fakeEnv({ decodeFails: "always" });
    await expect(createPhotoProcessor(env).process(jpeg())).rejects.toBeInstanceOf(PhotoError);
    await expect(createPhotoProcessor(env).process(jpeg())).rejects.toMatchObject({ code: "DECODE_FAILED" });
  });

  it("el error no contiene el nombre del archivo", async () => {
    const { env } = fakeEnv({ decodeFails: "always" });
    let error: Error | null = null;
    await createPhotoProcessor(env)
      .process(jpeg("IMG_Juan_Calle.jpg"))
      .catch((e: Error) => {
        error = e;
      });
    expect(error).not.toBeNull();
    expect(`${(error as unknown as Error).message} ${(error as unknown as Error).name}`).not.toContain("Juan");
  });

  it("cancelar durante el procesado libera todo y no devuelve resultado (caso 9.14)", async () => {
    const { env, bitmap } = fakeEnv();
    const controller = new AbortController();
    const pending = createPhotoProcessor(env).process(jpeg(), { signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toMatchObject({ code: "ABORTED" });
    expect(bitmap.close).toHaveBeenCalledTimes(1);
  });

  it("sin canvas 2D: PROCESS_FAILED", async () => {
    const { env, canvas } = fakeEnv();
    (canvas as unknown as { getContext: () => null }).getContext = () => null;
    await expect(createPhotoProcessor(env).process(jpeg())).rejects.toMatchObject({ code: "PROCESS_FAILED" });
  });
});
