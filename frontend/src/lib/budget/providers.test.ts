/** Spec 11b §6 (criterios: mapa por escenario con el texto correcto; sin clave; solo municipio y provincia). */
import { afterEach, describe, expect, it, vi } from "vitest";

import { buildProviderSearch, embedKey, providerKind } from "./providers";

afterEach(() => vi.unstubAllEnvs());

describe("buildProviderSearch (spec 11b §4.1)", () => {
  it("escenarios con empresa -> empresas de mudanzas", () => {
    for (const scenario of ["company_full", "company_transport"]) {
      const r = buildProviderSearch({ scenario, municipality: "Madrid", province: "Madrid" }, "K");
      expect(r?.kind).toBe("moving_company");
      expect(r?.query).toBe("empresas de mudanzas en Madrid, Madrid");
    }
  });

  it("por tu cuenta -> alquiler de furgonetas", () => {
    const r = buildProviderSearch({ scenario: "diy", municipality: "Madrid", province: "Madrid" }, "K");
    expect(r?.kind).toBe("van_rental");
    expect(r?.query).toBe("alquiler de furgonetas en Madrid, Madrid");
    expect(providerKind("diy")).toBe("van_rental");
  });

  it("codifica tildes, espacios y comas", () => {
    const r = buildProviderSearch({ scenario: "company_full", municipality: "Alcalá de Henares", province: "Madrid" }, "K");
    expect(r?.embedUrl).toBe(
      "https://www.google.com/maps/embed/v1/search?key=K&q=empresas%20de%20mudanzas%20en%20Alcal%C3%A1%20de%20Henares%2C%20Madrid&language=es&region=ES",
    );
    expect(r?.mapsUrl).toBe(
      "https://www.google.com/maps/search/?api=1&query=empresas%20de%20mudanzas%20en%20Alcal%C3%A1%20de%20Henares%2C%20Madrid",
    );
  });

  it("sin municipio no hay búsqueda", () => {
    expect(buildProviderSearch({ scenario: "diy", municipality: "" }, "K")).toBeNull();
    expect(buildProviderSearch({ scenario: "diy", municipality: "  " }, "K")).toBeNull();
    expect(buildProviderSearch({ scenario: "diy", municipality: null }, "K")).toBeNull();
    expect(buildProviderSearch({ scenario: "diy" }, "K")).toBeNull();
  });

  it("sin provincia busca solo por municipio", () => {
    const r = buildProviderSearch({ scenario: "company_full", municipality: "Madrid" }, "K");
    expect(r?.query).toBe("empresas de mudanzas en Madrid");
  });

  it("sin clave: embedUrl nulo y mapsUrl presente", () => {
    const r = buildProviderSearch({ scenario: "company_full", municipality: "Madrid", province: "Madrid" }, "");
    expect(r?.embedUrl).toBeNull();
    expect(r?.mapsUrl).toContain("https://www.google.com/maps/search/?api=1&query=");
  });

  it("solo viajan municipio y provincia en la URL", () => {
    const r = buildProviderSearch({ scenario: "diy", municipality: "Madrid", province: "Madrid" }, "K");
    expect(decodeURIComponent(r?.mapsUrl ?? "")).toBe(
      "https://www.google.com/maps/search/?api=1&query=alquiler de furgonetas en Madrid, Madrid",
    );
  });

  it("toma la clave de NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY y vacía equivale a sin clave", () => {
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", " abc ");
    expect(embedKey()).toBe("abc");
    expect(buildProviderSearch({ scenario: "diy", municipality: "Madrid" })?.embedUrl).toContain("key=abc&");
    vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY", "");
    expect(buildProviderSearch({ scenario: "diy", municipality: "Madrid" })?.embedUrl).toBeNull();
  });
});
