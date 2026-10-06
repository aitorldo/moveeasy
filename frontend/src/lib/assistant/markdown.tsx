import { Fragment, type ReactNode } from "react";

/**
 * Renderizador de Markdown MÍNIMO y seguro para las respuestas del modelo (spec 07a §10).
 *
 * Genera solo nodos de React: nunca `dangerouslySetInnerHTML` ni `innerHTML`, así que cualquier
 * HTML del modelo se muestra como texto. Admite párrafos, **negrita**, *cursiva*, `código` en línea,
 * listas (`-`, `*`, `1.`) y enlaces `[texto](url)` SOLO con http/https (`rel="noopener noreferrer"`);
 * con cualquier otro esquema se muestra el texto literal. Sin expresiones regulares con
 * retroceso sobre la entrada: el análisis es lineal y la anidación está acotada.
 */

const MAX_DEPTH = 3;
const BULLET = /^\s{0,3}[-*]\s+(.*)$/;
const ORDERED = /^\s{0,3}\d{1,3}[.)]\s+(.*)$/;

function safeUrl(raw: string): string | null {
  const text = raw.trim();
  if (!/^https?:\/\//i.test(text)) return null;
  try {
    const url = new URL(text);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

/** Cierre de un marcador: posición de `marker` tras `from`, o -1. El contenido no puede ser vacío. */
function closing(text: string, marker: string, from: number): number {
  const at = text.indexOf(marker, from);
  return at > from ? at : -1;
}

export function renderInline(text: string, depth = 0, keyBase = "i"): ReactNode[] {
  const out: ReactNode[] = [];
  let plain = "";
  let key = 0;
  const flush = () => {
    if (plain) out.push(plain);
    plain = "";
  };
  const push = (node: ReactNode) => {
    flush();
    out.push(<Fragment key={`${keyBase}-${key++}`}>{node}</Fragment>);
  };

  let i = 0;
  while (i < text.length) {
    const ch = text[i] as string;
    if (ch === "`") {
      const end = closing(text, "`", i + 1);
      if (end !== -1) {
        push(<code className="rounded bg-slate-100 px-1 font-mono text-[0.9em]">{text.slice(i + 1, end)}</code>);
        i = end + 1;
        continue;
      }
    } else if (ch === "*" && depth < MAX_DEPTH) {
      const bold = text.startsWith("**", i);
      const marker = bold ? "**" : "*";
      const end = closing(text, marker, i + marker.length);
      if (end !== -1) {
        const inner = renderInline(text.slice(i + marker.length, end), depth + 1, `${keyBase}-${key}`);
        push(bold ? <strong>{inner}</strong> : <em>{inner}</em>);
        i = end + marker.length;
        continue;
      }
    } else if (ch === "[" && depth < MAX_DEPTH) {
      const close = text.indexOf("](", i + 1);
      const end = close === -1 ? -1 : text.indexOf(")", close + 2);
      if (close > i + 1 && end !== -1) {
        const href = safeUrl(text.slice(close + 2, end));
        if (href) {
          push(
            <a href={href} target="_blank" rel="noopener noreferrer" className="text-blue-900 underline">
              {renderInline(text.slice(i + 1, close), depth + 1, `${keyBase}-${key}`)}
            </a>,
          );
          i = end + 1;
          continue;
        }
      }
    }
    plain += ch;
    i += 1;
  }
  flush();
  return out;
}

type Block = { kind: "p"; lines: string[] } | { kind: "ul" | "ol"; items: string[] };

function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let current = null as Block | null;
  for (const line of text.replace(/\r\n?/g, "\n").split("\n")) {
    if (line.trim() === "") {
      current = null;
      continue;
    }
    const bullet = BULLET.exec(line);
    const ordered = bullet ? null : ORDERED.exec(line);
    const item = bullet?.[1] ?? ordered?.[1];
    if (item !== undefined) {
      const kind = bullet ? "ul" : "ol";
      if (current?.kind === kind) current.items.push(item);
      else {
        current = { kind, items: [item] };
        blocks.push(current);
      }
    } else if (current?.kind === "p") current.lines.push(line.trim());
    else {
      current = { kind: "p", lines: [line.trim()] };
      blocks.push(current);
    }
  }
  return blocks;
}

export function SafeMarkdown({ text }: { text: string }) {
  return (
    <div className="space-y-2 break-words">
      {toBlocks(text).map((block, index) => {
        if (block.kind === "p") return <p key={index}>{renderInline(block.lines.join(" "))}</p>;
        const items = block.items.map((item, n) => <li key={n}>{renderInline(item)}</li>);
        return block.kind === "ul" ? (
          <ul key={index} className="list-disc space-y-1 pl-5">
            {items}
          </ul>
        ) : (
          <ol key={index} className="list-decimal space-y-1 pl-5">
            {items}
          </ol>
        );
      })}
    </div>
  );
}
