# Spec 11b — Mapa de empresas de mudanzas y alquiler de furgonetas (presupuesto)

**Estado:** v1.0 cerrada, sin preguntas abiertas.
**Depende de:** spec 11 (presupuesto de mudanza) y spec 04 (frontend).
**Rama sugerida:** `feat/spec-11b-mapa-proveedores`

---

## 0. Instrucciones para Claude Code (leer primero)

Antes de escribir código, analiza el repositorio y presenta un resumen breve con:

1. **Mapeo de nombres** entre esta spec y lo que ya existe: pantalla/componente del presupuesto (spec 11), los tres escenarios (empresa con embalaje, empresa solo transporte, por su cuenta) tal y como están nombrados en el código, y el campo del municipio de origen.
2. **Dónde está el municipio de origen** en la respuesta/modelo del presupuesto y si incluye provincia. Si falta la provincia, propón el cambio mínimo (ver §4.3).
3. **Cómo se gestionan las variables de entorno del frontend** en Docker, Makefile (dev/pro), CI/CD y Cloud Run. Las variables `NEXT_PUBLIC_*` de Next.js se fijan en **build**, no en ejecución: comprueba que el flujo de build las recibe.
4. Si el frontend tiene **CSP** (cabeceras de seguridad) o banner de consentimiento de cookies.

Después continúa con la implementación siguiendo el plan de commits de §9. Si detectas una contradicción real entre esta spec y el código existente, **para y pregunta** en lugar de improvisar.

Respeta la arquitectura y las convenciones ya existentes (Clean Architecture en backend, estilo del frontend, tests, lint, CI). No añadas dependencias nuevas.

---

## 1. Objetivo

En la sección de **presupuesto**, mostrar un **mapa de Google Maps integrado** con empresas de la zona del **municipio de origen** del usuario, como en una búsqueda real de Google Maps:

- Escenarios **con empresa** (con embalaje / solo transporte): empresas de mudanzas.
- Escenario **por su cuenta**: empresas de alquiler de furgonetas.

Es una función **informativa**: no modifica ningún cálculo del presupuesto.

## 2. Decisiones cerradas

- **Coste mínimo:** solo **Google Maps Embed API en modo `search`** (iframe). Sin Places API, sin caché, sin tablas nuevas, sin llamadas del backend a Google.
- **No se comprueban las webs de las empresas** en esta versión; el usuario las ve al pulsar cada ficha dentro del propio mapa.
- **Privacidad:** a Google solo se envía **municipio y provincia**. Nunca la dirección exacta de la vivienda ni datos del usuario.
- **Carga bajo demanda:** el iframe no se carga hasta que el usuario pulsa un botón.
- **Sin clave configurada:** degradación a un botón "Abrir en Google Maps" (enlace de búsqueda, que no necesita clave).
- **Backend:** sin cambios, salvo el mínimo del §4.3 si la provincia no estuviera disponible.

## 3. Comportamiento por escenario

| Escenario | Texto de búsqueda |
|---|---|
| Empresa con embalaje | `empresas de mudanzas en {municipio}, {provincia}` |
| Empresa solo transporte | `empresas de mudanzas en {municipio}, {provincia}` |
| Por su cuenta | `alquiler de furgonetas en {municipio}, {provincia}` |

Si no hay municipio de origen: no se muestra el mapa y aparece el mensaje "Indica el municipio de origen para ver empresas cercanas".

## 4. Diseño

### 4.1 Función pura `buildProviderSearch`

Entrada: `{ scenario, municipality, province? }`.
Salida: `{ kind: "moving_company" | "van_rental", query, embedUrl: string | null, mapsUrl }`.

- `embedUrl` = `https://www.google.com/maps/embed/v1/search?key={KEY}&q={query}&language=es&region=ES`, con `q` codificado (`encodeURIComponent`). Es `null` si no hay clave.
- `mapsUrl` = `https://www.google.com/maps/search/?api=1&query={query}` (codificado). No necesita clave.
- Ubicación: junto a la lógica del presupuesto en el frontend, siguiendo las convenciones del repo.
- No uses el iframe sin clave (`output=embed` no oficial): no está garantizado por Google.

### 4.2 Componente `ProvidersMapCard`

- Título "Empresas cercanas" y botón **"Ver empresas de mudanzas en {municipio}"** (o **"Ver alquiler de furgonetas en {municipio}"** en el escenario por su cuenta).
- Al pulsar: se renderiza el iframe con `loading="lazy"`, `title` descriptivo (accesibilidad), `referrerPolicy="no-referrer-when-downgrade"`, `allowFullScreen`, tamaño responsive (usable en móvil).
- Siempre visible, con o sin iframe: botón secundario **"Abrir en Google Maps"** (`mapsUrl`, `target="_blank"`, `rel="noopener noreferrer"`).
- Sin clave: solo el botón "Abrir en Google Maps".
- Aviso visible: "Resultados de Google Maps. No son una recomendación ni un presupuesto: confirma precios y disponibilidad con la empresa. Al mostrar el mapa se cargan contenidos de Google."
- Integración en la pantalla de presupuesto como bloque independiente, sin alterar el desglose ni los cálculos.

### 4.3 Provincia

Si la respuesta del presupuesto no incluye la provincia del origen y existe en el modelo de la mudanza, exponla con el cambio mínimo. Si no existe en ningún sitio, usa solo el municipio y documenta la limitación (riesgo de homónimos entre provincias).

## 5. Configuración

- Variable **opcional** `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY`.
- Añádela a `.env.example`, a la documentación de variables y al flujo de **build** (Dockerfile como `ARG`/`ENV`, Makefile dev/pro, CI y despliegue) según lo que encuentres en el §0.3. Que falte la variable no debe romper el build ni la app.
- Si hay CSP, permite `frame-src https://www.google.com`.
- Documenta cómo crear la clave: Google Cloud Console → APIs y servicios → habilitar **Maps Embed API** → crear clave de API → restringirla por **referrer HTTP** (`localhost:3000` y el dominio futuro) y limitarla a **Maps Embed API**. La Embed API no tiene coste de uso (uso gratuito e ilimitado según la documentación de Google), pero el proyecto de Cloud debe tener una **cuenta de facturación vinculada** para obtener la clave. Recomendado: crear una alerta de presupuesto (p. ej. 1 €) y restringir la clave solo a Maps Embed API, de modo que aunque se filtrara no pudiera consumir APIs de pago.

## 6. Tests

- **Unitarios de `buildProviderSearch`:** mapeo escenario → tipo y texto; codificación de tildes y espacios (p. ej. "Alcalá de Henares"); sin municipio; sin provincia; sin clave (`embedUrl` nulo, `mapsUrl` presente).
- **Componente:** no hay iframe hasta pulsar el botón; el iframe tiene `title`; sin clave solo aparece el enlace; sin municipio aparece el mensaje; el enlace externo lleva `rel="noopener noreferrer"`.
- Los tests existentes del presupuesto deben seguir pasando sin cambios.
- CI (lint, tests, build) en verde. No hacer llamadas reales a Google.

## 7. Documentación

- Añade a `docs/pruebas-manuales.md` una sección con la prueba manual del §10.
- Actualiza el README o la documentación de variables con la nueva variable opcional.

## 8. Fuera de alcance (extensión futura, **no implementar**)

- Lista propia de empresas con Places API (tarjetas, valoraciones, web comprobada), con caché compartida por municipio, cuota diaria y interruptor para apagarla.
- Herramienta del chat (07d) para preguntar por empresas cercanas.
- Filtrar por distancia al destino o ranking de empresas.

## 9. Plan de commits (pequeños, probables uno a uno)

1. `buildProviderSearch` + tests unitarios.
2. `ProvidersMapCard` + tests de componente.
3. Integración en la pantalla de presupuesto.
4. Variable de entorno, Docker/Makefile/CI, CSP si aplica, `.env.example`.
5. Documentación y `docs/pruebas-manuales.md`.

## 10. Prueba manual

1. Con la clave configurada, abre el presupuesto de una mudanza con origen en un municipio concreto, escenario "con empresa": pulsa el botón y verifica que el mapa muestra empresas de mudanzas de esa zona.
2. Cambia al escenario "por su cuenta": el botón y el mapa pasan a alquiler de furgonetas.
3. Pulsa "Abrir en Google Maps": se abre la búsqueda correcta en una pestaña nueva.
4. Quita la clave y reconstruye: solo aparece el botón "Abrir en Google Maps", sin errores.
5. Mudanza sin municipio de origen: aparece el mensaje y no hay mapa.
6. Comprueba el comportamiento en móvil.

## 11. Criterios de aceptación

- [ ] Mapa de Google integrado, bajo demanda, para los tres escenarios con el texto correcto.
- [ ] Sin clave la app funciona y ofrece el enlace a Google Maps.
- [ ] Solo se envía municipio y provincia a Google.
- [ ] Ningún cálculo del presupuesto cambia.
- [ ] Tests, lint y CI en verde; documentación y `.env.example` actualizados.
