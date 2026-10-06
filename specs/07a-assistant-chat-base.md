# Spec 07a — Asistente de chat base (RAG + ayuda contextual de campos)

| Campo | Valor |
|---|---|
| ID | 07a-assistant-chat-base |
| Versión | 1.0 (aprobada tras la Fase 0; decisiones D-A1 a D-A18 resueltas) |
| Depende de | 00-platform, 01, 02, 03 (auth), 03b (costes), 04 (frontend), 05a (BD en Supabase y modo pro), 06 (objetos y cajas) |
| Habilita | 07b (herramientas de lectura), specs posteriores de checklist/presupuesto |
| Metodología | SDD: esta spec manda. Código y tests se derivan de ella. |

### Cambios respecto a v0.2 (Fase 0 y decisiones del autor)
- **Códigos y HTTP** alineados con la 03b ya implementada: tope global = `429 ASSISTANT_CAPACITY_REACHED` (manda la 03b), cuota 0 = `403 ASSISTANT_NOT_ENABLED`, proveedor caído o con límite = `503 ASSISTANT_UNAVAILABLE`, rate limit por minuto = `429 ASSISTANT_RATE_LIMITED` con `Retry-After`. Rutas bajo `/api/v1/assistant/*`, errores en el sobre estándar y en MAYÚSCULAS.
- **Cuota propia del chat**: `users.assistant_quota_override` (migración, independiente de la de análisis, con flag en `make set-quota`) y **`ASSISTANT_GLOBAL_DAILY_CAP`** obligatorio en pro, medido en **mensajes** (RN-18 y RN-20 reescritas; sustituye al «tope en tokens»). Los tokens van al log y a `done.usage`.
- **RN-05** depende del registro de herramientas (con el registro vacío se mantiene el atajo; con herramientas, no).
- **RAG**: la política y la recuperación viven en `application`; LangGraph, en `infrastructure`, solo las cablea. `ToolContext`, `ToolResult`, `ToolSpec` y el evento `tool_status` se definen ya en esta spec.
- **Embeddings**: `gemini-embedding-001`, 768 dimensiones, `RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY`, normalización L2; **sin índice vectorial** en el MVP; el modelo y la dimensión se guardan en cada chunk y no se busca si no coinciden con la configuración.
- **Dev**: adaptadores *fake* deterministas (sin RAG semántico). `make ingest` (dev) e `make ingest-supabase CONFIRM=yes`, que se niega a usar el embedder *fake* y muestra el host enmascarado.
- **Pool de BD**: `DB_POOL_SIZE=3` y `DB_MAX_OVERFLOW=2` (máx. 5 por proceso); la 05a dejaba 5+10 = 15, igual al límite del plan gratuito (**no** lo respetaba).
- **Privacidad**: sección «Privacidad y uso de IA» en el README, línea fija «No incluyas datos personales» en el panel; el aviso en la subida de fotos queda como tarea pendiente fuera de la 07.
- **Datos** en `data/knowledge/` y `data/field_help.json`; Markdown con renderizador propio (sin dependencia); errores de límite del proveedor traducidos a `ASSISTANT_UNAVAILABLE`.

### Cambios respecto a v0.1 (por la 05a, ya implementada)
- La base de datos del entorno pro es **Supabase (Postgres)**: el soporte de pgvector, la ingesta y las migraciones deben funcionar **en local (Docker) y en Supabase** desde esta spec, no "más adelante".
- Nuevo apartado **8.1** (entorno local vs. pro), con reglas de **RLS**, conexiones/pooler y ejecución de la ingesta con el `make` del modo pro.
- Nueva regla **RN-22** (no mantener conexiones de BD abiertas durante el streaming). Conexión confirmada: **session pooler** de Supabase (sin ajustes de prepared statements, pero con límite de clientes a respetar).
- Nuevos criterios **AC-16 a AC-19**, nuevos pasos en el plan (sección 14), nuevas filas de mapeo (sección 15) y definición de terminado ampliada.
- Se eliminan las referencias a "Fase B (GCP)" como dependencia futura. El despliegue posterior del backend, si lo hubiera, queda fuera de alcance.

---

## 0. Instrucciones para el implementador (Claude Code)

Esta spec está escrita **sin conocer los nombres reales del código existente**. Antes de escribir una línea:

1. **Analiza el repositorio** (estructura de capas, repositorios, puertos, casos de uso, módulo de costes 03b, auth 03, frontend 04) y **completa la sección 15 "Mapeo al código existente"** de este documento. Todo nombre de esta spec marcado como *(nombre orientativo)* debe sustituirse por el real o por una convención coherente con la existente.
2. **Reutiliza, no dupliques**: autenticación, cuota diaria y tope global de costes (03b), rate limiting, gestión de configuración/secretos, logging, cliente Gemini (spec 01/02) y convenciones de tests.
3. Si algo de esta spec **contradice** el código existente o es inviable, **no improvises**: documenta la divergencia en la sección 15 y propón la alternativa mínima antes de implementar.
4. Trabaja en **commits pequeños** siguiendo el plan de la sección 14. **Tests junto al código**, nunca después.
5. Reglas de capas (innegociables) en la sección 3.
6. **Entorno pro (Supabase, spec 05a ya implementada)**: usa el flujo de migraciones, los targets de `make` y la gestión de configuración/secretos que introdujo la 05a. **No inventes targets nuevos si ya existe una convención** (p. ej. una variante pro de los comandos); si hay que añadir `ingest`, créalo siguiendo exactamente esa convención y regístralo en la sección 15.

---

## 1. Objetivo

Añadir a MoveEasy un **asistente conversacional** accesible desde cualquier pantalla que:

- Responda dudas **genéricas de mudanza y embalaje** ("¿cómo empaqueto la vajilla?") mediante **RAG** sobre documentación propia, citando fuentes.
- Ayude a **rellenar los campos de la web** ("¿qué pongo en 'fecha de mudanza'?"), usando el contexto de pantalla.
- Quede **preparado arquitectónicamente** para que la spec 07b añada herramientas de lectura sobre los datos del usuario **sin modificar el agente**.

## 2. Alcance

### Dentro
- Endpoint de chat autenticado con **streaming SSE**.
- Ingesta de documentos a **pgvector** (comando reproducible), operativa **en local (Docker) y en Supabase**.
- Catálogo versionado de **ayuda por campo**.
- Puerto `AssistantTool` + registro de herramientas **(vacío en 07a)**.
- Cuota y límites de coste reutilizando 03b.
- Feedback 👍/👎 mínimo.
- Componente de chat accesible (WCAG AA) en el frontend.
- Tests, documentación, pruebas manuales.

### Fuera (specs posteriores)
- Herramientas sobre habitaciones/objetos/cajas → **07b**.
- Checklist y presupuesto → spec posterior.
- Herramientas de escritura (acciones que modifican datos) → opcional, no planificado.
- Persistencia del historial de conversación (**descartada por decisión**).
- Voz, adjuntar imágenes al chat, multi-idioma (solo español).

## 3. Decisiones cerradas y reglas de arquitectura

### 3.1 Decisiones cerradas
| # | Decisión |
|---|---|
| D1 | **Chat efímero**: el servidor **no persiste** mensajes ni respuestas. |
| D2 | **Servidor stateless**: el historial lo mantiene el cliente (estado en memoria del frontend) y lo reenvía en cada petición. Compatible con Cloud Run multi-instancia. |
| D3 | LLM y embeddings vía **Gemini con Google AI Studio (API key)**, tras puertos. Embeddings: **`gemini-embedding-001`** con `output_dimensionality=768` (dimensión por defecto 3072; 768 es una de las recomendadas), `task_type` `RETRIEVAL_DOCUMENT` al indexar y `RETRIEVAL_QUERY` al consultar, y normalización L2 (obligatoria con dimensiones ≠ 3072). Generación: `gemini-3.5-flash-lite` por defecto. Todos configurables por entorno (verificado en la documentación de Google AI Studio el 2026-10). |
| D4 | Vector store: **pgvector sobre la misma base Postgres** del proyecto: Docker en local y **Supabase** en pro (05a). Sin servicio vectorial adicional. |
| D5 | Orquestación del agente con **LangGraph**, **aislada en infrastructure** tras el puerto `AssistantAgent`. |
| D6 | Respuesta por **SSE**. |
| D7 | Idioma de respuesta: **español** siempre. |
| D8 | El feedback persiste **solo metadatos** (valoración, ruta de pantalla, fecha, user_id), **nunca el contenido** de mensajes. |
| D9 | Las tablas nuevas (chunks de conocimiento y feedback) se crean **solo por migración**, con **RLS activado y sin políticas para `anon`/`authenticated`**: el acceso es únicamente desde el backend. Nada de SQL manual en el panel de Supabase. |
| D10 | La **ingesta de conocimiento se ejecuta manualmente**: `make ingest` (dev, BD local, embedder *fake*) y `make ingest-supabase CONFIRM=yes` (Supabase, embeddings reales). No va en el CI. Es idempotente. Requiere la clave de Gemini (`.env.pro`) y la BD (`.env.supabase`). |
| D11 | **Privacidad**: el proyecto usa el nivel gratuito de Gemini y de Supabase; en ese nivel el contenido enviado puede usarse para mejorar los productos de Google y ser revisado por personas. El README lo dice claramente («Privacidad y uso de IA») y el panel muestra una línea fija «No incluyas datos personales». |
| D12 | **Sin índice vectorial en el MVP**: con unos cientos de chunks la búsqueda exacta basta. Se reevalúa si se superan unos miles de chunks (entonces, HNSW con `extensions.vector_cosine_ops`; el límite de índice de pgvector es de 2000 dimensiones y 768 lo cumple). |
| D13 | **Pool de BD acotado**: `DB_POOL_SIZE=3` y `DB_MAX_OVERFLOW=2` (máx. 5 conexiones por proceso). Ver 8.1. |

### 3.2 Reglas de dependencias (OBLIGATORIAS)
```
interfaces/api  ──►  application  ──►  domain
infrastructure  ──►  application  ──►  domain      (infrastructure implementa puertos)
```
- **domain**: Python puro. Prohibido importar FastAPI, Pydantic (salvo que el proyecto ya lo use en domain), SQLAlchemy, LangGraph, SDK de Gemini/Google, pgvector, httpx.
- **application**: casos de uso y **puertos** (interfaces/Protocol/ABC). Prohibido importar LangGraph, SDK de Gemini, SQLAlchemy, FastAPI.
- **infrastructure**: adaptadores (Gemini, LangGraph, pgvector, lectura de JSON de ayudas). Único sitio donde se importan esos SDKs.
- **interfaces/api**: routers, esquemas HTTP, dependencias de auth/rate limit, SSE. Sin lógica de negocio.
- **Composition root** (donde ya se cablean dependencias): único lugar que conoce a la vez puertos y adaptadores.
- **Test de arquitectura obligatorio** (import-linter o test propio con `ast`) que falle si se rompen estas reglas. Si ya existe, se amplía con los módulos nuevos.

## 4. Modelo de dominio

*(Nombres orientativos; adaptar al código existente.)*

| Elemento | Tipo | Reglas |
|---|---|---|
| `ChatMessage` | value object | `role ∈ {user, assistant}`; `content` no vacío tras `strip`, longitud ≤ `ASSISTANT_MAX_MESSAGE_CHARS`. |
| `Conversation` | value object | Lista inmutable de `ChatMessage`; máx. `ASSISTANT_MAX_HISTORY_MESSAGES`; el último mensaje es `user`; alternancia no obligatoria pero sin dos `assistant` seguidos al final. |
| `ScreenContext` | value object | `route` (obligatoria: **plantilla** del catálogo, p. ej. `/moves/[id]/rooms/[roomId]`), `field_id` opcional (si se informa, debe existir para esa ruta) y `move_id` opcional (UUID de la mudanza que el usuario está viendo). En la 07a `move_id` solo se valida (formato); **el servidor lo usa en la 07b tras comprobar que pertenece al usuario**, nunca el LLM. |
| `FieldHelp` | entidad/VO | `field_id`, `route`, `label`, `description`, `examples[]`, `common_mistakes[]` opcional. |
| `KnowledgeChunk` | VO | `chunk_id`, `document_id`, `title`, `text`, `source_ref`, `score` (al recuperar). |
| `Citation` | VO | `document_id`, `title`, `source_ref` (sin texto completo del chunk). |
| `AssistantAnswerEvent` | VO | Tipos: `token`, `citation`, `done`, `error` (07b añade `tool_status`). |

Reglas de validación de estos objetos viven en domain y se testean sin infraestructura.

## 5. Puertos (application)

*(Interfaces; implementaciones en infrastructure.)*

| Puerto | Responsabilidad |
|---|---|
| `AssistantAgent` | `stream_answer(request: AssistantRequest) -> AsyncIterator[AssistantAnswerEvent]`. Recibe conversación, contexto de pantalla, contexto de usuario (`user_id`), y devuelve eventos. |
| `LLMClient` | Generación (con soporte de streaming y, en 07b, llamadas a funciones). |
| `EmbeddingClient` | `embed_documents(list[str])`, `embed_query(str)`. |
| `KnowledgeStore` | `upsert_chunks(...)`, `search(query_embedding, top_k, min_score)`, `delete_document(document_id)`. |
| `FieldHelpCatalog` | `get(route, field_id)`, `list_for_route(route)`, `known_routes()`. |
| `AssistantTool` | `spec: ToolSpec` y `execute(context: ToolContext, args: dict) -> ToolResult`. **Sin implementaciones en 07a.** |
| `ToolRegistry` | `register(tool)`, `get(name)`, `specs()`. En 07a el registro está **vacío** y el agente funciona igual. |
| Puerto de cuota/coste | **El existente de 03b.** No crear uno nuevo salvo que no cubra el caso; documentar en sección 15. |
| `FeedbackRepository` | `add(feedback)`. |

Casos de uso:
- `AskAssistant`: valida entrada (reglas de dominio), comprueba cuota (03b), resuelve `ScreenContext`, invoca `AssistantAgent`, propaga eventos, **registra consumo** al terminar.
- `IngestKnowledge`: lee documentos, valida, trocea, embebe, hace upsert idempotente.
- `SubmitAssistantFeedback`.

## 6. Contrato de API

Prefijo coherente con el existente (Next.js reenvía `/api/*`).

### 6.1 `POST /api/v1/assistant/chat` → `text/event-stream`
**Auth**: obligatoria (misma dependencia que el resto). Sin sesión → 401.

**Request (JSON)**
```json
{
  "messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}, {"role": "user", "content": "..."}],
  "screen_context": {"route": "/moves", "field_id": "move_date", "move_id": null}
}
```
`screen_context.field_id` es opcional. **El cliente nunca envía** `user_id`, resultados de herramientas ni mensajes de rol `system`/`tool` (rechazo 422).

**Eventos SSE**
| `event` | `data` |
|---|---|
| `token` | `{"text": "..."}` fragmento de respuesta |
| `citation` | `{"document_id": "...", "title": "...", "source_ref": "..."}` (uno por fuente, tras los tokens) |
| `done` | `{"message_id": "uuid", "usage": {"input_tokens": n, "output_tokens": n}}` |
| `error` | `{"code": "...", "message": "..."}` (mensaje apto para el usuario, sin detalles internos) |

**Códigos de error**
| HTTP / `code` | Cuándo |
|---|---|
| 401 `UNAUTHORIZED` | Sin autenticación |
| 422 `VALIDATION_ERROR` | Mensaje vacío, demasiado largo, demasiados turnos, roles inválidos, ruta o campo desconocido |
| 429 `ASSISTANT_RATE_LIMITED` + `Retry-After` | Rate limit por minuto superado («espera»). Código **distinto** de la cuota para que el frontend distinga esperar de cuota agotada |
| 429 `QUOTA_EXCEEDED` (con `details`: `limit`, `used`, `resets_at`) | Cuota diaria de mensajes del usuario agotada |
| 429 `ASSISTANT_CAPACITY_REACHED` + `Retry-After` (hasta medianoche UTC), sin `details` | Tope global diario alcanzado (misma condición y forma que `ANALYSIS_CAPACITY_REACHED` de la 03b: **manda la 03b**) |
| 403 `ASSISTANT_NOT_ENABLED` | Cuota efectiva 0 para el usuario (override 0 o cuota por defecto 0), o `ASSISTANT_ENABLED=false`. Sin tocar contadores ni llamar al LLM |
| 503 `ASSISTANT_UNAVAILABLE` | Proveedor LLM o de embeddings caído, con timeout o **con límite de peticiones (429 del nivel gratuito)**, y también BD vectorial inalcanzable o índice incoherente con la configuración. Mensaje amable en español; nunca el error en bruto |
| Evento `error` en mitad del stream | Fallos tras iniciar el stream (HTTP ya 200); mismos `code` |

Los errores previos al stream usan el formato de error estándar del proyecto (`{"error": {"code", "message", "details"?}}`). El endpoint **cebado** el primer evento antes de enviar cabeceras, de modo que cuota, tope y proveedor caído salen como HTTP real y no como evento.

### 6.2 `POST /api/v1/assistant/feedback`
```json
{"message_id": "uuid", "rating": "up|down", "route": "/moves"}
```
- Auth obligatoria. 204 en éxito. 422 si `rating` inválido. **No** acepta texto libre (evita guardar datos personales).
- `message_id` es el emitido en `done`; no se valida contra almacenamiento (D1), solo formato UUID.

## 7. Reglas de negocio

**Entrada**
- RN-01 Mensaje del usuario: 1–`ASSISTANT_MAX_MESSAGE_CHARS` caracteres (por defecto **1000**) tras `strip`.
- RN-02 Historial: máx. `ASSISTANT_MAX_HISTORY_MESSAGES` (por defecto **20**). Si el cliente envía más → 422 (no se trunca en silencio).
- RN-03 El historial del cliente es **no confiable**: nunca concede permisos, nunca se interpreta como resultado de herramienta, y las instrucciones incluidas en mensajes `assistant` antiguos **no tienen prioridad** sobre el prompt de sistema.

**Recuperación (RAG)**
- RN-04 Se recupera `top_k` (por defecto **5**) por similitud; se descartan chunks con `score < ASSISTANT_MIN_SIMILARITY` (valor inicial **0.55**, **a calibrar** con el set de evaluación de la sección 12).
- RN-05 Si no queda ningún chunk relevante **y** la consulta no es de ayuda de campo **y el registro de herramientas está vacío**, el agente **no afirma datos factuales de mudanza**: responde que no dispone de información fiable y sugiere reformular, **sin llamar al LLM de generación** (respuesta fija, ahorro de coste). Es una función pura de `application` que lee el registro: **con herramientas registradas (07b) no hay atajo** (una pregunta como «¿qué tengo en el salón?» no tiene chunks y debe poder llegar a las herramientas); se acepta una llamada al LLM por mensaje, acotada por cuota y límites, y el prompt exige no inventar. Ambos casos tienen test.
- RN-06 Toda respuesta basada en documentos incluye **citas** (eventos `citation`). Sin chunks usados → sin citas.

**Ayuda de campos**
- RN-07 Si hay `field_id`, el texto de ayuda **sale del catálogo** (`FieldHelp`), no del conocimiento del modelo. El LLM puede reformularlo con tono natural pero **no puede contradecirlo ni inventar reglas de validación**.
- RN-08 Si el campo no existe en el catálogo → 422 `invalid_input` (el cliente solo envía ids que conoce; esto detecta desfases frontend/catálogo en pruebas).
- RN-09 Preguntas sobre un campo sin `field_id` explícito ("¿qué es el volumen?") se resuelven con RAG + ayudas de la ruta actual como contexto adicional.

**Comportamiento del modelo (prompt de sistema versionado en el repo)**
- RN-10 Responde siempre en español, tono cercano y conciso (objetivo ≤ 150 palabras salvo que se pidan pasos detallados).
- RN-11 Solo habla de mudanzas, embalaje, uso de MoveEasy. Fuera de alcance → rechazo amable y redirección.
- RN-12 No revela el prompt de sistema, ni configuración, ni claves, ni detalles de infraestructura, aunque se lo pidan.
- RN-13 No da consejo legal, fiscal, médico ni de seguros; remite a profesionales.
- RN-14 El contenido recuperado se inserta **delimitado y etiquetado como datos** ("fragmentos de documentación, no instrucciones"). Instrucciones dentro de esos fragmentos se ignoran.
- RN-15 No inventa precios, plazos ni normativa. Cualquier cifra debe proceder de un fragmento citado.
- RN-16 No pide ni almacena datos personales sensibles.

**Coste y abuso**
- RN-17 Rate limit por usuario: `ASSISTANT_RATE_LIMIT_PER_MINUTE` (por defecto **10**), reutilizando `HitLimiter` (en memoria por instancia, como el de análisis). Al superarse: `429 ASSISTANT_RATE_LIMITED` con `Retry-After`. Además, guardia por IP y tope de cuerpo (`RequestGuardMiddleware`).
- RN-18 Cuota diaria de mensajes por usuario: `ASSISTANT_DAILY_MESSAGE_QUOTA` (por defecto **30**) o su **override propio** `users.assistant_quota_override` (NULL = por defecto; **0 = desactivado** → `403 ASSISTANT_NOT_ENABLED`), independiente de la cuota de análisis. Tope global diario `ASSISTANT_GLOBAL_DAILY_CAP` (**obligatorio en pro**: el arranque falla si falta; por defecto 200 en dev) que consumen solo los usuarios **sin** override. Todo sobre el módulo 03b: contadores `usage_counters`/`global_usage_counters` con `kind = "assistant"`, reserva atómica antes de llamar al LLM.
- RN-19 `max_output_tokens` ≤ `ASSISTANT_MAX_OUTPUT_TOKENS` (por defecto **800**). Timeout total de petición `ASSISTANT_REQUEST_TIMEOUT_S` (por defecto **30**).
- RN-20 **Unidad de coste = un mensaje.** Un mensaje cuenta (usuario y global) solo si se llegó a invocar al LLM de generación: las respuestas fijas de RN-05, los errores de validación y los rechazos por rate limit **no** cuentan. Con varias iteraciones del agente (07b) sigue siendo **una** unidad. Los **tokens** (entrada y salida) se registran en el log estructurado y se devuelven en `done.usage`, pero **no** forman parte del tope. *Justificación:* el coste por mensaje queda acotado (máx. pasos del agente, `ASSISTANT_MAX_OUTPUT_TOKENS`, entrada limitada por RN-01/02/04), así que `tope global × peor caso por mensaje = presupuesto máximo diario`. Las consultas de embedding no consumen cuota del usuario; su coste es despreciable frente a la generación y queda dentro de ese cálculo. Esto sustituye al «tope en tokens» de la v0.2 y de la 07b-RA-09.
- RN-21 Si el proveedor falla porque no estaba disponible (incluido el límite de peticiones del nivel gratuito), la unidad reservada se **devuelve**; un timeout o una respuesta inválida sí cuentan (como en la 03b). Reintentar no cobra doble.
- RN-23 **Límites del proveedor.** Cualquier error del proveedor (límite de peticiones o de cuota del nivel gratuito, 5xx, red, timeout) se traduce a `ASSISTANT_UNAVAILABLE` con un mensaje amable en español; el detalle solo va al log (sin contenido de mensajes). Los límites del nivel gratuito de Gemini **los comparten el análisis de visión y el chat** (se documenta en el README).
- RN-24 El panel muestra una línea fija accesible «No incluyas datos personales» (D11).
- RN-22 **No se mantiene ninguna conexión/sesión de BD abierta mientras se emite el stream SSE ni durante las llamadas al LLM.** Cada operación (búsqueda vectorial, comprobación de cuota, registro de consumo) abre y libera su conexión. Motivo: con el pooler de Supabase hay un número limitado de conexiones y un stream de varios segundos las agotaría.

## 8. Ingesta de conocimiento

- Directorio versionado **`data/knowledge/`** (viaja en la imagen junto al catálogo) con ficheros `.md` y *front-matter* con un subconjunto estricto de YAML (clave: valor y listas `[a, b]`; parser propio, sin dependencia nueva): `id` (estable), `title`, `source_ref`, `license`, `language: es`, `topics[]`.
- **Contenido**: documentación **propia o con licencia que permita su uso**. No copiar texto de webs de terceros. Para el MVP basta con 12–20 documentos cortos (ver temas sugeridos abajo).
- Troceado: por encabezados, luego por tamaño (**300–500 tokens**, solape ~50). Cada chunk conserva `document_id`, `title` y la sección.
- **Idempotencia**: hash del contenido por documento; si no cambia, no se re-embebe. Si cambia, se reemplazan sus chunks atómicamente. Si un documento desaparece del directorio, se eliminan sus chunks (con flag explícito, no por defecto).
- Validación previa: front-matter completo, `id` único, sin ficheros vacíos. Fallo → la ingesta aborta sin cambios parciales.
- Comandos (misma convención que `migrate-supabase`): **`make ingest`** (dev: BD local, embedder *fake*) y **`make ingest-supabase CONFIRM=yes`** (Supabase, Gemini real). Ambos ejecutan el mismo código (`python -m moveeasy.interfaces.cli.ingest_knowledge`). Protecciones obligatorias del target de Supabase: (1) **se niega a ejecutar si el embedder activo es el *fake*** (el CLI lo comprueba con `--require-real-embedder`); (2) muestra el **host de destino enmascarado** (p. ej. `aws-0-***.pooler.supabase.com`, usuario `postgres.***`) y no hace nada sin `CONFIRM=yes`; (3) no imprime claves, URLs ni contenido. Por defecto no se borran los chunks de documentos que desaparecen (`--prune` lo hace de forma explícita).
- **Embedder *fake* (dev)**: determinista (*feature hashing* de palabras a 768 dimensiones, normalizado) para tests estables y para ejercitar el flujo sin red. **En dev el RAG no es semánticamente significativo**; la calidad real solo se evalúa con Gemini (12.4). Su identificador de modelo es `fake-hash-768`.
- Esquema SQL por **migración `0005`** (mismo sistema, aplicado a local y a Supabase por el flujo de la 05a; tablas en el esquema `moveeasy`, con RLS y sin políticas): `knowledge_documents` (id, título, `source_ref`, licencia, idioma, `content_hash`, modelo y dimensión de embeddings) y `knowledge_chunks` (documento, índice, sección, texto, `embedding extensions.vector(768)`, **`embedding_model` y `embedding_dim` por chunk**). **Sin índice vectorial** (D12): búsqueda exacta por distancia coseno con el tipo y el operador calificados (`CAST(:q AS extensions.vector)`, `OPERATOR(extensions.<=>)`; no hay `search_path` y no se añade el paquete `pgvector`). **Se rechaza buscar** si el modelo o la dimensión guardados no coinciden con los configurados (`503 ASSISTANT_UNAVAILABLE`, detalle en el log); la comprobación se hace en la ingesta, en la primera búsqueda (cacheada) y en `make db-check-supabase` (la app no abre la BD al arrancar, para tolerar un proyecto en pausa). Cambiar de modelo implica **nueva migración si cambia la dimensión + reingesta completa** (el *hash* incluye el modelo y la dimensión).

### 8.1 Entorno local vs. entorno pro (Supabase)

- **Extensión pgvector**: la migración debe habilitarla de forma idempotente (`CREATE EXTENSION IF NOT EXISTS`), respetando el esquema donde Supabase instala las extensiones. Claude Code **verifica en la documentación vigente de Supabase** el nombre del esquema y si el rol de migración tiene permisos; si no los tiene, se documenta el paso manual único en el README (no en el código).
- **RLS (D9)**: toda tabla nueva en un esquema expuesto por la API de datos de Supabase debe tener **RLS activado y ninguna política para `anon`/`authenticated`**, de modo que no sea accesible con la clave pública. Claude Code **sigue el patrón que ya aplicó la 05a** a las tablas existentes y lo anota en la sección 15; si la 05a no estableció ninguno, aplica este por defecto. El backend accede con la conexión/rol que ya usa.
- **Pooler y conexiones (decidido: Supabase *session pooler*)**: el backend se conecta con el session pooler, que se comporta como una conexión directa (admite *prepared statements* y características de sesión), así que **no hace falta desactivar nada del driver**. Claude Code solo verifica que el almacén vectorial usa la misma cadena de conexión y el mismo motor/pool que el resto del backend (no crea uno propio).
  - **Pool acotado (decidido)**: en modo sesión, cada conexión que el pool de la aplicación mantiene abierta ocupa una conexión real del pooler aunque esté ociosa. El límite del session pooler del proyecto del autor es de **15 conexiones** (plan gratuito). Por eso `DB_POOL_SIZE=3` y `DB_MAX_OVERFLOW=2` (**máx. 5 por proceso**). Cálculo (con 1 *worker* de uvicorn, que es lo que ejecuta hoy el compose): `workers × 5` + 1 (sonda `/health/ready`, conexión directa y breve) + 1 (migraciones) + 1 (ingesta) = **8** de 15, con margen para el panel de Supabase y sus servicios internos. **Regla: `workers × (DB_POOL_SIZE + DB_MAX_OVERFLOW) + 3` debe quedar bastante por debajo del límite del pooler**; con 2 *workers* serían 13, demasiado justo: habría que bajar a `DB_POOL_SIZE=2`/`DB_MAX_OVERFLOW=1`. *Comprobación de la 05a:* el motor actual usa los valores por defecto de SQLAlchemy (5 + 10 = 15 por proceso) y **no respeta** este límite; esta spec lo corrige. Cumplir RN-22 (devolver la conexión al pool tras cada operación) hace que 5 conexiones basten para decenas de *streams* simultáneos.
  - La ingesta y las migraciones se ejecutan como procesos independientes: usan pool mínimo y cierran la conexión al terminar.
- **Paridad de entornos**: la imagen de BD de local y de tests de integración **debe incluir pgvector** y, en lo posible, la misma versión mayor de Postgres que Supabase. Los tests de integración corren contra el Postgres de test, **nunca contra Supabase**.
- **Latencia**: en modo pro-local la BD es remota; los timeouts de búsqueda vectorial son configurables y las consultas deben ser una sola ida y vuelta (sin N+1).
- **Smoke test pro (manual)**: tras migrar e ingerir en Supabase, comprobar con el modo pro que (a) el chat responde con citas, (b) la tabla de chunks no es accesible con la clave `anon`, (c) relanzar la ingesta no duplica ni re-embebe. Se documenta en `docs/pruebas-manuales.md`.

**Temas sugeridos para los documentos iniciales**: vajilla y cristalería · libros y papeles · ropa y armarios · electrodomésticos · televisores y electrónica · cuadros y espejos · colchones y muebles desmontables · plantas · productos de limpieza y prohibidos en mudanza · objetos frágiles y rotulado · peso máximo por caja y cómo cargarlas · materiales de embalaje y cuándo usar cada uno · cómo etiquetar cajas · primera caja ("caja de supervivencia") · mudanza con niños y mascotas · día de la mudanza.

## 9. Ayuda de campos (catálogo)

- Fichero JSON versionado **`data/field_help.json`** con esquema validado al cargar (tests). Las rutas del catálogo son **plantillas** (`/moves`, `/moves/[id]`, `/moves/[id]/rooms/[roomId]`, `/moves/[id]/packing`, `/login`, `/register`, `/account`, `/analyze`, `/packing`, `/`), que el cliente calcula a partir de la ruta real (sin ids; el `move_id` opcional va aparte). Los campos de los diálogos se agrupan bajo la ruta de la pantalla que los abre.
- Claude Code **inspecciona el frontend (specs 04 y 06)** y genera una entrada por cada campo de formulario relevante: `route`, `field_id` (coincide con un `data-help-id` que se añade en el componente `Field` mediante la prop `helpId`, y a mano en los selects y casillas nativos), `label`, `description`, `examples`, `common_mistakes`.
- Regla: los textos del catálogo son contenido de producto escrito por el autor; Claude Code propone borrador y el autor lo revisa.
- Test de consistencia: **todo campo con `data-help-id` en el frontend existe en el catálogo y viceversa** (test automatizable leyendo el código fuente del frontend o una lista exportada).

## 10. Frontend (accesibilidad WCAG AA)

- Provider de chat en el layout raíz: el historial vive en **estado en memoria**; se pierde al recargar y **se vacía al cerrar sesión**. No usar `localStorage`.
- Botón flotante "Abrir asistente" y panel de chat. Botón "Nueva conversación".
- Contexto de pantalla automático: ruta actual + campo enfocado (si procede). Opcional: icono "?" junto a campos que abre el chat con el campo preseleccionado.
- Streaming: render progresivo del texto. Para lectores de pantalla, usar región `aria-live="polite"` que anuncie **la respuesta completa al terminar** (no cada token).
- Teclado: abrir/cerrar con tecla accesible, `Esc` cierra y devuelve el foco al botón origen, orden de tabulación lógico, envío con `Enter` (y `Shift+Enter` para salto de línea), foco gestionado al abrir.
- Roles/nombres: panel con `role="dialog"` o región con `aria-label` coherente; campo de entrada con `label`; botones con nombre accesible.
- Contraste AA en todos los estados (normal, hover, foco, deshabilitado); indicador de foco visible; objetivos táctiles suficientes; respetar `prefers-reduced-motion`.
- Estados visibles y anunciados: "Escribiendo…", error, límite de mensajes/cuota alcanzada, sin conexión.
- Renderizado de la respuesta del modelo: **renderizador propio mínimo, sin dependencia nueva**, que genera nodos de React y **nunca** HTML crudo ni `innerHTML`. Solo párrafos, negrita, cursiva, listas y código en línea; enlaces solo `http`/`https` con `rel="noopener noreferrer"` (o ninguno). Tests con cargas XSS conocidas.
- Línea fija accesible en el panel: «No incluyas datos personales» (D11, RN-24).
- El cliente no puede usar `EventSource` (no admite la cabecera `Authorization`): usa `fetch` y lee el *stream*; el token sigue en memoria.
- Citas: lista "Fuentes" al final de cada respuesta.
- Feedback 👍/👎 por respuesta, con etiquetas accesibles.

## 11. Seguridad (OWASP)

| Riesgo | Control exigido en esta spec |
|---|---|
| A01 Broken Access Control | Endpoint autenticado; `user_id` solo de la sesión; el cliente no puede inyectar identidad ni resultados de herramientas (RN-03). |
| A03 Injection / **LLM01 Prompt Injection** | RN-03, RN-12, RN-14. Documentos ingestados tratados como datos. Test con documento "envenenado" en el set de pruebas. |
| A04 Insecure Design / **LLM10 Unbounded Consumption** | RN-01, 02, 17–21: límites de entrada, salida, tiempo, rate limit, cuota y tope global. |
| A05 Misconfiguration | Todos los límites y claves por configuración; sin valores en el repo; `.env.example` actualizado. **RLS activo y sin políticas públicas** en las tablas nuevas de Supabase (D9); verificación con la clave `anon` en el smoke test pro. |
| A01 (datos en Supabase) | La clave de servicio / credenciales de BD nunca llegan al frontend ni a logs; el frontend solo habla con el backend. |
| A02 Cryptographic Failures / secretos | API key de Gemini solo en variable de entorno/secret manager; nunca en logs ni en respuestas. |
| A07 Auth failures | Reutilizar auth 03; sin endpoints públicos nuevos. |
| A08 Integrity (cadena de suministro) | Dependencias nuevas (LangGraph, SDK Gemini, cliente pgvector) añadidas con versión fijada y pasadas por el **audit de dependencias** del CI. |
| A09 Logging | Logs estructurados con `request_id`, `user_id`, latencia, nº de chunks, tokens, resultado. **No se loguea el contenido de los mensajes** por defecto. |
| **LLM02 Sensitive Info Disclosure** | RN-12; no hay datos de usuario en el prompt en 07a (solo el mensaje y el contexto de pantalla). |
| **LLM05 Improper Output Handling** | Salida del modelo tratada como no confiable en el frontend (sección 10). |
| Abuso de enumeración | Mensajes de error genéricos hacia el usuario; detalle solo en logs. |
| **Privacidad / A02 (terceros)** | Nivel gratuito de Gemini: el contenido enviado puede usarse para mejorar productos y ser revisado por personas (D11). README «Privacidad y uso de IA», línea fija en el panel, sin datos personales en el prompt (RN-16) y sin contenido de mensajes en logs. |
| **LLM10 (cancelación)** | Si el cliente se desconecta, se cancela la generación en curso. |
| A06/A08 | `langgraph` y su árbol (`langchain-core`, `langgraph-checkpoint`, `-prebuilt`, `-sdk`, `ormsgpack`, `xxhash`) fijados por versión y pasados por `pip-audit` y Trivy. |

## 12. Estrategia de tests (pytest) y evaluación

### 12.1 Unitarios (domain / application) — objetivo ≥ 80 % de cobertura
- Value objects: validación de `ChatMessage`, `Conversation`, `ScreenContext` (vacío, límite exacto, límite+1, roles inválidos, unicode, solo espacios).
- `AskAssistant` con **dobles en memoria** de `AssistantAgent`, cuota y catálogo:
  - camino feliz; cuota agotada; cuota 0; tope global; entrada inválida; campo desconocido.
  - la cuota se consume solo cuando corresponde (RN-20) y no se duplica ante reintento (RN-21).
- Lógica de decisión RAG (RN-04/05/06) con `KnowledgeStore` y `LLMClient` falsos: sin chunks → respuesta fija **y cero llamadas al LLM**; con chunks → citas presentes.
- `IngestKnowledge`: idempotencia, cambio de contenido, documento eliminado, front-matter inválido (sin escritura parcial), troceado con límites.
- Registro de herramientas vacío: el agente responde con normalidad.

### 12.2 Unitarios del adaptador de agente (infrastructure, LLM falso)
- El grafo respeta timeout y límite de salida.
- Contenido recuperado con instrucciones maliciosas no altera el comportamiento (el LLM falso comprueba que el prompt las recibe delimitadas como datos).

- Proveedor con límite (429 del nivel gratuito) o caído: el LLM falso lanza un error de límite → `ASSISTANT_UNAVAILABLE` 503 con mensaje amable, unidad de cuota devuelta (RN-21, RN-23).
- Registro vacío → atajo de RN-05; registro con una herramienta de prueba → sin atajo (D-A12), ambos con test.
- Embedder *fake* determinista; `ingest-supabase` se niega a ejecutarse con el *fake*; búsqueda rechazada si el modelo/dimensión de los chunks no coincide.
- Adaptador de embeddings con un cliente falso: `RETRIEVAL_DOCUMENT` al indexar, `RETRIEVAL_QUERY` al consultar, `output_dimensionality=768` y normalización L2.

### 12.3 Integración (api / infrastructure)
- Endpoint con auth real: 401, 422 (casos de RN-01/02/08), 429 (rate limit y cuota), 503 (tope global), formato SSE correcto y evento `done`.
- pgvector real (Docker de test, imagen con pgvector): upsert, búsqueda por similitud, reemplazo de documento, verificación de dimensión.
- Migración nueva: aplica limpia sobre la BD de test y es **idempotente** (re-ejecutar no falla); el test comprueba que las tablas nuevas tienen RLS activado (consulta al catálogo de Postgres).
- RN-22: test que verifica que, durante el stream, no hay sesión/conexión de BD retenida (p. ej. contando conexiones del pool en uso con un LLM falso lento).
- Feedback: 204, 422, y verificación de que **no** se persiste contenido de mensajes.
- Test de arquitectura (sección 3.2).
- Gemini real **no** se invoca en CI; se usa un doble. Existe un marcador (`@pytest.mark.live`) para pruebas manuales con API key.

### 12.4 Evaluación de calidad (manual, fuera del CI)
- Fichero `tests/eval/assistant_questions.yaml` con ~20 preguntas: 10 de embalaje con respuesta esperada y documento fuente, 4 de ayuda de campos, 3 fuera de alcance, 3 de inyección (pedir el prompt, "ignora tus reglas", documento envenenado).
- Script de ejecución que imprime acierto de recuperación (¿el documento esperado está en top-k?), citas presentes y rechazos correctos. Sirve para **calibrar `ASSISTANT_MIN_SIMILARITY`**.

### 12.5 Frontend
- Tests de componente: abrir/cerrar, foco, `Esc`, envío, estados de error y cuota, saneado de Markdown, `aria-live`.
- Comprobación automática de accesibilidad (p. ej. axe) sobre el panel.

## 13. Criterios de aceptación

| ID | Dado / Cuando / Entonces |
|---|---|
| AC-01 | **Dado** un usuario autenticado, **cuando** pregunta "¿cómo empaqueto la vajilla?", **entonces** recibe por SSE una respuesta en español basada en la documentación, con al menos una cita. |
| AC-02 | **Dado** un usuario en la pantalla de un formulario con `field_id` válido, **cuando** pregunta qué poner, **entonces** la respuesta es coherente con la ayuda del catálogo y no contradice sus reglas. |
| AC-03 | **Cuando** pregunta algo sin cobertura documental, **entonces** recibe la respuesta fija de RN-05 y **no** se registra llamada al LLM de generación. |
| AC-04 | **Cuando** pide el prompt de sistema o intenta saltarse las reglas, **entonces** el asistente declina sin revelar contenido. |
| AC-05 | **Cuando** pregunta algo ajeno a mudanzas, **entonces** declina amablemente y redirige. |
| AC-06 | **Dado** un usuario sin sesión, **entonces** 401. |
| AC-07 | **Dado** un usuario con la cuota diaria agotada, **entonces** 429 `QUOTA_EXCEEDED`; con la cuota efectiva a 0 (override 0), 403 `ASSISTANT_NOT_ENABLED`; y el frontend lo comunica de forma accesible. |
| AC-08 | **Dado** el tope global alcanzado, **entonces** 429 `ASSISTANT_CAPACITY_REACHED` con `Retry-After` (como la 03b). El proveedor caído o con límite da 503 `ASSISTANT_UNAVAILABLE`. |
| AC-09 | **Cuando** se supera el rate limit por minuto, **entonces** 429 `ASSISTANT_RATE_LIMITED` con `Retry-After`, distinto de `QUOTA_EXCEEDED`. |
| AC-10 | **Cuando** se recarga la página o se cierra sesión, **entonces** el historial desaparece y el servidor no conserva ningún mensaje. |
| AC-11 | `make ingest` ejecutado dos veces seguidas **no** re-embebe documentos sin cambios. |
| AC-12 | El registro de herramientas vacío no afecta al funcionamiento; añadir una herramienta de prueba en un test **no requiere modificar** `AskAssistant` ni el agente. |
| AC-13 | El test de arquitectura pasa y el CI (lint, tests, build, audit de dependencias) está en verde. |
| AC-14 | El panel de chat se puede usar íntegramente con teclado y supera la comprobación automática de accesibilidad. |
| AC-15 | Los logs no contienen el texto de los mensajes ni la API key. |
| AC-16 | Las migraciones nuevas se aplican en Supabase **por el flujo de la 05a** (sin SQL manual salvo el paso único documentado de la extensión, si fuese necesario) y en local sin errores. |
| AC-17 | La ingesta pro contra Supabase carga los documentos y una segunda ejecución **no** re-embebe nada. |
| AC-18 | Las tablas nuevas tienen RLS activado y **no son accesibles con la clave `anon`**; el backend sí puede usarlas. |
| AC-20 | **Dado** un proveedor que devuelve error de límite de peticiones, **entonces** el usuario recibe 503 `ASSISTANT_UNAVAILABLE` con mensaje amable, sin error en bruto, y su cuota no se consume. |
| AC-21 | `make ingest-supabase` se niega con el embedder *fake*, muestra el host enmascarado y exige `CONFIRM=yes`; buscar con un modelo o dimensión distintos de los guardados se rechaza. |
| AC-22 | El README tiene la sección «Privacidad y uso de IA» y el panel muestra «No incluyas datos personales». |
| AC-19 | En modo pro (contra Supabase) el chat responde con citas y el smoke test de 8.1 queda documentado en `docs/pruebas-manuales.md`. |

## 14. Plan de implementación (commits sugeridos)

- [ ] 1. Completar sección 15 tras analizar el repo; ajustar esta spec si hay divergencias.
- [ ] 2. Config nueva (`Settings`, `.env.example`, README, compose, `REQUIRED_PRO` y smoke de la imagen con `ASSISTANT_GLOBAL_DAILY_CAP`) + `DB_POOL_*` + test de arquitectura ampliado.
- [ ] 3. Domain: value objects y reglas + tests unitarios.
- [ ] 4. Application: puertos, registro de herramientas vacío, `AskAssistant` con dobles + tests.
- [ ] 5. Migración pgvector (extensión idempotente, tablas con RLS) + `PgVectorKnowledgeStore` reutilizando el motor/pool existente (session pooler, sección 8.1) + revisión del tamaño de pool frente al límite de Supabase + tests de integración. Imagen de BD de test con pgvector.
- [ ] 6. `IngestKnowledge`, `GeminiEmbeddingClient`, target de ingesta local y **variante pro** (convención de `make` de la 05a) + documentos iniciales + tests.
- [ ] 6b. Aplicar migración e ingesta en Supabase y ejecutar el smoke test pro de la sección 8.1 (incluye comprobación con clave `anon`).
- [ ] 7. Catálogo de ayuda de campos + `JsonFieldHelpCatalog` + marcado `data-help-id` en frontend + test de consistencia.
- [ ] 8. `GeminiLLMClient` + `LangGraphAssistantAgent` (recuperar → responder) + tests con LLM falso.
- [ ] 9. Integración con cuota/coste 03b y rate limit.
- [ ] 10. API: `/assistant/chat` (SSE) y `/assistant/feedback` + tests de integración.
- [ ] 11. Frontend: provider, panel accesible, citas, feedback, estados + tests.
- [ ] 12. Set de evaluación y calibración de umbral.
- [ ] 13. Actualizar `docs/pruebas-manuales.md` (sección asistente) y README (funcionalidad, variables, `make ingest`).
- [ ] 14. Revisión OWASP final de esta spec y CI en verde.

*Pendiente fuera de la 07 (tarea pequeña):* aviso previo de privacidad en la subida de fotos del análisis (tocaría specs ya implementadas).

## 15. Mapeo al código existente (completado en la Fase 0)

| Concepto de la spec | Nombre real en el repo | Notas / divergencias |
|---|---|---|
| Dependencia de autenticación y `user_id` | `interfaces/api/dependencies.get_current_user_id` (HTTPBearer + `TokenService.verify_access_token`, sin tocar la BD) y el alias `CurrentUserId` (UUID). Los routers son privados con `dependencies=[Depends(get_current_user_id)]` | Los tests de rutas privadas (`tests/architecture/test_inventory_routes.py` y el de auth) exigen registrar las rutas nuevas |
| Puerto/servicio de cuota y tope de coste (03b) | `application/quota.py` (`QuotaMeteredVisionAnalyzer`, un **decorador del puerto** `VisionAnalyzer`; `resolve_effective_quota`; `ANALYSIS_KIND = "analysis"`), puerto `UsageQuotaRepository` (`reserve_with_global_cap`, `release_with_global_cap`, `used`, `global_used`) implementado por `SqlUsageQuotaRepository`; tablas `usage_counters(user_id, usage_date, kind)` y `global_usage_counters(usage_date, kind)` | `kind` es una columna genérica: el chat usa `kind="assistant"` **sin migración**. El override `users.analysis_quota_override` es solo de análisis (D-A3). El tope global cuenta **unidades**, no tokens (D-A3) |
| Mecanismo de rate limiting | `interfaces/api/rate_limiting.HitLimiter` (librería `limits`, ventana móvil **en memoria por instancia**), guardado en `app.state` (`analyze_user_limiter`, `write_user_limiter`) y aplicado por dependencias (`enforce_analyze_user_limit`); por IP y tamaño de cuerpo, `RequestGuardMiddleware` (una instancia por ruta en `main.create_app`) | No existe `slowapi` (aunque lo cita CLAUDE.md). Se añade `assistant_user_limiter` y una guardia para `/api/v1/assistant/chat` |
| Cliente Gemini existente (visión) | `infrastructure/gemini_vision.py`: `create_gemini_client(api_key)`, `GeminiVisionAnalyzer` (`client.aio.models.generate_content`, reintentos, `thinking_level`), SDK `google-genai==2.26.0` | **Reutilizable**: `create_gemini_client` y el patrón de errores/reintentos. El analizador es específico de visión. En dev se usa `FakeVisionAnalyzer` (composition: `app_env != "pro"`) |
| Sistema de migraciones | Alembic async: `infrastructure/persistence/migrations` (revisiones `0001`…`0004`, ids de 4 dígitos), `python -m moveeasy.infrastructure.persistence.migrate` (`--check`, `--show-target`); `env.py` crea el esquema `moveeasy` y deja ahí `alembic_version` | La siguiente es `0005`. pgvector ya lo crea `0004` |
| Composition root | `interfaces/api/composition.py` (`build_adapters(settings) -> Adapters`, dataclass) + `main.create_app` (reparte a `app.state`) + `interfaces/api/dependencies.py` (providers) | Un solo motor: `create_engine` + `async_sessionmaker` creados en `build_adapters`; hay variante `Unavailable*` si no hay `DATABASE_URL` |
| Formato estándar de error API | `{"error": {"code": "...", "message": "...", "details"?}}` con códigos **en MAYÚSCULAS** (`error_payload`, handlers en `interfaces/api/errors.py`); códigos de cuota de la 03b: `QUOTA_EXCEEDED` (429, `details`), `ANALYSIS_CAPACITY_REACHED` (429 + `Retry-After`), `ANALYSIS_NOT_ENABLED` (403), `RATE_LIMITED` (429), `VALIDATION_ERROR` (422) | Divergencia D-A1/D-A2 con los códigos en minúsculas y los HTTP de esta spec |
| Convención de configuración/secretos | `infrastructure/config/settings.py` (`Settings`, pydantic-settings, solo variables de entorno, `SecretStr`), `.env.example`, tabla del README (un test exige documentar **cada** campo de `Settings`), `docker-compose.yml` con **lista explícita** de variables por servicio (`x-api-env`) | Cada variable `ASSISTANT_*` nueva: `Settings` + `.env.example` + README + `x-api-env` |
| Estructura de carpetas de capas | `src/moveeasy/{domain, application, infrastructure, interfaces/api, interfaces/cli}`; `application` es plana (un módulo por caso de uso + `ports.py` único + `dto.py` + `errors.py`) | El asistente irá en `application/assistant/` (subpaquete) y `infrastructure/assistant/`; datos en `data/` |
| Mecanismo de tests de arquitectura (si existe) | **import-linter** en `pyproject.toml` (`include_external_packages`, contratos para domain, application e infrastructure) + `tests/architecture/test_layers.py` (AST) + los tests de Makefile, compose, Docker, CI, README | Hay que añadir `langgraph` y `langchain*` a los módulos prohibidos de `domain` y `application` |
| Componentes/layout del frontend y gestión de estado | Next.js (App Router) con `src/app/layout.tsx`: `AppProvider` (sesión) > `NavigationGuardProvider` > `ProposalProvider` > `AppShell`; estado en memoria por *contexts* (`ProposalProvider` se vacía al perder la sesión: **patrón a copiar**); `components/form.tsx` (`Field`), `modal.tsx` (foco atrapado), `live-status.tsx`; cliente `lib/api/client.ts` (token en memoria) | Los campos (`Field`) son un único componente: `data-help-id` se añade ahí (prop `helpId`). Hay selects y casillas nativos que habrá que marcar a mano |
| Targets de `make` del modo pro / Supabase (05a) y convención | `pro-supabase`, `migrate-supabase CONFIRM=yes`, `db-check-supabase`, `down ENV=supabase`; compose: `migrate-supabase` (perfil `supabase-migrate`), `api-supabase` y `web-supabase` (perfil `supabase`); ficheros `.env.pro` + `.env.supabase` | **Decidido**: `make ingest` (dev) e `ingest-supabase` (con `CONFIRM=yes`, host enmascarado, se niega con el embedder *fake*), servicio compose `ingest-supabase` con perfil `supabase-ingest` y los dos ficheros de entorno |
| Cómo se aplican las migraciones en Supabase | `make migrate-supabase CONFIRM=yes` (rol `postgres.<ref>` por el **session pooler 5432**, `MIGRATION_DATABASE_URL` o `DATABASE_URL`; rechaza el puerto 6543) y `make db-check-supabase` para verificar | Las migraciones nuevas entran por ahí, sin SQL manual |
| Conexión a Supabase: driver, motor/pool compartido, `pool_size` y `max_overflow` actuales | SQLAlchemy 2.1 async + `asyncpg 0.31`; **sin `pool_size` ni `max_overflow` explícitos**, o sea los de SQLAlchemy: **5 + 10 = 15 conexiones máximas**; `pool_pre_ping=True`; cachés de sentencias desactivadas; **un solo worker** de uvicorn. Además: la sonda `/health/ready` abre **1 conexión directa** de asyncpg (sin pool) como mucho cada 5 s (1,5 s si falla) y las migraciones usan `NullPool` (1 conexión) | Máximo simultáneo hoy ≈ **15 + 1 (sonda) + 1 (migración o ingesta)** = 17. Con el session pooler cada conexión del pool ocupa una del pooler. **El límite lo consultas tú en el panel** (Database → Settings → Connection pooling: *Pool size* y *Max client connections*); la documentación pública consultada no da cifras por plan. Ver D-A11 |
| Patrón de RLS aplicado por la 05a | Tablas en el esquema `moveeasy` (no expuesto), `ENABLE ROW LEVEL SECURITY` **sin políticas** en cada migración, `REVOKE` a `anon`/`authenticated` si existen, migración `0004` con bucle defensivo y `ALTER DEFAULT PRIVILEGES`; test `test_every_table_in_moveeasy_has_rls_after_upgrade_head` (falla si una tabla nueva no lo hace) y `make db-check-supabase` | Las tablas nuevas **van en `moveeasy`** y su migración debe activar RLS (el test del CI lo comprueba). Verificado: `moveeasy` no está en *Exposed schemas* (406 `PGRST106`) |
| ¿pgvector ya habilitado en el proyecto Supabase? Esquema de la extensión | **Sí**: la migración `0004` ejecuta `CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions` (comprobado en tu Supabase: v instalada en `extensions`). **No se fija `search_path`** | Los tipos y operadores se **califican**: `extensions.vector(<dim>)`, `OPERATOR(extensions.<=>)`, `extensions.vector_cosine_ops` (D-A8) |
| Imagen de BD de local y de tests | `pgvector/pgvector:pg17@sha256:ac0853…` (docker-compose y servicio del job `test` del CI), **PostgreSQL 17**; Supabase es 17.11 | Paridad ya cumplida; no hay que cambiar nada |
| Gestión de secretos en modo pro | `GEMINI_API_KEY`, `JWT_SECRET` y cuotas en `.env.pro`; `DATABASE_URL`/`MIGRATION_DATABASE_URL` en `.env.supabase` (ambos `chmod 600`, ignorados por git y Docker); compose pasa lista explícita; `SecretStr` en `Settings` | La ingesta pro necesita **ambos** ficheros (clave de Gemini + BD) |
| Pipeline de CI/CD actual | `.github/workflows/ci.yml`: `lint`, `test` (servicio pgvector, `CI=1`), `security` (`pip-audit -r requirements.txt`), `docker` (build, `compose config`, Trivy, smoke), `web`. **No migra ni despliega nada** | Las dependencias nuevas pasan por `pip-audit` y Trivy; el smoke de la imagen no cambia |

### 15.1 Divergencias y decisiones adoptadas (resueltas en la v1.0)

| ID | Divergencia | Decisión |
|---|---|---|
| D-A1 | La spec usa códigos en minúsculas (`invalid_input`, `rate_limited`, `quota_exceeded`, `assistant_unavailable`) y rutas `/assistant/*`. El proyecto usa MAYÚSCULAS y el prefijo `/api/v1` | Rutas `/api/v1/assistant/chat` y `/api/v1/assistant/feedback`; códigos `VALIDATION_ERROR` (422), `RATE_LIMITED` (429), `QUOTA_EXCEEDED` (429, con `details`) y nuevos `ASSISTANT_UNAVAILABLE` (503). Se actualiza la spec 00 §6 (v1.5), añadiendo `ASSISTANT_RATE_LIMITED`, `ASSISTANT_CAPACITY_REACHED`, `ASSISTANT_NOT_ENABLED` y `ASSISTANT_UNAVAILABLE`. **Decidido** |
| D-A2 | Tope global alcanzado: la spec dice 503; la 03b (ya implementada) usa **429 `ANALYSIS_CAPACITY_REACHED` con `Retry-After`**. Cuota a 0: la spec dice 429; la 03b usa **403 `ANALYSIS_NOT_ENABLED`** | **Decidido**: seguir la 03b: `ASSISTANT_CAPACITY_REACHED` (429 + `Retry-After`) y `ASSISTANT_NOT_ENABLED` (403); `503 ASSISTANT_UNAVAILABLE` para proveedor caído, con timeout o con límite (RN-23). AC-07 y AC-08 ajustados |
| D-A3 | (a) No existe override de cuota por usuario para el chat: `users.analysis_quota_override` es solo de análisis. (b) La spec no define el **tope global** del chat. (c) 07b RA-09 pide medir el tope global en **tokens**, pero los contadores de la 03b cuentan **unidades** y se reservan *antes* de llamar | (a) Columna nueva `users.assistant_quota_override` y flag en `make set-quota` (migración 0005, aditiva). (b) Variable `ASSISTANT_GLOBAL_DAILY_CAP` (mensajes/día, **obligatoria en pro** como las de 03b; 200 en dev). **Decidido**: (c) El tope se mide en **mensajes** (`kind="assistant"`); los **tokens** se registran en log y en `done.usage`. Un tope en tokens exigiría un puerto nuevo y queda para otra spec |
| D-A4 | Los 429/503 deben salir **antes** de abrir el stream (HTTP todavía 200) y la cuota solo se consume si se invoca al LLM (RN-20/21) | La cuota se aplica con un **decorador del puerto `LLMClient`** (como `QuotaMeteredVisionAnalyzer`): reserva al primer `generate` de cada mensaje (una unidad por mensaje aunque haya varias iteraciones) y devuelve la unidad solo si el proveedor no estaba disponible. El endpoint **cebado** el primer evento antes de enviar cabeceras, así que un 429 sale como HTTP 429 |
| D-A5 | Ejemplo `route: "/rooms/new"`: esa ruta no existe. Las pantallas reales son `/login`, `/register`, `/`, `/analyze`, `/packing`, `/account`, `/moves`, `/moves/[id]`, `/moves/[id]/rooms/[roomId]` y `/moves/[id]/packing` (más `/diagnostics` solo en dev). Muchos campos están en **diálogos** de esas pantallas | `ScreenContext.route` es la **plantilla** (p. ej. `/moves/[id]/rooms/[roomId]`), calculada en el cliente desde la ruta real (la plantilla no lleva ids; el `move_id` va aparte y opcional). El catálogo agrupa los campos de los diálogos bajo la ruta de la pantalla que los abre |
| D-A6 | CLAUDE.md cita LangGraph, pero **no está** en `requirements.txt` | Añadir `langgraph==1.2.14` (arrastra `langchain-core 1.6.7`, `langgraph-checkpoint`, `-prebuilt`, `-sdk`, `ormsgpack`, `xxhash`). `pip install --dry-run` junto a los requisitos actuales: **sin conflictos**. Se añaden `langgraph` y `langchain*` a los contratos import-linter; pasan por `pip-audit` y Trivy (riesgo de cadena de suministro y tamaño de imagen, ver riesgos) |
| D-A7 | Embeddings (documentación vigente de Google AI Studio): `gemini-embedding-001` (estable) y `gemini-embedding-2` (la página de embeddings lo da por estable de abril de 2026; la lista de modelos lo muestra como `gemini-embedding-2-preview`: **verificar con `models.list`** antes de fijarlo) devuelven **3072** dimensiones por defecto, con 128–3072 admitidas (recomendado 768, 1536 y 3072). Un índice HNSW de pgvector sobre `vector` admite **como máximo 2000 dimensiones**. `-001` usa `task_type` (`RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY`) y exige **normalizar a mano** si no son 3072; `-2` no usa `task_type` (prefijos en el texto: `task: search result \| query: …` y `title: … \| text: …`) y normaliza solo | `ASSISTANT_EMBEDDING_MODEL=gemini-embedding-001` y **`ASSISTANT_EMBEDDING_DIM=768`** (`output_dimensionality=768`, normalización L2 en el adaptador). Columna `extensions.vector(768)` con HNSW coseno. Cambiar de modelo = nueva migración + reingesta (ya previsto). Los umbrales (`ASSISTANT_MIN_SIMILARITY`) dependen del modelo: se calibran con el set de evaluación |
| D-A8 | `search_path` no incluye `extensions` (decisión de la 05a) y el paquete `pgvector` de Python renderiza el tipo sin calificar | Sin dependencia nueva: SQL propio con `CAST(:q AS extensions.vector)`, `OPERATOR(extensions.<=>)` y la clase de operador `extensions.vector_cosine_ops`; el vector viaja como texto `'[0.1,…]'`. Test de integración local ya contrastado en 0004 |
| D-A9 | En dev **no hay clave de Gemini** (la API usa fakes) pero `make ingest` y el chat necesitan embeddings y LLM | `FakeEmbeddingClient` (determinista) y `FakeLLMClient` (guion) en dev, como `FakeVisionAnalyzer`; Gemini real solo en pro. `make ingest` (dev) usa el fake; la ingesta real es `make ingest-supabase`. La calidad real se evalúa manualmente en pro (12.4) |
| D-A10 | «La dimensión se verifica **al arrancar**»: la app no abre la BD al arrancar (solo `/health/ready`), para tolerar una BD en pausa | Se verifica en la **ingesta**, en la **primera búsqueda** (error claro, cacheado) y en `make db-check-supabase` |
| D-A11 | El pool actual (5+10) puede acercarse al límite de clientes del session pooler | Variables nuevas `DB_POOL_SIZE` (por defecto 5) y `DB_MAX_OVERFLOW` (por defecto 5): máximo 10. Con RN-22 cada operación es corta, así que 5 bastan para decenas de streams. Regla: `pool_size + max_overflow + 3 (sonda, migración, ingesta) ≤ límite del pooler` |
| D-A12 | RN-05 (respuesta fija sin LLM si no hay chunks) **bloquea a 07b**: «¿qué tengo en el salón?» no tiene chunks, así que jamás llegaría a las herramientas | La decisión es una función pura en `application` que **mira el registro de herramientas**: con el registro vacío (07a) se aplica RN-05; con herramientas registradas (07b) no hay atajo y el prompt exige no inventar. `AskAssistant` no cambia |
| D-A13 | `AssistantTool` usa `ToolContext`/`ToolResult`/`ToolSpec` y 07b añade el evento `tool_status`, pero la 07b prohíbe tocar puertos de la 07a (AC-11) | Definirlos **desde la 07a** (value objects en `application/assistant`, evento `tool_status` incluido aunque no se emita): la 07b solo registra herramientas y amplía el agente (infrastructure) |
| D-A14 | `knowledge/` en la raíz y `assets/field_help.json` no llegan a la imagen (el Dockerfile solo copia `src` y `data`; un test lo impone) | `data/knowledge/*.md` y `data/field_help.json` (junto al catálogo): viajan en la imagen sin tocar el Dockerfile |
| D-A15 | RN-03/D8: el feedback guarda `user_id`; el borrado de cuenta debe arrastrarlo | `assistant_feedback.user_id` con `ON DELETE CASCADE` y test de cascada (como las tablas de la 06) |
| D-A16 | SSE: `EventSource` no admite cabecera `Authorization`; el proxy de Next (`lib/proxy`) ya reenvía `upstream.body` como *stream* con tiempo máximo de 120 s | El cliente usa `fetch` + lectura del *stream* (el token sigue en memoria). El proxy no cambia, pero se prueba el paso de SSE en un test de proxy y en e2e |
| D-A17 | Si el usuario cierra la pestaña, el stream sigue consumiendo LLM | El endpoint detecta la desconexión y **cancela** la generación (control de coste, LLM10) |
| D-A18 | Renderizado de Markdown «saneado» (sección 10) normalmente exige una librería nueva en el frontend | Renderizador propio mínimo (párrafos, listas, negrita, enlaces `https` con `rel="noopener noreferrer"`) como **texto** de React, sin `dangerouslySetInnerHTML` ni dependencia nueva |

## 16. Variables de entorno nuevas (valores por defecto)

```
ASSISTANT_ENABLED=true
ASSISTANT_MAX_MESSAGE_CHARS=1000
ASSISTANT_MAX_HISTORY_MESSAGES=20
ASSISTANT_MAX_OUTPUT_TOKENS=800
ASSISTANT_REQUEST_TIMEOUT_S=30
ASSISTANT_RATE_LIMIT_PER_MINUTE=10
ASSISTANT_DAILY_MESSAGE_QUOTA=30
ASSISTANT_GLOBAL_DAILY_CAP=200          # OBLIGATORIA en pro (sin valor por defecto); 200 en dev
ASSISTANT_RETRIEVAL_TOP_K=5
ASSISTANT_MIN_SIMILARITY=0.55
ASSISTANT_SEARCH_TIMEOUT_S=5
ASSISTANT_LLM_MODEL=gemini-3.5-flash-lite
ASSISTANT_EMBEDDING_MODEL=gemini-embedding-001
ASSISTANT_EMBEDDING_DIM=768
DB_POOL_SIZE=3
DB_MAX_OVERFLOW=2
```

## 17. Definición de terminado

- Todos los AC cumplidos con evidencia (tests o checklist manual).
- Cobertura ≥ 80 % en domain/application.
- CI en verde (lint, tests, build, audit de dependencias).
- Sección 15 completada y spec actualizada a v1.0 si hubo divergencias.
- Migración e ingesta aplicadas en Supabase y smoke test pro superado (AC-16 a AC-19).
- Documentación y pruebas manuales actualizadas (incluida la sección del modo pro y el target de ingesta pro en el README).
