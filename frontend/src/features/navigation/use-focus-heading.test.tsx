import { act, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";

import { nav, resetNav } from "@/test/helpers";
import { useFocusHeadingOnStep } from "./use-focus-heading";

const M = "11111111-1111-4111-8111-111111111111";

function Harness({ later = false }: { later?: boolean }) {
  useFocusHeadingOnStep();
  const [show, setShow] = useState(!later);
  return (
    <main>
      {show ? <h1>Pantalla</h1> : <p>cargando</p>}
      <button onClick={() => setShow(true)}>aparece</button>
    </main>
  );
}

beforeEach(() => resetNav());

describe("Foco al h1 al cambiar de paso (R10.5, AC-25)", () => {
  it("AC-25: al cambiar de paso el foco pasa al h1 de la nueva pantalla", async () => {
    nav.pathname = `/moves/${M}/rooms`;
    const { rerender } = render(<Harness />);
    expect(screen.getByRole("heading", { level: 1 })).not.toHaveFocus(); // carga inicial: sin robar el foco
    nav.pathname = `/moves/${M}/budget`;
    rerender(<Harness />);
    await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toHaveFocus());
    expect(screen.getByRole("heading", { level: 1 })).toHaveAttribute("tabindex", "-1");
  });

  it("espera al h1 si la pantalla aún está cargando (los datos llegan después)", async () => {
    nav.pathname = `/moves/${M}/rooms`;
    const { rerender } = render(<Harness later />);
    nav.pathname = `/moves/${M}/packing`;
    rerender(<Harness later />);
    expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
    act(() => screen.getByRole("button", { name: "aparece" }).click());
    await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toHaveFocus());
  });

  it("R10.5 (fase F): al cambiar de habitación (/rooms/A → /rooms/B) el foco pasa al h1 de la nueva", async () => {
    nav.pathname = `/moves/${M}/rooms/55555555-5555-4555-8555-555555555555`;
    const { rerender } = render(<Harness />);
    expect(screen.getByRole("heading", { level: 1 })).not.toHaveFocus();
    nav.pathname = `/moves/${M}/rooms/66666666-6666-4666-8666-666666666666`;
    rerender(<Harness />);
    await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toHaveFocus());
  });

  it("no mueve el foco al navegar dentro del mismo paso (p. ej. de /rooms a /rooms/[roomId])", async () => {
    nav.pathname = `/moves/${M}/rooms`;
    const { rerender } = render(<Harness />);
    nav.pathname = `/moves/${M}/rooms/55555555-5555-4555-8555-555555555555`;
    rerender(<Harness />);
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.getByRole("heading", { level: 1 })).not.toHaveFocus();
  });

  it("no actúa fuera de /moves/[id]/* ni cuando la mudanza no tiene paso (redirección)", async () => {
    nav.pathname = "/account";
    const { rerender } = render(<Harness />);
    nav.pathname = `/moves/${M}`;
    rerender(<Harness />);
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.getByRole("heading", { level: 1 })).not.toHaveFocus();
  });
});
