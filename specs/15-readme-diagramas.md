# Spec — Reescritura del README.md y diagramas de Excalidraw (documentación pública del repo)

**Estado:** v1.1 cerrada, sin preguntas abiertas.
**Depende de:** todas las specs implementadas (00 a 14n, incluidas 03b, 03c, 05a, 05b, 07a–c, 11b, 13).
**Rama sugerida:** `docs/readme`
**Numeración:** renombra este archivo con el número que corresponda según la convención de la carpeta de specs.

**Novedades de la v1.2:** el README del TFM incluye la sección «Estructura del proyecto», la URL de la aplicación desplegada y huecos para la presentación (Canva / PDF) y el vídeo demostrativo; se elimina el límite de líneas.

**Novedades de la v1.1:** tres diagramas hechos con Excalidraw (fuente `.excalidraw` más imagen exportada, con la fuente Excalifont): arquitectura completa del stack, desarrollo y despliegue, y recorrido del usuario (§3). El despliegue en GCP ya está automatizado.

---

## 0. Instrucciones para Claude Code (leer primero)

El README actual se ha ido modificando spec a spec y puede estar desordenado, incompleto o contradictorio. **No lo edites a parches: se reescribe entero**, a partir de lo que realmente hay en el repo.

Antes de escribir nada, analiza el repositorio y dame un resumen breve con:

1. **Inventario de lo implementado:** lista de specs en la carpeta de specs y su estado real según el código (no según el README viejo).
2. **Fuentes de verdad** de cada dato que irá al README y a los diagramas:
   - versiones de lenguajes y librerías: `requirements.txt`, `package.json`, `Dockerfile`s;
   - comandos de arranque: `Makefile` (targets dev, pro y `pro-supabase`; confirma el nombre real de cada target);
   - variables de entorno: `.env.example` y `docs/` o `config`;
   - CI/CD: `.github/workflows`;
   - estructura de carpetas: el árbol real.
3. **Contradicciones y contenido obsoleto** del README actual (versiones, comandos que ya no existen, funcionalidades descritas que no están o que han cambiado, nombres antiguos). Lista cada una antes de corregirla.
4. **Despliegue en GCP:** el autor indica que **ya está automatizado**. Confírmalo en `.github/workflows` y describe los disparadores reales (push a rama, tag, manual), los jobs (lint, tests, build, push a Artifact Registry, despliegue a Cloud Run) y el uso de secretos (solo nombres genéricos). Lo que no puedas comprobar se marca `<!-- VERIFICAR -->` y me lo indicas al final.
5. **Documentación que ya existe** en `docs/` (por ejemplo `pruebas-manuales.md`, UX) para enlazarla y no duplicarla.
6. **Pantallas reales del frontend:** recorre las rutas y pantallas de la app (tras el rediseño 14a–14n) y lista, en orden de uso, el recorrido de un usuario nuevo desde el registro hasta el asistente. Usa los **nombres reales** de las pantallas, no los de las maquetas ni los de las specs antiguas.
7. **Pruebas con móvil y túnel:** cómo se usa `ngrok` hoy en el flujo de pruebas (qué target del `Makefile` o qué comando, qué puertos expone, qué se prueba desde el móvil). Si no consta en el repo, descríbelo según lo que figura en `docs/` y marca `<!-- VERIFICAR -->`.
8. **Herramientas de diagramas disponibles** en tu entorno (§3.6) y cuál usarás para generar y exportar los diagramas.

No escribas el README ni los diagramas hasta que hayas presentado este análisis. Si encuentras una contradicción real entre specs y código que cambie lo que deben decir el README o los diagramas, para y pregúntame.

---

## 1. Objetivo y audiencia

- **Qué es:** la puerta de entrada pública de MoveEasy, un planificador inteligente de mudanzas con IA, proyecto de fin de máster (TFM) del Máster en Desarrollo con IA de Big School.
- **Quién lo lee:**
  1. Evaluadores del TFM, que tienen poco tiempo: deben entender en 2 minutos qué hace, cómo está construido, cómo se ha desarrollado y desplegado y qué decisiones se tomaron.
  2. Desarrolladores que quieran arrancarlo en local.
- **Extensión:** el README es un resumen y un índice. Los detalles viven en `docs/` y en las specs. Desde la v1.2 no hay límite de líneas (antes, 250–400): prima que contenga todo lo que exige el TFM.
- **Idioma:** español, con los términos técnicos habituales en inglés.

---

## 2. Reglas de contenido (obligatorias)

### 2.1 Veracidad
- **Solo se documenta lo que existe en el código.** No inventes funcionalidades, métricas, cifras de tests ni resultados.
- Las versiones salen de los archivos de dependencias. No copies versiones de memoria ni del README antiguo.
- **Cada comando del README debe haberse ejecutado o, al menos, comprobado contra el `Makefile` y los `Dockerfile`.** Si no puedes ejecutarlo en tu entorno, indica en tu resumen final cuáles quedan sin probar.
- Las cifras (nº de specs, nº de tests, cobertura) se calculan en el momento a partir del repo (`pytest --collect-only`, recuento de specs). Si no se pueden calcular, no se ponen.
- **Los diagramas son documentación y siguen las mismas reglas:** solo muestran componentes, flujos y pantallas que existen. Si un componente de la lista del §3 no existe en el repo, no se dibuja y me lo indicas.

### 2.2 Seguridad y privacidad del repo público (prioridad alta)
El repositorio es público. Por tanto, el README, todo `docs/` y **los diagramas (texto de las imágenes y metadatos de los `.excalidraw`)** **no pueden contener**:
- claves, tokens, contraseñas ni valores reales de variables de entorno (solo **nombres** de variable, con descripción y valor de ejemplo ficticio);
- la **URL directa del servicio de la API en Cloud Run**, ni la URL de ningún túnel de `ngrok`. Solo la URL pública del frontend, si existe, y solo en el README;
- credenciales de cuentas de prueba o de la cuenta del TFM, ni emails reales;
- identificadores de proyecto de GCP, de Supabase, nombres reales de servicios de Cloud Run o de repositorios de Artifact Registry, ni cadenas de conexión. En los diagramas usa nombres genéricos ("Servicio frontend", "Servicio API", "Artifact Registry");
- datos personales del autor más allá del nombre y el contexto del TFM.

Además, **revisa el repo y `docs/`** en busca de lo anterior (grep de patrones típicos: `key`, `secret`, `password`, `postgres://`, `AIza`, `eyJ`, `ngrok-free`, `run.app`) y repórtame lo que encuentres. **No lo borres por tu cuenta del historial**: solo me avisas, porque rotar una credencial es decisión mía.

### 2.3 Honestidad sobre limitaciones
Incluye una sección de **limitaciones conocidas y mejoras futuras**, con tono sobrio y técnico. Debe recoger, si siguen siendo ciertas:
- la API de Cloud Run es pública; el riesgo de falseo de `X-Forwarded-For` está aceptado y documentado (spec 05b, opción C), mitigado con registro cerrado, cuotas por usuario y tope global; la API privada con ID token queda como mejora (05c);
- el QR de las etiquetas lleva un código opaco y no abre el detalle de la caja (si sigue siendo así);
- los precios provienen de un tarifario recopilado a mano;
- los planes gratuitos de Gemini (AI Studio) y Supabase son el límite de escala actual;
- el mapa de empresas usa Google Maps Embed y no valida las webs de las empresas.

No describas el riesgo de forma que sea una guía de ataque: basta con el hecho, la mitigación y la mejora prevista, sin pasos ni ejemplos de explotación.

### 2.4 Estilo
- Claro, sin relleno de marketing. Frases cortas.
- Tablas para stack y variables de entorno; listas para funcionalidades; bloques de código para comandos.
- Sin emojis decorativos en exceso (como mucho, ninguno o uno por sección de cabecera).
- Insignias (badges): solo si existen y funcionan (por ejemplo, el estado del workflow de CI). Si no, no se ponen.
- Capturas de pantalla: no incluyas imágenes que no estén ya en el repo. Deja un bloque comentado `<!-- CAPTURA: pantalla X -->` donde convenga, y lo listas en tu resumen final. (Esto no aplica a los diagramas del §3, que sí se crean.)

---

## 3. Diagramas de Excalidraw

### 3.1 Entregables

Tres diagramas, cada uno con su fuente editable y su imagen exportada, en `docs/diagramas/`:

| Nº | Archivos | Se usa en el README |
|---|---|---|
| 1 | `01-arquitectura-stack.excalidraw` y `.png` | Sección "Arquitectura" |
| 2 | `02-desarrollo-despliegue.excalidraw` y `.png` | Sección "Desarrollo, pruebas y despliegue" |
| 3 | `03-recorrido-usuario.excalidraw` y `.png` | Sección "Recorrido del usuario" |

Si generas los diagramas con un script, guárdalo como `docs/diagramas/generar_diagramas.py` (solo biblioteca estándar, sin dependencias nuevas) para poder regenerarlos.

### 3.2 Estilo común (obligatorio)

- **Fuente: Excalifont en todos los textos.** En el JSON de Excalidraw, `fontFamily: 5` en cada elemento de texto y `currentItemFontFamily: 5` en `appState`. Comprueba que la imagen exportada se ve con el trazo manuscrito de Excalifont y no con una fuente de reserva.
- Estilo dibujado a mano: `roughness: 1`, trazo `strokeWidth` 2 en cajas y flechas, esquinas redondeadas en cajas.
- **Paleta de marca:** azul oscuro `#0F2D5B` para títulos y trazos principales y azul `#2863EB` para destacar. Usa además un color de relleno suave y distinto por capa o zona (por ejemplo, cliente, API, datos, IA, plataforma), con la misma asignación en los tres diagramas.
- Fondo blanco, sin cuadrícula.
- **Leyenda** en cada diagrama cuando haya más de un tipo de flecha o de color (por ejemplo, línea continua: llamada síncrona; discontinua: opcional o futuro).
- Título dentro del propio diagrama, texto en español.
- Legibilidad: tamaño de letra mínimo de 16 px en el lienzo y diagrama exportado de unos 1400–1800 px de ancho a escala 2x. Que se lea bien al verlo en el README de GitHub sin ampliar. Sin textos cortados, sin cajas solapadas y con las flechas bien conectadas (usa enlaces `startBinding` y `endBinding` para que las flechas sigan a las cajas al editar).
- Las versiones de tecnologías que aparezcan salen de los archivos de dependencias y solo con versión mayor (por ejemplo, "Python 3.11+", "Next.js 14"). Si no puedes confirmarla, no la pongas.

### 3.3 Diagrama 1 — Arquitectura completa (stack tecnológico)

Debe mostrar, de izquierda a derecha o de arriba abajo:

1. **Usuario:** navegador en PC y en móvil (la app es web y también funciona en móvil desde el navegador, incluida la cámara).
2. **Frontend:** Next.js + React + TypeScript + Tailwind, en Cloud Run. Indica que reenvía `/api/*` a la API.
3. **Mapa de empresas:** Google Maps Embed (iframe) cargado **directamente desde el navegador**, sin pasar por la API.
4. **API:** FastAPI (Python 3.11+) con **Clean Architecture**. Dibuja las tres capas (dominio, casos de uso, infraestructura) y, dentro, los módulos reales: autenticación y registro (con control de registro y captcha), análisis de habitaciones, objetos y cajas (catálogo de volúmenes), etiquetas PDF con QR, planificador y checklist, presupuesto, asistente de chat. Ajusta la lista a lo que exista en el código.
5. **IA:** Gemini vía Google AI Studio (visión y texto), embeddings, orquestación del asistente con LangGraph y RAG. Indica el lema "la IA propone, las reglas calculan" y que el volumen sale del catálogo propio.
6. **Datos:** PostgreSQL en Supabase con pgvector (conexión por session pooler).
7. **Plataforma:** Docker, Cloud Run, Artifact Registry y GitHub Actions (solo como bloque, el detalle va en el diagrama 2).
8. **Controles de coste y abuso:** cuota diaria por usuario, tope global diario, registro cerrado/abierto conmutable. Pueden ir como una banda lateral o etiquetas junto a la API.
9. **Nota de privacidad:** las fotos se descartan tras el análisis y el chat no se persiste.

Marca con un color distinto lo que es servicio externo (Gemini, Supabase, Google Maps).

### 3.4 Diagrama 2 — Arquitectura de desarrollo y despliegue

Debe contar cómo se ha construido y cómo llega el código a producción, en tres zonas:

1. **Desarrollo (zona izquierda):**
   - Spec en Markdown (preparada en el chat con Claude) → **Claude Code en VS Code** implementa → rama `feat/*` con commits pequeños → tests y lint en local.
   - Etiqueta el ciclo **spec → Claude Code → tests → PR → CI** (metodología SDD).
2. **Pruebas en local (zona central):**
   - `make dev`: entorno local con Docker.
   - `make pro-supabase`: API y frontend en local en modo pro **contra Supabase** (session pooler). Usa el nombre exacto del target que verifiques en el `Makefile`.
   - **ngrok:** túnel HTTPS temporal que expone el entorno local al **móvil** para probar cámara, subida de fotos y la experiencia móvil. Sin ninguna URL de ngrok en el dibujo.
3. **CI/CD y producción (zona derecha):**
   - Push o PR a GitHub → **GitHub Actions**: lint, tests y build.
   - **Despliegue automatizado:** construcción de las imágenes Docker → Artifact Registry → Cloud Run (servicio frontend y servicio API). Refleja los disparadores y jobs reales de `.github/workflows` (por ejemplo, despliegue al fusionar en `main`). Si los workflows difieren de lo descrito aquí, **manda lo que digan los workflows**.
   - Secretos: dibuja un bloque "Secretos (GitHub y Cloud Run)" sin valores ni nombres reales.
   - Servicios gestionados: Supabase (PostgreSQL + pgvector) y Gemini (AI Studio) conectados a la API de producción.

Usa flechas numeradas para el orden del flujo completo y una leyenda que distinga "entorno local", "CI" y "producción".

### 3.5 Diagrama 3 — Recorrido del usuario (historia de usuario)

Un flujo de pasos, de principio a fin, desde el registro hasta el uso del asistente. Los pasos y sus nombres salen del análisis del frontend real (§0, punto 6). Orden esperado, que debes ajustar a las pantallas reales:

1. **Registro e inicio de sesión:** registro cerrado o abierto (con captcha), según la configuración; login.
2. **Crear la mudanza:** datos unificados de la mudanza (fecha editable, origen y destino, modo), compartidos por el resto de pantallas.
3. **Habitaciones y fotos:** subida de fotos o captura con la cámara del móvil.
4. **Análisis con IA:** Gemini detecta objetos (incluidos los pequeños); lo no catalogado se marca.
5. **Detalle y edición de objetos por habitación:** corregir, añadir a mano o identificar los no catalogados.
6. **Estimación de volumen y cajas:** el volumen sale del catálogo; detalle del contenido de cada caja y objetos delicados.
7. **Etiquetas de cajas en PDF con QR.**
8. **Planificador de la mudanza:** checklist por fases según la fecha.
9. **Presupuesto:** elección de escenario (empresa con embalaje, empresa solo transporte, por su cuenta) y mapa de empresas o alquiler de furgonetas de la zona.
10. **Asistente de chat** (lanzador flotante): disponible en todo el recorrido; responde con los datos de la mudanza activa. Dibújalo como una banda o un elemento que atraviesa todos los pasos.

Diferencia visualmente los pasos en los que interviene la IA (análisis, asistente). Si el frontend tiene un recorrido distinto (otro orden, pasos que faltan o se han unido), **dibuja el real** y señala la diferencia en tu resumen. Si ayuda a la lectura, dispón los pasos en dos filas (serpiente) y numéralos.

### 3.6 Cómo generarlos y exportarlos

Prioridad de métodos (usa el primero que funcione en tu entorno):

1. Si dispones de una herramienta o servidor MCP de Excalidraw, úsalo para crear los diagramas y exportarlos.
2. Genera los `.excalidraw` (JSON válido de Excalidraw) con un script de la biblioteca estándar y exporta la imagen en PNG, por ejemplo con un navegador sin interfaz (Playwright o Chromium) sobre el editor de Excalidraw, **sin añadir ninguna dependencia a `requirements.txt` ni a `package.json`**. Si necesitas una herramienta puntual, úsala sin guardarla en el proyecto.
3. Si la exportación automática no es posible: deja los `.excalidraw` listos, **no enlaces en el README imágenes que no existan** y, en su lugar, pon un marcador `<!-- DIAGRAMA PENDIENTE DE EXPORTAR: docs/diagramas/NN-nombre.png -->`. Yo los exportaré desde excalidraw.com (Exportar imagen → PNG, con "Incrustar escena" activado, escala 2x, fondo blanco) y los guardaré con ese nombre. Lístalos en tu resumen final.

Comprobaciones obligatorias antes de dar un diagrama por bueno:
- El `.excalidraw` es JSON válido y se abre en Excalidraw sin errores (carga con `json.load` como mínimo).
- Todos los textos usan `fontFamily: 5`.
- Abres la imagen exportada y verificas que se ve con Excalifont, que no hay textos cortados ni cajas solapadas y que se lee bien al ancho del README.
- El contenido coincide con el README (nombres de componentes, versiones, comandos).
- No hay ningún dato prohibido por el §2.2 (URLs, identificadores, secretos).

---

## 4. Estructura obligatoria del README

Usa este orden y estos títulos (adapta el texto, no la estructura):

1. **Título y descripción corta** (2–3 líneas) con el lema: *"Una mudanza es un caos de decisiones; MoveEasy la convierte en un plan."*
2. **Demo y enlaces**
   - URL del frontend desplegado (si consta; si no, `<!-- VERIFICAR -->`).
   - **Presentación del TFM (Canva / PDF) y vídeo demostrativo** (añadido en la v1.2): el README lleva un apartado «Demo y enlaces del TFM» con la URL de la aplicación y un hueco visible para cada uno de los dos enlaces, marcados con `<!-- URL_PRESENTACION -->` y `<!-- URL_VIDEO -->`. Hasta que el autor los aporte, el hueco dice «Pendiente de añadir» y **no se inventa ninguna URL**.
   - Enlaces a `docs/`.
3. **Qué hace** (funcionalidades, agrupadas por pilares)
   - Analizar: fotos de habitaciones → objetos → volumen y cajas (catálogo propio de volúmenes); detección de objetos pequeños; edición manual; cámara del móvil.
   - Planificar: checklist por fases según la fecha de la mudanza; etiquetas de cajas en PDF con QR.
   - Presupuestar: tres escenarios (empresa con embalaje, empresa solo transporte, por su cuenta); mapa de empresas o alquiler de furgonetas de la zona.
   - Asistente: chat con RAG y herramientas de lectura sobre la mudanza activa (habitaciones, objetos, cajas y checklist); efímero, sin persistir historial.
   - Comprueba cada punto contra el código y elimina o ajusta lo que no coincida.
4. **Recorrido del usuario:** inserta el **diagrama 3** (imagen) con una frase de introducción y, debajo, la lista numerada de pasos con el nombre real de cada pantalla. Enlaza el `.excalidraw` como fuente editable.
5. **Cómo funciona la IA** (breve): "la IA propone, las reglas calculan"; visión con Gemini, volumen desde el catálogo; RAG con pgvector; asistente con LangGraph; las fotos se descartan tras el análisis.
6. **Arquitectura:** inserta el **diagrama 1** (imagen) y, debajo, una frase por capa (dominio, casos de uso, infraestructura). **No uses Mermaid**: el diagrama de Excalidraw lo sustituye.
7. **Stack tecnológico:** tabla (Capa | Tecnología | Versión | Para qué). Las versiones salen de los archivos de dependencias y coinciden con las del diagrama 1.
   - **Estructura del proyecto** (añadido en la v1.2, a continuación del stack): árbol comentado de carpetas con lo que existe en el repo (`src/moveeasy` por capas, `tests`, `frontend`, `data`, `specs`, `docs`, `scripts`, `.github/workflows` y los ficheros de la raíz). Es un requisito del TFM (README completo: descripción, stack, instalación y ejecución, estructura y funcionalidades). Cada ruta del árbol debe existir.
8. **Inicio rápido (local)**
   - Requisitos previos.
   - Clonar, copiar `.env.example` a `.env`, arrancar con el `Makefile` en modo dev.
   - Cómo acceder, cómo crear la cuenta de pruebas (el script, **sin credenciales**).
   - Modo pro contra Supabase (`make pro-supabase`, con el nombre real del target): breve, con enlace al detalle en `docs/`.
   - Prueba desde el móvil con túnel (ngrok): una explicación breve del procedimiento, sin URLs reales.
9. **Configuración:** tabla de variables de entorno (Nombre | Obligatoria | Descripción | Ejemplo ficticio). Aclara que `NEXT_PUBLIC_*` se fijan en el **build**, no en ejecución, y que deben llegar al build de producción (incluida la de Maps Embed).
10. **Pruebas y calidad:** cómo ejecutar tests y lint (comandos reales del `Makefile`), qué hace el CI (lint, tests, build) y enlace a `docs/pruebas-manuales.md`.
11. **Desarrollo, pruebas y despliegue:** inserta el **diagrama 2** (imagen) y explica en pocas líneas el flujo: spec → Claude Code → rama y commits pequeños → pruebas locales (`make dev`, `make pro-supabase`, ngrok con el móvil) → CI → **despliegue automatizado** a Cloud Run vía Artifact Registry (con los disparadores reales de los workflows). Sin URLs internas ni identificadores. Enlace a la spec de despliegue.
12. **Metodología: desarrollo guiado por especificaciones (SDD)**
    - Ciclo: spec en Markdown cerrada → Claude Code implementa → tests → PR → CI.
    - **Índice de specs:** tabla (Nº | Título | Estado) generada a partir de la carpeta de specs, con enlaces.
13. **Decisiones de diseño y trade-offs:** tabla "Elegí | En lugar de | Porque", con las decisiones que consten en las specs (Maps Embed vs Places API; Gemini vía AI Studio vs Vertex; catálogo propio vs estimación del LLM; cajas bajo demanda vs persistidas; chat efímero; API pública con riesgo documentado vs privada).
14. **Seguridad y privacidad:** registro cerrado/abierto conmutable con captcha, cuotas diarias por usuario, tope global, fotos descartadas, chat no persistido, refresh token con reutilización estricta (solo lo que conste en el código).
15. **Limitaciones conocidas y mejoras futuras** (ver §2.3).
16. **Contexto académico y autoría:** TFM del Máster en Desarrollo con IA (Big School), autor, año 2026. Licencia: solo si existe un archivo `LICENSE`; si no, indícalo en el resumen para que lo decida yo.

Cada imagen de diagrama lleva texto alternativo descriptivo (`alt`) y un pie breve con el enlace a su `.excalidraw`.

---

## 5. Limpieza asociada (alcance acotado)

- Si existen **otros documentos que duplican o contradicen** el README (por ejemplo, un `docs/` con instrucciones de arranque desfasadas), no los reescribas: lista las discrepancias en tu resumen.
- Si `docs/` tiene archivos que **no se enlazan** desde el README y son útiles, enlázalos en la sección correspondiente.
- No muevas ni renombres carpetas existentes. La única carpeta nueva permitida es `docs/diagramas/`.
- No toques código, tests ni configuración de CI.

---

## 6. Criterios de aceptación

- [ ] El README sigue la estructura del §4. Desde la v1.2 no hay límite de líneas: prima cumplir los requisitos del TFM.
- [ ] El README incluye una sección «Estructura del proyecto» cuyas rutas existen en el repo (v1.2).
- [ ] El README incluye la URL de la aplicación y los huecos `<!-- URL_PRESENTACION -->` y `<!-- URL_VIDEO -->`, sin URLs inventadas (v1.2).
- [ ] Existen los tres `.excalidraw` y sus PNG en `docs/diagramas/` (o los marcadores de exportación pendiente, listados en el resumen).
- [ ] Todos los textos de los diagramas usan Excalifont y la imagen exportada lo refleja.
- [ ] Los diagramas cumplen el estilo del §3.2 y las comprobaciones del §3.6.
- [ ] El diagrama 1 coincide con el stack real y sus versiones; el diagrama 2 coincide con el `Makefile` y los workflows; el diagrama 3 coincide con las pantallas reales del frontend.
- [ ] Todas las versiones coinciden con los archivos de dependencias.
- [ ] Todos los comandos coinciden con el `Makefile` y están comprobados o marcados como no probados.
- [ ] La tabla de variables lista solo nombres y ejemplos ficticios; no hay valores reales.
- [ ] No aparecen URLs de la API en Cloud Run, URLs de ngrok, identificadores de proyecto ni credenciales (README, `docs/` y diagramas).
- [ ] La sección de limitaciones recoge el estado real de la API pública, el QR, los precios y los planes gratuitos.
- [ ] El índice de specs coincide con la carpeta de specs.
- [ ] No hay enlaces rotos internos (rutas relativas, imágenes y `.excalidraw` incluidos).
- [ ] Marcadores `<!-- VERIFICAR -->`, `<!-- CAPTURA -->` y `<!-- DIAGRAMA PENDIENTE DE EXPORTAR -->` listados en el resumen final.

---

## 7. Plan de commits (pequeños)

1. `docs(readme): análisis previo y esqueleto con la estructura del §4` (sin contenido final).
2. `docs(diagramas): arquitectura completa del stack (diagrama 1)`.
3. `docs(diagramas): desarrollo, pruebas y despliegue (diagrama 2)`.
4. `docs(diagramas): recorrido del usuario (diagrama 3)`.
5. `docs(readme): descripción, funcionalidades, recorrido, IA y arquitectura`.
6. `docs(readme): stack, inicio rápido, configuración y pruebas`.
7. `docs(readme): desarrollo y despliegue, metodología (índice de specs) y decisiones`.
8. `docs(readme): seguridad, limitaciones, autoría y revisión de enlaces`.

---

## 8. Prompt para Claude Code

```
Implementa la spec del README y los diagramas (spec-readme.md). Cópiala a la carpeta de specs del repo siguiendo la convención de nombres de las anteriores y léela entera antes de empezar.

Orden de trabajo:

1. Análisis previo, sin escribir el README ni los diagramas. Sigue el §0 y dame un resumen breve con: inventario de specs y estado real, fuentes de verdad (versiones, Makefile con los targets reales dev/pro/pro-supabase, variables, workflows de CI/CD), contradicciones u obsoletos del README actual, confirmación del despliegue automatizado a GCP (disparadores y jobs), documentación existente en docs/, pantallas reales del frontend en orden de uso, uso de ngrok en las pruebas y herramienta que usarás para generar y exportar los diagramas de Excalidraw.

2. Revisión de secretos en el repo y docs/ (§2.2). Solo avísame de lo que encuentres; no toques el historial.

3. Crea los tres diagramas de Excalidraw en docs/diagramas/ (§3), con Excalifont (fontFamily 5) en todos los textos, y verifica cada uno con las comprobaciones del §3.6.

4. Reescribe el README completo en la rama docs/readme, en los commits del §7, integrando los tres diagramas.

Reglas:
- Solo documenta y dibuja lo que existe en el código; versiones, comandos, pantallas y flujo de despliegue salen de los archivos reales.
- Ni secretos, ni URLs directas de la API en Cloud Run, ni URLs de ngrok, ni identificadores de GCP/Supabase, ni nombres reales de servicios, ni credenciales de cuentas, tampoco en los diagramas.
- No añadas dependencias a requirements.txt ni a package.json.
- No toques código, tests, CI ni la estructura de carpetas (solo se crea docs/diagramas/).
- No inventes cifras, capturas ni insignias que no existan.
- No enlaces imágenes que no existan: usa el marcador de exportación pendiente.
- Si hay una contradicción real entre specs y código, para y pregúntame.

Al terminar, dame: lista de marcadores VERIFICAR, CAPTURA y DIAGRAMA PENDIENTE, comandos que no hayas podido probar, diferencias entre el recorrido del usuario real y el de la spec, discrepancias con otros documentos y si falta un archivo LICENSE.
```
