/** Plantilla común de diálogos (spec 14m §3): estructura, foco, Escape, × y botones. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { seriousViolations } from "@/test/axe";
import { ConfirmDialog } from "./confirm-dialog";
import { Modal } from "./modal";

function Host({ closeButton = true }: { closeButton?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>Abrir</button>
      {open ? (
        <Modal title="Título" icon="pencil" closeButton={closeButton} onClose={() => setOpen(false)}>
          <input aria-label="Campo" data-autofocus />
          <button>Acción</button>
        </Modal>
      ) : null}
    </>
  );
}

describe("Modal", () => {
  it("estructura: icono decorativo, título h2 y × de 44 px; la capa usa el navy de marca", async () => {
    const u = userEvent.setup();
    render(<Host />);
    await u.click(screen.getByRole("button", { name: "Abrir" }));
    const dialog = screen.getByRole("dialog", { name: "Título" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(within(dialog).getByRole("heading", { level: 2, name: "Título" })).toBeInTheDocument();
    expect(dialog.querySelector('span[aria-hidden="true"] svg')).not.toBeNull();
    expect(dialog.parentElement).toHaveClass("bg-blue-950/55");
    expect(within(dialog).getByRole("button", { name: "Cerrar" })).toHaveClass("h-11", "w-11");
  });

  it("el foco inicial no cambia (campo marcado) y el × es el último en el orden de tabulación", async () => {
    const u = userEvent.setup();
    render(<Host />);
    await u.click(screen.getByRole("button", { name: "Abrir" }));
    expect(screen.getByLabelText("Campo")).toHaveFocus();
    await u.tab();
    expect(screen.getByRole("button", { name: "Acción" })).toHaveFocus();
    await u.tab();
    expect(screen.getByRole("button", { name: "Cerrar" })).toHaveFocus();
    await u.tab(); // la trampa de foco da la vuelta
    expect(screen.getByLabelText("Campo")).toHaveFocus();
  });

  it("Escape y × cierran y el foco vuelve al botón que lo abrió; el clic fuera no cierra", async () => {
    const u = userEvent.setup();
    render(<Host />);
    const opener = screen.getByRole("button", { name: "Abrir" });
    await u.click(opener);
    await u.click(screen.getByRole("dialog").parentElement as HTMLElement); // la capa
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await u.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
    await u.click(opener);
    await u.click(screen.getByRole("button", { name: "Cerrar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
  });

  it("closeButton={false} no añade ningún botón «Cerrar» (el detalle de caja ya tiene el suyo)", async () => {
    const u = userEvent.setup();
    render(<Host closeButton={false} />);
    await u.click(screen.getByRole("button", { name: "Abrir" }));
    expect(screen.queryByRole("button", { name: "Cerrar" })).toBeNull();
  });

  it("sin violaciones graves de accesibilidad", async () => {
    const u = userEvent.setup();
    const { baseElement } = render(<Host />);
    await u.click(screen.getByRole("button", { name: "Abrir" }));
    expect(await seriousViolations(baseElement)).toEqual([]);
  });
});

describe("ConfirmDialog", () => {
  const setup = (over: Partial<Parameters<typeof ConfirmDialog>[0]> = {}) => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(
      <ConfirmDialog title="¿Borrar?" confirmLabel="Borrar" pending={false} onConfirm={onConfirm} onCancel={onCancel} {...over}>
        <p>Texto de apoyo</p>
      </ConfirmDialog>,
    );
    return { onConfirm, onCancel };
  };

  it("destructiva: icono trash en tono danger, «Cancelar» con el foco, acción en rojo y orden Cancelar → acción", () => {
    setup();
    const dialog = screen.getByRole("dialog", { name: "¿Borrar?" });
    expect(dialog.querySelector("span.bg-danger-soft svg")).not.toBeNull();
    expect(screen.getByRole("button", { name: "Cancelar" })).toHaveFocus();
    // orden de tabulación: Cancelar → acción → × (el × va el último para no cambiar el foco inicial)
    const buttons = within(dialog).getAllByRole("button").map((b) => b.textContent || b.getAttribute("aria-label"));
    expect(buttons).toEqual(["Cancelar", "Borrar", "Cerrar"]);
    expect(screen.getByRole("button", { name: "Borrar" })).toHaveClass("bg-danger", "text-white", "min-h-11");
    expect(screen.getByRole("button", { name: "Borrar" }).parentElement).toHaveClass("max-sm:flex-col-reverse");
  });

  it("no destructiva (tone primary): botón de marca e icono de información", () => {
    setup({ tone: "primary", confirmLabel: "Aplicar" });
    expect(screen.getByRole("button", { name: "Aplicar" })).toHaveClass("bg-blue-800");
    expect(screen.getByRole("dialog").querySelector("span.bg-blue-100 svg")).not.toBeNull();
  });

  it("mientras guarda, ni Escape ni el × cierran y el error se muestra dentro con role=alert", async () => {
    const { onCancel } = setup({ pending: true, error: "No se pudo" });
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByRole("button", { name: "Cerrar" }));
    expect(onCancel).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("No se pudo");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});
