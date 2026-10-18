/** Spec 11b §4.2 y §6 (componente): carga bajo demanda, accesibilidad, degradación sin clave. */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { seriousViolations } from "@/test/axe";
import { ProvidersMapCard } from "./providers-map-card";

afterEach(() => vi.unstubAllEnvs());

describe("ProvidersMapCard", () => {
  it("con clave no hay iframe hasta pulsar el botón; el iframe tiene title y referrerPolicy", async () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "K");
    const { container } = render(<ProvidersMapCard municipality="Alcalá de Henares" province="Madrid" />);
    expect(container.querySelector("iframe")).toBeNull();
    expect(await seriousViolations(container)).toEqual([]); // axe no admite iframes en jsdom: antes de abrirlo
    await userEvent.click(screen.getByRole("button", { name: "Ver empresas de mudanzas en Alcalá de Henares" }));
    const frame = container.querySelector("iframe");
    expect(frame?.getAttribute("title")).toMatch(/Mapa de Google/);
    expect(frame?.getAttribute("src")).toContain("q=empresas%20de%20mudanzas%20en%20Alcal%C3%A1%20de%20Henares%2C%20Madrid");
    expect(frame?.getAttribute("referrerpolicy")).toBe("no-referrer-when-downgrade");
    expect(frame?.getAttribute("loading")).toBe("lazy");
  });

  it("el selector cambia a alquiler de furgonetas (botón y búsqueda) y oculta el mapa anterior", async () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "K");
    const { container } = render(<ProvidersMapCard municipality="Madrid" province="Madrid" />);
    await userEvent.click(screen.getByRole("button", { name: /Ver empresas de mudanzas/ }));
    await userEvent.click(screen.getByRole("radio", { name: "Alquiler de furgonetas" }));
    expect(container.querySelector("iframe")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Ver alquiler de furgonetas en Madrid" }));
    expect(container.querySelector("iframe")?.getAttribute("src")).toContain("alquiler%20de%20furgonetas");
  });

  it("el enlace externo lleva rel noopener noreferrer y la búsqueda correcta, con o sin iframe", async () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "K");
    render(<ProvidersMapCard municipality="Madrid" province="Madrid" />);
    const link = screen.getByRole("link", { name: /Abrir en Google Maps/ });
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("href")).toContain("query=empresas%20de%20mudanzas%20en%20Madrid%2C%20Madrid");
    await userEvent.click(screen.getByRole("button", { name: /Ver empresas/ }));
    expect(screen.getByRole("link", { name: /Abrir en Google Maps/ })).toBeTruthy();
  });

  it("sin clave solo aparece el enlace: ni botón ni iframe", () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "");
    const { container } = render(<ProvidersMapCard municipality="Madrid" province="Madrid" />);
    expect(screen.queryByRole("button", { name: /Ver / })).toBeNull();
    expect(container.querySelector("iframe")).toBeNull();
    expect(screen.getByRole("link", { name: /Abrir en Google Maps/ })).toBeTruthy();
  });

  it("sin municipio muestra el mensaje y ningún mapa ni enlace", () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "K");
    const { container } = render(<ProvidersMapCard municipality={null} />);
    expect(screen.getByText("Indica el municipio de origen para ver empresas cercanas")).toBeTruthy();
    expect(container.querySelector("iframe")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("muestra el aviso de que no es recomendación ni presupuesto", () => {
    render(<ProvidersMapCard municipality="Madrid" province="Madrid" />);
    expect(screen.getByText(/No son una recomendación ni un presupuesto/)).toBeTruthy();
  });

  it("14j §3.5: la ilustración de la ruta es decorativa, el botón lleva icono y el iframe conserva sus atributos", async () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "K");
    const { container } = render(<ProvidersMapCard municipality="Madrid" province="Madrid" />);
    const img = container.querySelector("img");
    expect(img).toHaveAttribute("src", "/images/illustrations/route.svg");
    expect(img).toHaveAttribute("alt", "");
    expect(img).toHaveAttribute("aria-hidden", "true");
    const button = screen.getByRole("button", { name: "Ver empresas de mudanzas en Madrid" });
    expect(button.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    await userEvent.click(button);
    const frame = container.querySelector("iframe");
    expect(frame).toHaveAttribute("loading", "lazy");
    expect(frame).toHaveAttribute("referrerpolicy", "no-referrer-when-downgrade");
    expect(frame).toHaveAttribute("allowfullscreen");
  });
});
