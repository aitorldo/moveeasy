## feat(budget): Mapa de empresas cercanas en el presupuesto (spec 11b)

### Qué hace
- Bloque «Empresas cercanas» en la pantalla del presupuesto: mapa de Google (Maps Embed API, modo `search`, iframe) con empresas de mudanzas o alquiler de furgonetas del **municipio de origen**. Informativo: no cambia ningún cálculo.
- Selector en la tarjeta (los tres escenarios se muestran a la vez; los dos con empresa comparten búsqueda).
- Iframe **bajo demanda** (solo al pulsar «Ver empresas…»); «Abrir en Google Maps» siempre visible. Sin clave, solo ese enlace y la app no falla.
- A Google solo se envían **municipio y provincia** (ya disponibles en `origin.province_name`). Sin Places API, sin caché, sin tablas, sin llamadas del backend a Google. **Backend sin cambios, sin dependencias nuevas.**
- `buildProviderSearch` (función pura en `lib/budget/providers.ts`) y `ProvidersMapCard`.
- CSP: `frame-src https://www.google.com` solo en `/moves/*/budget`.
- Aviso de privacidad del formulario matizado (antes decía «No enviamos ningún dato a servicios externos»).

### Decisiones
- Selector en la tarjeta porque la pantalla no tiene escenario activo.
- Excepción en spec 04 RN-11: `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` es pública por diseño (restringida por referrer y a la Embed API).

### Despliegue
- Variable **opcional** `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY`, fijada en el **build** (`ARG` en el Dockerfile, build arg en `web-pro`/`web-supabase`, entorno en `web-dev`). En la nube hay que pasarla como `--build-arg`; no sirve como variable de Cloud Run.
- Crear la clave: Maps Embed API, restringida por referrer HTTP y a esa API, con alerta de presupuesto (ver README).

### Verificación
`make lint` OK · pytest 4144 (cobertura 99,22 %) · vitest 855 · tsc/eslint limpios · compose válido · imagen web construida con y sin clave. Casos manuales: bloque AB de `docs/pruebas-manuales.md` (PM-AB01 a PM-AB06, pendientes del autor).

### Riesgos OWASP
- Configuración insegura: CSP limitada a un origen y a una sola pantalla; sin clave no hay iframe.
- Clave expuesta: pública por diseño; restricción por referrer y por API en Google.
- Privacidad: solo municipio y provincia; carga bajo demanda y aviso visible.
- Inyección: `q` y `key` con `encodeURIComponent`; enlaces con `rel="noopener noreferrer"`.
- SSRF: el backend no llama a Google.

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
