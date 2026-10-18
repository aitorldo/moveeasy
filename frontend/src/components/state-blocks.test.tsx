/** Patrón único de estados globales (spec 14m §4). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { seriousViolations } from "@/test/axe";
import { CenteredState, ErrorBlock, LoadingBlock } from "./state-blocks";

describe("LoadingBlock", () => {
  it("el texto de siempre va en role=status y el esqueleto es decorativo (aria-hidden) y sin estilos en línea", () => {
    const { container } = render(<LoadingBlock>Cargando la mudanza…</LoadingBlock>);
    expect(screen.getByRole("status")).toHaveTextContent("Cargando la mudanza…");
    const skeleton = container.querySelector('[aria-hidden="true"]') as HTMLElement;
    expect(skeleton.querySelectorAll(".skeleton").length).toBeGreaterThanOrEqual(3);
    expect(container.querySelector("[style]")).toBeNull();
    expect(container.firstElementChild).toHaveAttribute("aria-busy", "true");
  });

  it("sin violaciones graves de accesibilidad", async () => {
    const { container } = render(<LoadingBlock>Cargando…</LoadingBlock>);
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("ErrorBlock", () => {
  it("role=alert con el mensaje, icono decorativo y «Reintentar» que llama al reintento", async () => {
    const retry = vi.fn();
    render(<ErrorBlock message="No se ha podido cargar." onRetry={retry} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se ha podido cargar.");
    expect(alert.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
    const button = screen.getByRole("button", { name: "Reintentar" });
    expect(button).toHaveClass("min-h-11");
    await userEvent.click(button);
    expect(retry).toHaveBeenCalledOnce();
  });

  it("nunca pinta una clave técnica: solo el mensaje que recibe", () => {
    render(<ErrorBlock message="Algo ha ido mal." onRetry={() => undefined} />);
    expect(screen.getByRole("alert").textContent).not.toMatch(/Error:|undefined|stack/i);
  });
});

describe("CenteredState", () => {
  it("círculo de 72 px decorativo, título h1 por defecto, texto y acciones", () => {
    const { container } = render(
      <CenteredState icon="home" title="Mudanza no encontrada" actions={<button type="button">Ver mis mudanzas</button>}>
        <p>Esta mudanza no existe.</p>
      </CenteredState>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Mudanza no encontrada" })).toBeInTheDocument();
    const circle = container.querySelector("span[aria-hidden='true']") as HTMLElement;
    expect(circle).toHaveClass("h-[72px]", "w-[72px]");
    expect(screen.getByRole("button", { name: "Ver mis mudanzas" })).toBeInTheDocument();
  });
});
