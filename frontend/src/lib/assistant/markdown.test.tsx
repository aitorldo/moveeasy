import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SafeMarkdown } from "./markdown";

function html(text: string): string {
  return render(<SafeMarkdown text={text} />).container.innerHTML;
}

describe("SafeMarkdown", () => {
  it("renderiza párrafos, negrita, cursiva y código en línea", () => {
    const out = html("Hola **mundo** y *tú* con `código`.\n\nSegundo párrafo");
    expect(out).toContain("<p>Hola <strong>mundo</strong> y <em>tú</em> con <code");
    expect(out).toContain("código</code>.</p>");
    expect(out).toContain("<p>Segundo párrafo</p>");
  });

  it("renderiza listas con viñetas y numeradas", () => {
    const out = html("- uno\n- **dos**\n\n1. primero\n2. segundo");
    expect(out).toMatch(/<ul[^>]*><li>uno<\/li><li><strong>dos<\/strong><\/li><\/ul>/);
    expect(out).toMatch(/<ol[^>]*><li>primero<\/li><li>segundo<\/li><\/ol>/);
  });

  it("une las líneas de un párrafo y respeta el texto sin marcas", () => {
    expect(html("línea uno\nlínea dos")).toContain("<p>línea uno línea dos</p>");
    expect(html("2 * 3 = 6 y a_b_c")).toContain("2 * 3 = 6 y a_b_c");
  });

  it("los marcadores sin cierre se muestran tal cual", () => {
    expect(html("**sin cierre y `sin cierre y [x](")).toContain("**sin cierre y `sin cierre y [x](");
  });

  describe("cargas XSS: todo se muestra como TEXTO", () => {
    const payloads = [
      "<script>alert(1)</script>",
      '<img src=x onerror="alert(1)">',
      "<svg/onload=alert(1)>",
      '<a href="javascript:alert(1)">x</a>',
      "**<b onmouseover=alert(1)>x</b>**",
      "`<script>alert(1)</script>`",
      "<iframe src='https://evil.example'></iframe>",
      "<style>body{display:none}</style>",
      "&lt;script&gt;alert(1)&lt;/script&gt;",
    ];
    it.each(payloads)("%s", (payload) => {
      const { container } = render(<SafeMarkdown text={payload} />);
      expect(container.querySelector("script, img, svg, iframe, style, b, a")).toBeNull();
      expect(container.innerHTML).not.toMatch(/<(script|img|svg|iframe|style)\b/i);
      expect(container.textContent).toContain(payload.replace(/^\*\*|\*\*$|^`|`$/g, "").slice(0, 8));
    });
  });

  describe("enlaces", () => {
    it("admite http y https con rel noopener noreferrer", () => {
      const { container } = render(<SafeMarkdown text="Mira [la guía](https://example.com/a?b=1) o [otra](http://example.org)." />);
      const links = [...container.querySelectorAll("a")];
      expect(links.map((a) => a.getAttribute("href"))).toEqual(["https://example.com/a?b=1", "http://example.org/"]);
      for (const a of links) {
        expect(a.getAttribute("rel")).toBe("noopener noreferrer");
        expect(a.getAttribute("target")).toBe("_blank");
      }
    });

    it.each([
      "[x](javascript:alert(1))",
      "[x](JaVaScRiPt:alert(1))",
      "[x](data:text/html;base64,PHNjcmlwdD4=)",
      "[x](vbscript:msgbox(1))",
      "[x](//evil.example/a)",
      "[x](/ruta/relativa)",
      "[x](file:///etc/passwd)",
      "[x]( javascript:alert(1))",
      "[x](https://)",
    ])("no crea enlace con %s", (payload) => {
      const { container } = render(<SafeMarkdown text={payload} />);
      expect(container.querySelector("a")).toBeNull();
      expect(container.textContent).toContain("[x]");
    });
  });

  it("no genera atributos ni nodos con HTML crudo (nunca dangerouslySetInnerHTML)", () => {
    const { container } = render(<SafeMarkdown text={'<div onclick="x()">hola</div> **negrita**'} />);
    expect(container.querySelectorAll("div")).toHaveLength(1); // solo el contenedor propio
    expect(container.querySelectorAll("[onclick]")).toHaveLength(0);
  });

  it("entradas patológicas se procesan rápido (análisis lineal)", () => {
    const start = performance.now();
    for (const text of ["*".repeat(50_000), "[".repeat(50_000), "`".repeat(50_000), "**a".repeat(20_000), "[a](".repeat(10_000)]) {
      render(<SafeMarkdown text={text} />).unmount();
    }
    expect(performance.now() - start).toBeLessThan(5000);
  });

  it("la anidación está acotada", () => {
    const deep = "*".repeat(20) + "x" + "*".repeat(20);
    expect(() => html(deep)).not.toThrow();
  });
});
