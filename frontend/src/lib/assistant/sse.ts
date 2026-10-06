/**
 * Lector de *Server-Sent Events* sobre `fetch` (spec 07a §10): `EventSource` no admite la cabecera
 * `Authorization`. Sin React. Solo se aceptan los eventos que el servidor define; cualquier otra
 * cosa (eventos desconocidos, JSON roto, campos de tipo erróneo) se ignora.
 */

export type AssistantEvent =
  | { type: "token"; text: string }
  | { type: "citation"; documentId: string; title: string; sourceRef: string }
  | { type: "tool_status"; tool: string; label: string; state: "running" | "done" | "failed" }
  | { type: "done"; messageId: string; inputTokens: number; outputTokens: number }
  | { type: "error"; code: string; message: string };

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null;
const isString = (v: unknown): v is string => typeof v === "string";
const isCount = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v >= 0;

/** Traduce un evento ya separado (nombre + JSON) a un evento tipado, o `null` si no es válido. */
export function toAssistantEvent(name: string, raw: string): AssistantEvent | null {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isObject(data)) return null;
  switch (name) {
    case "token":
      return isString(data.text) ? { type: "token", text: data.text } : null;
    case "citation":
      return isString(data.document_id) && isString(data.title) && isString(data.source_ref)
        ? { type: "citation", documentId: data.document_id, title: data.title, sourceRef: data.source_ref }
        : null;
    case "tool_status":
      return isString(data.tool) &&
        isString(data.label) &&
        (data.state === "running" || data.state === "done" || data.state === "failed")
        ? { type: "tool_status", tool: data.tool, label: data.label, state: data.state }
        : null;
    case "done": {
      const usage = isObject(data.usage) ? data.usage : {};
      return isString(data.message_id)
        ? {
            type: "done",
            messageId: data.message_id,
            inputTokens: isCount(usage.input_tokens) ? usage.input_tokens : 0,
            outputTokens: isCount(usage.output_tokens) ? usage.output_tokens : 0,
          }
        : null;
    }
    case "error":
      return isString(data.code) && isString(data.message)
        ? { type: "error", code: data.code, message: data.message }
        : null;
    default:
      return null;
  }
}

/** Una línea `campo: valor` de un bloque SSE (el primer espacio tras los dos puntos no cuenta). */
function parseBlock(block: string): AssistantEvent | null {
  let name = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line === "" || line.startsWith(":")) continue; // comentario o latido
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") name = value;
    else if (field === "data") data.push(value);
  }
  return data.length === 0 ? null : toAssistantEvent(name, data.join("\n"));
}

/**
 * Lee el cuerpo y produce los eventos a medida que llegan. Soporta fragmentos que cortan un evento
 * (o un carácter UTF-8) por la mitad y saltos de línea `\n`, `\r\n` y `\r`. Un evento incompleto al
 * cerrarse la conexión se descarta (como manda la especificación).
 */
export async function* readAssistantEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<AssistantEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = buffer.replace(/\r\n?/g, "\n");
      let end = buffer.indexOf("\n\n");
      while (end !== -1) {
        const event = parseBlock(buffer.slice(0, end));
        buffer = buffer.slice(end + 2);
        if (event) yield event;
        end = buffer.indexOf("\n\n");
      }
    }
  } finally {
    // Si el consumidor deja de leer (cancelación), se cancela la petición subyacente
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
