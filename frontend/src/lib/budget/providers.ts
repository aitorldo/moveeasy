/** Búsqueda de empresas de la zona en Google Maps (spec 11b §4.1). Lógica pura, sin React.
 * A Google solo viaja el municipio y la provincia de origen, nunca una dirección. */

export type ProviderKind = "moving_company" | "van_rental";

export type ProviderSearch = {
  kind: ProviderKind;
  query: string;
  /** Maps Embed API (modo `search`); `null` sin clave: el iframe sin clave no está garantizado por Google. */
  embedUrl: string | null;
  /** Búsqueda en Google Maps en pestaña nueva; no necesita clave. */
  mapsUrl: string;
};

const EMBED_BASE = "https://www.google.com/maps/embed/v1/search";
const MAPS_BASE = "https://www.google.com/maps/search/";

/** Los dos escenarios con empresa buscan empresas de mudanzas; «por tu cuenta», alquiler de furgonetas. */
export function providerKind(scenario: string): ProviderKind {
  return scenario === "diy" ? "van_rental" : "moving_company";
}

/** Clave pública de la Embed API (restringida por referrer y a esa API). Se fija en el BUILD. */
export function embedKey(): string {
  return (process.env.NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY ?? "").trim();
}

/** `null` si no hay municipio de origen: no se muestra mapa. Sin provincia se busca solo por municipio. */
export function buildProviderSearch(
  input: { scenario: string; municipality?: string | null; province?: string | null },
  key: string = embedKey(),
): ProviderSearch | null {
  const municipality = input.municipality?.trim();
  if (!municipality) return null;
  const province = input.province?.trim();
  const kind = providerKind(input.scenario);
  const what = kind === "van_rental" ? "alquiler de furgonetas" : "empresas de mudanzas";
  const query = `${what} en ${municipality}${province ? `, ${province}` : ""}`;
  const q = encodeURIComponent(query);
  return {
    kind,
    query,
    embedUrl: key ? `${EMBED_BASE}?key=${encodeURIComponent(key)}&q=${q}&language=es&region=ES` : null,
    mapsUrl: `${MAPS_BASE}?api=1&query=${q}`,
  };
}
