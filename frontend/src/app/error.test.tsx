/** Pantalla de error inesperado y 404 (spec 14m §5, hallazgo A10). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { seriousViolations } from "@/test/axe";
import ErrorPage from "./error";
import GlobalError from "./global-error";
import NotFound from "./not-found";

const boom = Object.assign(new Error("SECRETO: select * from users where id=42"), { digest: "abc123digest" });

describe("app/error.tsx", () => {
  it("muestra solo el texto fijo: ni error.message ni digest, y el foco pasa al encabezado", () => {
    const { container } = render(<ErrorPage error={boom} reset={() => undefined} />);
    const heading = screen.getByRole("heading", { level: 1, name: "Algo ha ido mal" });
    expect(screen.getByRole("alert")).toContainElement(heading); // el aviso envuelve al h1 sin quitarle su rol de encabezado
    expect(heading).toHaveFocus();
    expect(screen.getByText("Ha ocurrido un error inesperado. Tus datos guardados no se han perdido.")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/SECRETO|select|abc123digest/);
  });

  it("«Reintentar» llama a reset() e «Ir al inicio» enlaza a la raíz", async () => {
    const reset = vi.fn();
    render(<ErrorPage error={boom} reset={reset} />);
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(reset).toHaveBeenCalledOnce();
    expect(screen.getByRole("link", { name: "Ir al inicio" })).toHaveAttribute("href", "/");
  });

  it("objetivos de 44 px y sin violaciones graves de accesibilidad", async () => {
    const { container } = render(<ErrorPage error={boom} reset={() => undefined} />);
    expect(screen.getByRole("button", { name: "Reintentar" })).toHaveClass("min-h-11");
    expect(screen.getByRole("link", { name: "Ir al inicio" })).toHaveClass("min-h-11");
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("app/global-error.tsx", () => {
  it("es un documento mínimo con el mismo texto fijo y sin error.message ni digest", () => {
    const html = renderToStaticMarkup(<GlobalError error={boom} reset={() => undefined} />);
    expect(html).toContain("Algo ha ido mal");
    expect(html).toContain("Ha ocurrido un error inesperado. Tus datos guardados no se han perdido.");
    expect(html).toContain('href="/"');
    expect(html).not.toMatch(/SECRETO|select|abc123digest/);
    expect(html).not.toMatch(/style=|data:/);
  });
});

describe("app/not-found.tsx", () => {
  it("conserva el título y el enlace actuales, con el patrón centrado", () => {
    render(<NotFound />);
    expect(screen.getByRole("heading", { level: 1, name: "Página no encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Volver al inicio" })).toHaveAttribute("href", "/");
  });
});
