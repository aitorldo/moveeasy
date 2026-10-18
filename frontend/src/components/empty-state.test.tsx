/** Spec 14n §3, §5, §6: estado vacío con ilustración decorativa (variante del patrón de 14m). */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { seriousViolations } from "@/test/axe";
import { DecorativeImage } from "@/components/ui/decorative-image";
import { EmptyState } from "./state-blocks";

describe("EmptyState", () => {
  it("14n AC: muestra el texto y las acciones recibidos; la ilustración va en un contenedor aria-hidden", async () => {
    const { container } = render(
      <EmptyState art={<DecorativeImage name="boxes-pile" width={200} height={171} />} actions={<button type="button">Hacer algo</button>}>
        <p>Aún no hay nada.</p>
      </EmptyState>,
    );
    expect(screen.getByText("Aún no hay nada.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hacer algo" })).toBeInTheDocument();
    const img = container.querySelector("img")!;
    expect(img).toHaveAttribute("alt", "");
    expect(img.closest("[aria-hidden='true']")).not.toBeNull();
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("14n AC: sin ilustración se ve igual de bien (texto sin hueco) y las acciones son opcionales", () => {
    const { container } = render(
      <EmptyState>
        <p>Vacío.</p>
      </EmptyState>,
    );
    expect(screen.getByText("Vacío.")).toBeInTheDocument();
    expect(container.querySelector("[aria-hidden='true']")).toBeNull();
    expect(container.querySelectorAll("button")).toHaveLength(0);
  });

  it("14n AC: las acciones van a ancho completo en < 480 px (apiladas) y en fila desde 480 px", () => {
    const { container } = render(
      <EmptyState actions={<button type="button">A</button>}>
        <p>x</p>
      </EmptyState>,
    );
    const actions = screen.getByRole("button", { name: "A" }).parentElement!;
    expect(actions.className).toContain("flex-col");
    expect(actions.className).toContain("min-[480px]:flex-row");
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
  });
});
