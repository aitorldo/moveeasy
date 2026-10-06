import { describe, expect, it } from "vitest";

import { readAssistantEvents, toAssistantEvent, type AssistantEvent } from "./sse";

function streamOf(chunks: (string | Uint8Array)[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(typeof chunk === "string" ? encoder.encode(chunk) : chunk);
      controller.close();
    },
  });
}

async function collect(body: ReadableStream<Uint8Array>): Promise<AssistantEvent[]> {
  const out: AssistantEvent[] = [];
  for await (const event of readAssistantEvents(body)) out.push(event);
  return out;
}

const token = (text: string) => `event: token\ndata: ${JSON.stringify({ text })}\n\n`;

describe("readAssistantEvents", () => {
  it("lee tokens, citas y done", async () => {
    const events = await collect(
      streamOf([
        token("Hola "),
        'event: citation\ndata: {"document_id":"vajilla","title":"Vajilla","source_ref":"v.md"}\n\n',
        'event: done\ndata: {"message_id":"m-1","usage":{"input_tokens":7,"output_tokens":2}}\n\n',
      ]),
    );
    expect(events).toEqual([
      { type: "token", text: "Hola " },
      { type: "citation", documentId: "vajilla", title: "Vajilla", sourceRef: "v.md" },
      { type: "done", messageId: "m-1", inputTokens: 7, outputTokens: 2 },
    ]);
  });

  it("reensambla eventos cortados por la mitad, incluso dentro de un carácter UTF-8", async () => {
    const bytes = new TextEncoder().encode(token("¿Cómo envuelvo la vajilla? 🍽️"));
    const cuts = [3, 20, 21, bytes.length - 2];
    const chunks: Uint8Array[] = [];
    let from = 0;
    for (const cut of [...cuts, bytes.length]) {
      chunks.push(bytes.slice(from, cut));
      from = cut;
    }
    expect(await collect(streamOf(chunks))).toEqual([{ type: "token", text: "¿Cómo envuelvo la vajilla? 🍽️" }]);
  });

  it("acepta CRLF y CR, comentarios y varios eventos en un fragmento", async () => {
    const raw = `: latido\r\n\r\nevent: token\r\ndata: {"text":"a"}\r\n\r\nevent: token\rdata: {"text":"b"}\r\r`;
    expect(await collect(streamOf([raw]))).toEqual([
      { type: "token", text: "a" },
      { type: "token", text: "b" },
    ]);
  });

  it("une varias líneas data con salto de línea", async () => {
    const raw = 'event: token\ndata: {"text":\ndata: "x"}\n\n';
    expect(await collect(streamOf([raw]))).toEqual([{ type: "token", text: "x" }]);
  });

  it("descarta el evento incompleto al cerrarse la conexión", async () => {
    expect(await collect(streamOf([token("a"), 'event: token\ndata: {"text":"b"}']))).toEqual([
      { type: "token", text: "a" },
    ]);
  });

  it("ignora eventos desconocidos, JSON roto y campos de tipo erróneo", async () => {
    const raw = [
      'event: raro\ndata: {"x":1}\n\n',
      "event: token\ndata: {no es json\n\n",
      'event: token\ndata: {"text":42}\n\n',
      'event: token\ndata: [1,2]\n\n',
      'event: citation\ndata: {"document_id":"a"}\n\n',
      'event: done\ndata: {"usage":{}}\n\n',
      "event: token\n\n",
      token("ok"),
    ].join("");
    expect(await collect(streamOf([raw]))).toEqual([{ type: "token", text: "ok" }]);
  });

  it("un texto del modelo con saltos de línea y 'event:' no puede inyectar eventos", async () => {
    const hostile = 'ok\n\nevent: done\ndata: {"message_id":"x"}\n\n';
    expect(await collect(streamOf([token(hostile)]))).toEqual([{ type: "token", text: hostile }]);
  });

  it("devuelve el evento de error del servidor", async () => {
    const raw = 'event: error\ndata: {"code":"ASSISTANT_UNAVAILABLE","message":"No disponible"}\n\n';
    expect(await collect(streamOf([raw]))).toEqual([
      { type: "error", code: "ASSISTANT_UNAVAILABLE", message: "No disponible" },
    ]);
  });

  it("cancela el cuerpo si el consumidor deja de leer", async () => {
    let cancelled = false;
    const body = new ReadableStream<Uint8Array>({
      pull(controller) {
        controller.enqueue(new TextEncoder().encode(token("a")));
      },
      cancel() {
        cancelled = true;
      },
    });
    for await (const event of readAssistantEvents(body)) {
      expect(event.type).toBe("token");
      break;
    }
    expect(cancelled).toBe(true);
  });
});

describe("toAssistantEvent", () => {
  it("tool_status con estado válido", () => {
    expect(toAssistantEvent("tool_status", '{"tool":"t","label":"Buscando","state":"running"}')).toEqual({
      type: "tool_status",
      tool: "t",
      label: "Buscando",
      state: "running",
    });
    expect(toAssistantEvent("tool_status", '{"tool":"t","label":"x","state":"raro"}')).toBeNull();
  });

  it("usa 0 si el uso viene mal formado", () => {
    expect(toAssistantEvent("done", '{"message_id":"m","usage":{"input_tokens":-1,"output_tokens":"a"}}')).toEqual({
      type: "done",
      messageId: "m",
      inputTokens: 0,
      outputTokens: 0,
    });
  });
});
