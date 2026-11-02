# MoveEasy

*Una mudanza es un caos de decisiones; MoveEasy la convierte en un plan.*

MoveEasy es un planificador inteligente de mudanzas con IA: a partir de fotos de las habitaciones calcula el volumen, las cajas y los materiales, genera un checklist por fases, estima un presupuesto y responde dudas con un asistente de chat. Es una aplicación web que también funciona en el móvil, cámara incluida.

Proyecto de fin de máster (TFM) del Máster en Desarrollo con IA de Big School.

## Demo y enlaces

- **Demo desplegada:** <!-- VERIFICAR: URL pública del frontend; hoy el acceso a los servicios de Cloud Run está cerrado -->
- [Guía de pruebas manuales](docs/pruebas-manuales.md): casos paso a paso de todas las funcionalidades.
- Despliegue en GCP: [inventario de variables y runbook](docs/despliegue-gcp.md) y [revisión de la fase 1](docs/despliegue-gcp-revision-fase1.md).
- Calibración: [fotos](docs/calibracion-fotos.md), [presupuesto](docs/calibracion-presupuesto.md) y [plantilla del tarifario](docs/plantilla-tarifario.md).
- Asistente: [evaluación de las herramientas del checklist](docs/evaluacion-asistente-checklist.md).
- UX: [situación actual](docs/ux-situacion-actual.md) y [propuesta de navegación](docs/ux-navegacion-propuesta.md).
- Otros: [auditoría de arquitectura](docs/auditoria/ARQUITECTURA-ACTUAL-MOVE-EASY.md), [PR del presupuesto](docs/pr-budget-estimate.md) y [PR del mapa de empresas](docs/pr-spec-11b-mapa-proveedores.md).
- [Specs](specs/): una por funcionalidad, ver el [índice](#metodología-desarrollo-guiado-por-especificaciones-sdd).

## Qué hace

- **Analizar.** Una foto de cada habitación se convierte en una lista de objetos (también los pequeños) con su volumen, sacado de un catálogo propio, y en un plan de cajas con su contenido y los objetos delicados. Lo que no está en el catálogo se marca para revisarlo. El inventario se edita a mano y la foto se puede hacer con la cámara del móvil.
- **Planificar.** Un checklist por fases que se ajusta a la fecha de la mudanza y etiquetas de cajas en PDF con un código QR.
- **Presupuestar.** Tres escenarios (empresa con embalaje, empresa solo transporte y por tu cuenta) a partir de los datos de la mudanza, y un mapa de empresas de mudanzas o de alquiler de furgonetas de la zona.
- **Asistente.** Un chat con RAG y herramientas de lectura sobre la mudanza activa (habitaciones, objetos, cajas y checklist). Es efímero: no guarda el historial.

## Recorrido del usuario

Un usuario nuevo recorre la aplicación en este orden. Los nombres son los de las pantallas reales.

![Recorrido del usuario: nueve pasos desde crear la cuenta hasta el planificador, con el asistente de chat disponible en todas las pantallas y la IA marcada en el análisis de la foto](docs/diagramas/03-recorrido-usuario.png)

*Diagrama 3. Fuente editable: [03-recorrido-usuario.excalidraw](docs/diagramas/03-recorrido-usuario.excalidraw).*

1. **Crear cuenta** e **Iniciar sesión**. El registro está cerrado o abierto (con captcha) según la configuración.
2. **Inicio** y **Mis mudanzas**: se crea la mudanza.
3. **Datos de la mudanza**: fecha, municipio y planta de origen y destino, y ascensor. El resto de pantallas los comparten.
4. **Habitaciones** y **Habitación**: se añade una habitación y se sube una foto (*Hacer foto* en el móvil o *Elegir foto*).
5. **Análisis con IA**: Gemini detecta los objetos; lo no catalogado queda por revisar.
6. **Habitación**: se revisan y editan los objetos, se añaden otros a mano o se identifican los pendientes.
7. **Cajas y materiales**: volumen desde el catálogo, plan de cajas, objetos delicados y etiquetas en PDF con QR.
8. **Presupuesto**: se elige un escenario y se consulta el mapa de empresas o de alquiler de furgonetas.
9. **Planificador**: checklist por fases según la fecha.

El **asistente de chat** es un botón flotante presente en todas las pantallas. Un indicador de pasos orienta el orden de los cinco pasos de la mudanza (datos, habitaciones, cajas, presupuesto y planificador), pero nunca bloquea ninguno.

<!-- CAPTURA: Inicio de un usuario sin mudanzas -->
<!-- CAPTURA: Habitación con el resultado del análisis -->
<!-- CAPTURA: Presupuesto con los tres escenarios -->

## Cómo funciona la IA

El principio de diseño es **la IA propone, las reglas calculan**.

- **Visión:** Gemini (vía Google AI Studio) identifica los objetos de la foto. No decide ningún volumen: este sale del catálogo propio del repositorio (`data/`), y los objetos que no están en él se marcan para revisarlos.
- **Cajas y presupuesto:** reglas deterministas del dominio (volumen, embalaje, tarifario). El plan de cajas se calcula bajo demanda a partir del inventario guardado.
- **Asistente:** orquestado con LangGraph. Recupera conocimiento con RAG sobre PostgreSQL con pgvector (embeddings de Gemini) y consulta con herramientas de solo lectura los datos de la mudanza activa.
- **Privacidad:** las fotos se descartan tras el análisis y antes se les quitan los metadatos (EXIF, GPS). El chat no se persiste.

## Arquitectura

![Arquitectura del stack: navegador, frontend Next.js, API FastAPI con Clean Architecture y sus módulos, IA con Gemini y LangGraph, PostgreSQL con pgvector en Supabase, controles de coste y plataforma](docs/diagramas/01-arquitectura-stack.png)

*Diagrama 1. Fuente editable: [01-arquitectura-stack.excalidraw](docs/diagramas/01-arquitectura-stack.excalidraw).*

La API sigue **Clean Architecture** y la dependencia siempre apunta hacia dentro (`domain` ← `application` ← `infrastructure` / `interfaces`). Un contrato de `import-linter` lo comprueba en cada ejecución del CI.

- **Dominio** (`src/moveeasy/domain`): reglas puras sin librerías externas (volumen, cajas, presupuesto, plan, etiquetas, contraseñas).
- **Casos de uso** (`application`): orquestan el dominio y definen los puertos (`Protocol`) que necesitan.
- **Infraestructura e interfaces** (`infrastructure`, `interfaces/api`): adaptadores (PostgreSQL con SQLAlchemy, Gemini, Pillow, ReportLab, seguridad) y la API FastAPI.

El navegador solo habla con el frontend, que reenvía `/api/*` a la API. El mapa de empresas es la excepción: es un iframe de Google Maps Embed que carga el propio navegador, sin pasar por la API.
