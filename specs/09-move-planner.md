# Spec 09 — Planificador de mudanza (checklist personalizado por fases)

- **Estado:** Cerrada v1.0 (mapeada al repo; divergencias en la sección 17)
- **Depende de:** spec 03 (auth), spec 04 (frontend), spec 02/06 (plan de cajas, solo como fuente de "hechos"), spec 07a (corpus RAG y catálogo de ayudas), spec 08 (etiquetas, solo como enlace)
- **Habilita:** spec 07c (herramientas del asistente `get_checklist` / `get_pending_tasks`)
- **Fuera de alcance:** presupuesto (spec 10), PDF del checklist (spec 09b, reutilizará el adaptador de PDF de la 08), recordatorios por email/push, exportación a calendario (.ics), tareas compartidas entre varias personas, festivos locales/autonómicos, contenido legal vinculante.

> Esta spec se escribió sin conocer el código; la sección 16 recoge el mapeo a los nombres reales y la 17 las **divergencias** acordadas. Donde difieren, mandan las secciones 16 y 17.

---

## 0. Instrucciones para el implementador

1. Analiza el repo y completa la **sección 16 (Mapeo)** antes de escribir código. Reutiliza auth, rate limiting, settings, logging, migraciones, convenciones de errores y de tests.
2. Si algo contradice el código existente, **no improvises**: documenta la divergencia en la sección 17 y propón la alternativa mínima.
3. Commits pequeños según la sección 13, con tests junto al código.
4. Reglas de capas (innegociables): `domain` y `application` no importan FastAPI, SQLAlchemy, ReportLab ni el proveedor de LLM.

## 1. Objetivo

A partir de la **fecha de mudanza** y unas pocas preguntas de contexto, generar un **checklist personalizado por fases** (2 meses antes, 1 mes antes, 1 semana antes, día D y después), con fechas límite calculadas, que el usuario pueda marcar, reprogramar y ampliar con tareas propias, con **progreso persistido**.

La personalización es **determinista** (reglas sobre un catálogo versionado), no generada por LLM: es reproducible, testeable y sin coste.

## 2. Alcance

### Dentro
- Fecha de mudanza y cuestionario de contexto (sin texto libre).
- Catálogo versionado de plantillas de tarea (JSON en el repo) + motor de reglas en dominio.
- Generación y **reconciliación** del checklist cuando cambian fecha, contexto o plan de cajas.
- Persistencia del estado por tarea (pendiente / hecha / omitida), notas cortas y reprogramación.
- Tareas personalizadas del usuario.
- Resumen de progreso (global y por fase, vencidas, próximas).
- Pantalla de planificador accesible (WCAG AA) y enlaces a guías del asistente.
- Puerto de **lectura** del checklist pensado para la 07c.

### Fuera
Ver cabecera.

## 3. Decisiones cerradas (cambiables antes de implementar)

| # | Decisión |
|---|----------|
| D1 | **Un planificador por mudanza** (`Move` ya existe y cada usuario puede tener hasta 5): relación 1:1 con la mudanza, rutas bajo `/moves/{move_id}/planner`. Ver sección 17. |
| D2 | Cinco fases: `2_months` (−60…−31 días), `1_month` (−30…−8), `1_week` (−7…−1), `d_day` (0), `after` (+1…+60). La fase `after` se añade a las cuatro del enunciado original (altas, empadronamiento, fianza…). |
| D3 | Personalización por **reglas deterministas** sobre catálogo JSON versionado; sin LLM. |
| D4 | Las respuestas de contexto son **enums y booleanos** (sin texto libre). |
| D5 | El checklist se persiste; el **plan de cajas no** (se calcula bajo demanda). De él solo se leen *hechos* (ver 5.4) en el momento de generar/reconciliar; **no se guardan cifras en los textos** de las tareas. |
| D6 | Cálculo de "hoy" mediante un puerto `Clock` con zona horaria configurable (`PLANNER_TIMEZONE`, por defecto `Europe/Madrid`). |
| D7 | El contenido del catálogo **no afirma plazos legales concretos**; remite a comprobar plazos con el organismo/contrato. |
| D8 | Concurrencia: control optimista con `version` en el planificador. |
| D9 | Borrado: el usuario puede eliminar todo su planificador (RGPD); además se borra en cascada con la cuenta. |

## 4. Modelo conceptual

**MovePlanner** *(orientativo)* — 1 por usuario
- `move_date` (fecha, sin hora), `profile` (ver abajo), `version` (int), `catalog_version`, `created_at`, `updated_at`.

**Profile** (todos opcionales con valor por defecto):
| Campo | Valores | Defecto |
|-------|---------|---------|
| `moving_mode` | `company` \| `self` \| `mixed` \| `unknown` | `unknown` |
| `housing_origin` | `rented` \| `owned` \| `other` \| `unknown` | `unknown` |
| `elevator_origin` / `elevator_destination` | `yes` \| `no` \| `unknown` | `unknown` |
| `change_municipality` | bool | `false` |
| `has_pets` | bool | `false` |
| `has_school_children` | bool | `false` |
| `needs_storage` | bool | `false` |

**ChecklistItem** *(orientativo)*
- `id` (UUID), `user_id`, `template_id` (null si personalizada), `title`, `description`, `phase`, `due_date`, `status` (`pending`\|`done`\|`skipped`), `priority` (`high`\|`normal`\|`low`), `category`, `is_custom`, `compressed` (bool), `due_date_overridden` (bool), `note` (≤ 280), `guide_topic`, `assistant_prompt`, `app_link`, `completed_at`, `sort_order`, `created_at`, `updated_at`.
- Título y descripción son **instantánea** del catálogo en el momento de generar/reconciliar.
- `urgency` **no se guarda**: se deriva al leer (ver 5.6).

**Hechos del plan (`PlanFacts`, solo lectura)**: `has_fragile_items` (bool), `total_boxes` (int \| null). Si no hay plan calculable, ambos son `null`/`false` y el checklist genérico sigue funcionando.

## 5. Reglas de negocio

### 5.1 Fecha de mudanza
- Al crear: `today ≤ move_date ≤ today + 730 días`. Fuera de rango → 422.
- Al modificar: mismo rango (no se puede mover a una fecha pasada).
- Una vez pasada la fecha, el planificador sigue accesible (fase `after`); solo se bloquea cambiar la fecha a una pasada.

### 5.2 Fases y fechas límite
- Cada plantilla define `phase` y `offset_days` (relativo a `move_date`); el catálogo se valida: `offset_days` debe caer dentro del rango de su fase.
- `due_raw = move_date + offset_days`.
- Plantillas con `business_day=true`: si `due_raw` cae en sábado/domingo → se mueve al **viernes anterior** si `offset_days ≤ 0`, al **lunes siguiente** si `offset_days > 0`. No se consideran festivos (v1).
- **Compresión**: si `due_raw` (ya ajustada) `< today`, entonces `due_date = today` y `compressed = true` (la tarea se muestra como "ajustada por poco margen"). La fase **no cambia**.
- El orden de las tareas dentro de la fase es por `due_date`, luego prioridad (`high` primero), luego `sort_order` del catálogo; debe ser **estable** y determinista.

### 5.3 Condiciones del catálogo (motor de reglas en dominio)
- Condición = árbol JSON con `all` / `any` y hojas `{"field": ..., "op": ..., "value": ...}`.
- Operadores permitidos: `eq`, `in`, `is_true`, `gte`. **Nada de `eval`**: solo campos de una lista blanca (campos del Profile y hechos `facts.*`).
- Un enum con valor `unknown` **satisface cualquier `eq`/`in`** (sobre-inclusión deliberada: mejor mostrar una tarea de más que omitir una necesaria).
- Un hecho `null` hace que la hoja sea **falsa** (no se sobre-incluye por hechos desconocidos).
- Sin condición = tarea para todos.

### 5.4 Generación y reconciliación
`reconcile(planner, catalog, facts, today)` es una función **pura e idempotente** que devuelve el conjunto deseado y las operaciones (`create`, `update`, `remove`, `keep`):

1. Deseadas `S` = plantillas cuya condición se cumple con el perfil y los hechos actuales.
2. Existentes con `template_id` ∈ `S`:
   - `pending`: se actualizan `title`, `description`, `phase`, `priority`, `category`, `guide_topic`, `assistant_prompt`, `app_link` y, si `due_date_overridden=false`, `due_date`/`compressed`.
   - `done` / `skipped`: **no se tocan** (respeto a lo hecho por el usuario).
3. En `S` y sin item → `create` (`pending`).
4. Con `template_id` ∉ `S`: si `pending` → `remove`; si `done`/`skipped` → `keep` sin cambios.
5. Tareas personalizadas: **nunca se tocan**.
6. Debe ejecutarse en **una transacción**. Ejecutarla dos veces seguidas sin cambios = **mismo resultado** (idempotencia, con test).
7. Se dispara: (a) al crear el planificador, (b) al cambiar fecha o perfil, (c) a petición (`POST .../regenerate`, por ejemplo tras calcular cajas o si se publica un catálogo nuevo). La lectura del plan de cajas reutiliza el caso de uso existente; es potencialmente costosa → solo en estos disparadores, con rate limit.
8. Resultado resumido en la respuesta: `{created, updated, removed, kept}`.

### 5.5 Estados y edición del usuario
- `pending → done` fija `completed_at` (hora del servidor, UTC); `done → pending` lo limpia; `skipped` es "no me aplica".
- Reprogramar una tarea de plantilla: `due_date` entre `today` y `move_date + 60`; marca `due_date_overridden=true`. Se puede restablecer (`due_date_overridden=false` recalcula).
- `note`: texto ≤ 280 caracteres, saneado (5.7).
- Las tareas de plantilla **no se borran**: se omiten (`skipped`). Las personalizadas sí se pueden borrar.

### 5.6 Urgencia derivada (no persistida)
Para `pending`: `overdue` si `due_date < today`; `due_soon` si `today ≤ due_date ≤ today + 7`; `upcoming` en otro caso. `done`/`skipped` no tienen urgencia.

### 5.7 Tareas personalizadas y saneado
- `title` 1–120 caracteres, `note` ≤ 280, `due_date` entre `today` y `move_date + 60`; fase = `phase_for(due_date − move_date)` (si cae antes de −60 → `2_months`).
- Todo texto de usuario: normalizar (NFC), eliminar caracteres de control, recortar espacios, rechazar cadena vacía. Se guarda **como texto plano** y el frontend lo renderiza como texto (nunca HTML).
- Límites: máx. 100 tareas personalizadas y 300 items totales por usuario.

### 5.8 Progreso
`GET .../progress` devuelve: total, hechas, omitidas, `percent_done = done / (total − skipped)` (0 si denominador 0), desglose por fase, nº de vencidas, y las 5 próximas pendientes (por `due_date`).

## 6. API

Todas autenticadas; `owner_id` **siempre de la sesión**. Las rutas cuelgan de la mudanza: `/api/v1/moves/{move_id}/planner...` (en la tabla, `/planner` abrevia ese prefijo).

| Método y ruta | Descripción | Respuestas |
|---------------|-------------|------------|
| `PUT /planner` | Crea o actualiza fecha + perfil y reconcilia. En actualización exige `expected_version` | 200/201, 401, 409 `VERSION_CONFLICT`, 422 |
| `GET /planner` | Fecha, perfil, versión | 200, 404 `PLANNER_NOT_FOUND` |
| `DELETE /planner` | Borra planificador e items | 204, 404 |
| `GET /planner/items?phase=&status=&urgency=` | Lista (filtros combinables, orden de 5.2) | 200, 422 |
| `PATCH /planner/items/{item_id}` | `status`, `note`, `due_date` (o `reset_due_date=true`) | 200, 404, 422 |
| `POST /planner/items` | Crea tarea personalizada | 201, 422, 409 `LIMIT_REACHED` |
| `DELETE /planner/items/{item_id}` | Solo personalizadas | 204, 404, 422 `TEMPLATE_ITEM_NOT_DELETABLE` |
| `POST /planner/regenerate` | Reconcilia con catálogo/hechos actuales | 200 (resumen), 404, 429 |
| `GET /planner/progress` | Resumen de progreso | 200, 404 |

- Item ajeno o inexistente → **404 uniforme**.
- Validación con Pydantic; formato de error estándar del proyecto.
- Rate limit específico para escritura y para `regenerate` (valores en settings).

## 7. Diseño por capas

**domain** (Python puro):
- Entidades/VO: `MovePlanner`, `Profile`, `ChecklistItem`, `Phase`, `ItemStatus`, `Urgency`, `PlanFacts`, `TaskTemplate`, `Condition`.
- Servicios puros: `ConditionEvaluator`, `DueDateCalculator` (offset, business_day, compresión), `phase_for`, `reconcile`, `compute_urgency`, `compute_progress`, saneado de texto.
- Errores: `PlannerNotFoundError`, `VersionConflictError`, `InvalidMoveDateError`, `ItemNotFoundError`, `LimitReachedError`, `TemplateItemNotDeletableError`, `InvalidDueDateError`.

**application**:
- Casos de uso: `UpsertPlanner`, `GetPlanner`, `DeletePlanner`, `ListItems`, `UpdateItem`, `CreateCustomItem`, `DeleteCustomItem`, `RegenerateChecklist`, `GetProgress`.
- Puertos: `PlannerRepository`, `ChecklistRepository` (escritura), **`ChecklistReader` (solo lectura, todos los métodos reciben `user_id` y filtran en la consulta; será el puerto que consuma la 07c)**, `TaskCatalog` (carga plantillas), `PlanFactsProvider` (adapta el caso de uso existente del plan de cajas a `PlanFacts`), `Clock`.

**infrastructure**:
- Repositorios SQL (modelos y **migración** con índices por `user_id`, `template_id`, `due_date`; restricción única `(user_id, template_id)` para plantillas), `JsonTaskCatalog` (carga y **valida al arrancar**, fail-fast), `SystemClock`, `PlanFactsProvider` concreto.

**interfaces/api**: routers, esquemas, mapeo de errores de dominio a HTTP, dependencias de auth y rate limit existentes.

**Catálogo**: `data/planner/task_catalog.v1.json` (ruta orientativa, versionado en el repo; formato en Anexo B). Cambiar contenido = subir `catalog_version`.

## 8. Frontend (spec 04) y accesibilidad

- Pantalla **Planificador**: selector de fecha (etiqueta, formato es-ES, error asociado con `aria-describedby`), cuestionario corto (radio/checkbox con `fieldset/legend`), todos con teclado.
- Lista por fase con encabezados reales (`h2`/`h3`) y tareas como **checkbox nativos** con etiqueta; al marcar/desmarcar se anuncia en una región `aria-live="polite"` ("Tarea completada. 12 de 30").
- Barra de progreso con `role="progressbar"` y `aria-valuenow/min/max` + texto equivalente.
- Urgencia y "ajustada por poco margen" se comunican con **icono + texto** (nunca solo color); contraste AA; foco visible; respeta `prefers-reduced-motion`.
- Filtros por fase/estado/urgencia; sección "Vencidas" destacada.
- Por tarea: nota (campo con contador), reprogramar (date input), omitir, y —si hay `assistant_prompt`— botón **"Preguntar al asistente"** que abre el chat (07a) con la pregunta precargada (sin enviarla automáticamente); si hay `app_link` (p. ej. `box_labels`), enlace a esa pantalla.
- Cambio de fecha/perfil: diálogo de confirmación que resume el efecto ("se añadirán 3 y se quitarán 2 tareas pendientes") antes de aplicar; gestionar 409 recargando y avisando.
- Añadir al **catálogo de ayudas por campo** de la 07a las ayudas de los campos del planificador (fecha de mudanza, cada pregunta del perfil).
- Estados de carga, vacío y error accesibles. Diseño responsive.

## 9. Seguridad y privacidad (OWASP Top 10)

| Riesgo | Aplicación | Mitigación |
|--------|-----------|------------|
| A01 Access Control / IDOR | `item_id`, planner por usuario | `user_id` de la sesión; filtro en la consulta; 404 uniforme; test con dos usuarios |
| A03 Injection / XSS almacenado | Notas y tareas personalizadas | Saneado + renderizado como texto; ORM parametrizado; sin `dangerouslySetInnerHTML` |
| A04 Insecure Design / DoS | Reconciliación (lee el plan) y creación masiva | Rate limit, límites de items, `regenerate` solo bajo demanda, transacción única |
| A04 Concurrencia | Dos pestañas pisándose | `version` optimista → 409 |
| A05 Misconfiguration | Catálogo inválido en producción | Validación al arrancar (fail-fast) y test en CI |
| A08 Integridad de datos | Condiciones del catálogo | Lista blanca de campos/operadores; sin `eval` |
| A09 Logging | Fuga de contenido | Logs solo con ids, contadores y duración (nunca notas ni títulos personalizados) |
| Privacidad / RGPD | Perfil sobre hijos/mascotas | Solo booleanos; sin nombres ni edades; borrado propio y en cascada con la cuenta |
| A06 Componentes | Dependencias nuevas | Preferir ninguna; `pip-audit` en CI |

## 10. Casos límite (con test)

1. Fecha de mudanza hoy / mañana / dentro de 730 días / 731 días / pasada → comportamiento de 5.1.
2. Mudanza en 10 días: las tareas de `2_months` y `1_month` quedan `compressed` con `due_date = today`, sin cambiar de fase.
3. `business_day` con `due_raw` en sábado y domingo, antes y después del día D.
4. Perfil por defecto (`unknown`) → sobre-inclusión de tareas condicionadas por enums; booleanos a `false` → no se incluyen.
5. Hechos `null` (sin plan calculado) → tareas dependientes de hechos no aparecen; al calcular cajas y hacer `regenerate`, aparecen.
6. Cambiar la fecha con tareas hechas, omitidas, reprogramadas y personalizadas → solo se recalculan las `pending` no reprogramadas.
7. Cambiar el perfil quitando una condición: las `pending` desaparecen, las `done` se conservan.
8. Reconciliar dos veces seguidas → mismo estado (idempotencia).
9. `expected_version` obsoleto → 409; actualización sin `expected_version` → 422.
10. Marcar hecha y desmarcar → `completed_at` se fija y se limpia.
11. Reprogramar fuera de rango (antes de hoy o después de `move_date + 60`) → 422.
12. Borrar una tarea de plantilla → 422 `TEMPLATE_ITEM_NOT_DELETABLE`; omitirla → OK.
13. Texto con `<script>`, comillas, emojis, saltos de línea, caracteres de control, solo espacios, 10 000 caracteres.
14. Límites de 100 personalizadas / 300 items → 409 `LIMIT_REACHED`.
15. Item de otro usuario → 404; planificador inexistente → 404 `PLANNER_NOT_FOUND`.
16. `percent_done` con todas omitidas (denominador 0) → 0.
17. Orden estable de items con la misma fecha y prioridad.
18. Fecha de mudanza pasada: sigue listando y marcando tareas `after`.
19. Catálogo con id duplicado, offset fuera de rango de su fase, campo no permitido o `guide_topic` inexistente → falla la validación.
20. Cambio de zona horaria/medianoche: `today` proviene del `Clock` (test con reloj falso en 23:59 y 00:01).

## 11. Criterios de aceptación

- **CA-1** Dada una fecha válida, `PUT /planner` crea el planificador y genera el checklist con tareas en las cinco fases, fechas calculadas según 5.2 y respuesta con resumen `{created,…}`.
- **CA-2** El checklist se personaliza según perfil y hechos del plan (5.3/5.4), de forma determinista (mismo input ⇒ mismo output y mismo orden).
- **CA-3** Con poco margen, las tareas se comprimen a hoy con `compressed=true` sin cambiar de fase.
- **CA-4** Cambiar fecha o perfil reconcilia sin perder el trabajo del usuario (hechas, omitidas, reprogramadas, personalizadas) y es idempotente.
- **CA-5** El estado de cada tarea persiste entre sesiones y dispositivos; marcar/desmarcar actualiza `completed_at` y el progreso.
- **CA-6** El usuario puede añadir, editar nota/fecha y borrar tareas personalizadas dentro de los límites.
- **CA-7** `GET /planner/progress` devuelve totales, porcentaje, desglose por fase, vencidas y próximas, coherentes con los items.
- **CA-8** Un usuario nunca ve ni modifica datos de otro (404 uniforme); sin autenticar → 401.
- **CA-9** Dos escrituras concurrentes sobre el planificador no se pisan (409 por `version`).
- **CA-10** Los textos de usuario se saneán y nunca se renderizan como HTML; los logs no contienen notas ni títulos personalizados.
- **CA-11** La UI es operable solo con teclado, anuncia cambios con ARIA, no depende del color y cumple contraste AA.
- **CA-12** El catálogo se valida al arrancar y en CI (ids únicos, offsets coherentes, campos permitidos, `guide_topic` existente o `null`).
- **CA-13** Existe `ChecklistReader` (solo lectura, filtrado por `user_id`) listo para la 07c, sin importar puertos de escritura.
- **CA-14** Cobertura ≥ 80 % en domain/application de la feature; lint, tests y CI en verde.

## 12. Plan de tests (junto al código)

- **Unit domain:** `DueDateCalculator` (offsets, fines de semana, compresión), `ConditionEvaluator` (unknown, null, all/any), `reconcile` (matriz de estados + idempotencia, tests de propiedades si es viable), `compute_urgency`, `compute_progress`, saneado.
- **Unit application:** casos de uso con repositorios y `Clock` falsos (permisos por `user_id`, versión optimista, límites, regeneración).
- **Integración infrastructure:** repositorios SQL (restricción única `(user_id, template_id)`, filtros por usuario, transacción de reconcile con rollback si falla a mitad), carga y validación del catálogo (incluido el catálogo real del repo).
- **Integración API:** todos los endpoints y códigos, aislamiento entre dos usuarios, 409 de versión, rate limit.
- **Test de arquitectura:** `domain`/`application` sin imports de FastAPI/SQLAlchemy/ReportLab; `ChecklistReader` sin métodos de escritura.
- **Frontend:** formulario (teclado, errores), lista (checkbox, `aria-live`), progreso, diálogo de confirmación, estado 409.

## 13. Plan de commits (rama `feat/move-planner`)

1. Spec cerrada con mapeo (sección 15) y catálogo semilla validado.
2. domain: modelos, evaluador de condiciones, calculadora de fechas, `reconcile` + tests.
3. application: casos de uso y puertos (incl. `ChecklistReader`, `Clock`) + tests con fakes.
4. infrastructure: migración, repositorios SQL, `JsonTaskCatalog` con validación + tests de integración.
5. infrastructure: `PlanFactsProvider` sobre el caso de uso de plan existente + test.
6. interfaces/api: endpoints, errores, rate limit + tests de integración.
7. frontend: formulario, lista por fases, progreso, accesibilidad + tests.
8. integración con chat (precarga de pregunta) y ayudas de campo en el catálogo de la 07a.
9. docs: README, `docs/pruebas-manuales.md`, spec final.

## 14. Anexo A — Catálogo semilla (contenido a redactar por el implementador)

Para cada fila el implementador redacta `description` (1–2 frases, tono neutro, **sin plazos legales concretos**, remitiendo a comprobar con el organismo/contrato) y, cuando proceda, `assistant_prompt` y `guide_topic` (debe existir en el corpus RAG de la 07a o ser `null`). `BD` = `business_day`. Prioridad: **A**lta / **N**ormal / **B**aja.

| id | Título | Fase | Offset | Condición | Pri | BD |
|----|--------|------|--------|-----------|-----|----|
| fijar-fecha-y-modalidad | Confirma la fecha y cómo te vas a mudar | 2_months | −60 | — | A | — |
| revisar-contrato-alquiler | Revisa el preaviso y las condiciones de entrega del alquiler | 2_months | −60 | `housing_origin in [rented]` | A | ✔ |
| triaje-y-venta | Haz inventario y decide qué vender, donar o tirar | 2_months | −50 | — | N | — |
| pedir-presupuestos-empresas | Pide presupuestos a varias empresas de mudanza | 2_months | −55 | `moving_mode in [company, mixed]` | A | ✔ |
| reservar-empresa | Reserva la empresa de mudanza | 2_months | −45 | `moving_mode in [company, mixed]` | A | ✔ |
| reservar-furgoneta | Reserva la furgoneta o vehículo de carga | 2_months | −45 | `moving_mode in [self, mixed]` | A | ✔ |
| gestionar-colegio | Gestiona matrícula o traslado de colegio | 2_months | −55 | `all[has_school_children, change_municipality]` | A | ✔ |
| valorar-trastero | Valora un trastero o guardamuebles | 2_months | −45 | `needs_storage` | N | — |
| seguro-de-mudanza | Revisa la cobertura de seguro de la mudanza y de tu hogar | 2_months | −40 | `moving_mode in [company, mixed]` | N | ✔ |
| veterinario-mascotas | Prepara documentación y transporte de tus mascotas | 2_months | −35 | `has_pets` | N | ✔ |
| comprar-material-embalaje | Compra cajas y material de embalaje | 1_month | −28 | — | A | — |
| proteccion-fragiles | Compra protección extra para objetos frágiles | 1_month | −28 | `facts.has_fragile_items` | A | — |
| empezar-embalar-no-esencial | Empieza a embalar lo que no usas a diario | 1_month | −25 | — | N | — |
| baja-suministros | Gestiona la baja o el cambio de titularidad de luz, agua, gas e internet | 1_month | −21 | — | A | ✔ |
| alta-suministros-nueva | Contrata el alta de suministros e internet en la vivienda nueva | 1_month | −21 | — | A | ✔ |
| permiso-via-publica | Consulta si necesitas permiso para reservar aparcamiento del camión | 1_month | −21 | — | N | ✔ |
| avisar-banco-seguros | Avisa de tu cambio de domicilio a banco, seguros y suscripciones | 1_month | −20 | — | N | ✔ |
| reservar-ascensor | Reserva el ascensor o montacargas si tu comunidad lo exige | 1_month | −14 | `any[elevator_origin in [yes], elevator_destination in [yes]]` | N | ✔ |
| cambio-centro-salud | Gestiona el cambio de centro de salud | 1_month | −14 | `change_municipality` | N | ✔ |
| organizar-ayuda | Organiza ayuda para cargar y descargar | 1_month | −14 | `moving_mode in [self, mixed]` | N | — |
| valorar-ayuda-extra | Valora contratar ayuda profesional: tienes muchas cajas | 1_month | −14 | `all[moving_mode in [self], facts.total_boxes gte 60]` | N | — |
| confirmar-con-empresa | Confirma fecha, hora y condiciones con la empresa | 1_week | −7 | `moving_mode in [company, mixed]` | A | ✔ |
| reenvio-postal | Valora el reenvío postal de tu correo | 1_week | −7 | — | B | ✔ |
| embalar-resto | Embala el resto de habitaciones | 1_week | −6 | — | A | — |
| etiquetar-cajas | Etiqueta cada caja (habitación, contenido, frágil) | 1_week | −5 | — | A | — |
| confirmar-acceso-y-aparcamiento | Confirma el acceso y el aparcamiento del camión | 1_week | −3 | — | N | — |
| desmontar-muebles | Desmonta los muebles y guarda los tornillos etiquetados | 1_week | −3 | — | N | — |
| caja-de-supervivencia | Prepara la caja de supervivencia (lo esencial de las primeras 24 h) | 1_week | −3 | — | A | — |
| descongelar-nevera | Vacía y descongela la nevera y el congelador | 1_week | −2 | — | N | — |
| documentos-y-valores | Aparta documentos y objetos de valor para llevarlos tú | 1_week | −2 | — | A | — |
| mascotas-dia-d | Organiza dónde estarán tus mascotas durante la mudanza | d_day | 0 | `has_pets` | A | — |
| revisar-carga | Revisa con los operarios qué se carga y qué es frágil | d_day | 0 | `moving_mode in [company, mixed]` | A | — |
| ultima-revision-antigua | Última revisión de la vivienda: armarios, trastero, contadores, ventanas | d_day | 0 | — | A | — |
| entregar-llaves | Entrega las llaves y deja la vivienda limpia | d_day | 0 | — | A | — |
| indicar-habitaciones-nueva | Indica en qué habitación va cada caja en la vivienda nueva | d_day | 0 | — | A | — |
| revisar-danos | Revisa el estado de los muebles antes de firmar la conformidad | d_day | 0 | `moving_mode in [company, mixed]` | A | — |
| devolver-furgoneta | Devuelve la furgoneta o vehículo alquilado | after | +1 | `moving_mode in [self, mixed]` | A | ✔ |
| desembalar-prioridades | Desembala primero cocina, baño y dormitorios | after | +3 | — | N | — |
| empadronamiento | Gestiona el empadronamiento en tu nuevo municipio | after | +7 | `change_municipality` | A | ✔ |
| actualizar-direccion-organismos | Actualiza tu dirección en organismos y en la documentación del vehículo | after | +7 | — | A | ✔ |
| reclamar-danos | Si hay daños, comunícalos y reclámalos | after | +7 | `moving_mode in [company, mixed]` | N | ✔ |
| chip-mascotas | Actualiza la dirección en el chip y registros de tus mascotas | after | +14 | `has_pets` | N | ✔ |
| reciclar-cajas | Recicla o reutiliza las cajas | after | +14 | — | B | — |
| recuperar-fianza | Reclama la devolución de la fianza | after | +30 | `housing_origin in [rented]` | N | ✔ |

`app_link` sugeridos: `etiquetar-cajas → box_labels`, `comprar-material-embalaje → box_estimate`, `proteccion-fragiles → box_estimate`.

## 15. Anexo B — Formato del catálogo JSON

```json
{
  "catalog_version": 1,
  "tasks": [
    {
      "id": "reservar-empresa",
      "title": "Reserva la empresa de mudanza",
      "description": "…",
      "phase": "2_months",
      "offset_days": -45,
      "category": "logistica",
      "priority": "high",
      "business_day": true,
      "sort_order": 40,
      "condition": { "any": [ { "field": "moving_mode", "op": "in", "value": ["company", "mixed"] } ] },
      "guide_topic": null,
      "assistant_prompt": "¿Qué debo preguntar al contratar una empresa de mudanza?",
      "app_link": null,
      "est_minutes": 30
    }
  ]
}
```

Reglas de validación: `id` único en kebab-case; `offset_days` dentro del rango de su fase; `priority` ∈ {high, normal, low}; `condition` solo con campos y operadores permitidos (5.3); `guide_topic` existente en el corpus o `null`; `app_link` ∈ lista cerrada; textos no vacíos y con longitud máxima; `catalog_version` entero creciente.

## 16. Mapeo al código existente

| Concepto de la spec | Nombre real en el repo | Notas / divergencias |
|---------------------|------------------------|----------------------|
| Mudanza / planificador (D1) | `Move` (`domain/inventory.py`; `MoveReader`/`MoveRepository` en `application/ports.py`). Planificador nuevo: `MovePlanner` ligado 1:1 a `Move` | `Move.move_date` ya existe (opcional) y **no se toca**; el planificador guarda su propia fecha (17.2) |
| Usuario y dependencia de auth | `owner_id` (no `user_id`) en dominio y repositorios; en la API `CurrentUserId` / `get_current_user_id` a nivel de router | Todo el código nuevo usa `owner_id` |
| Caso de uso del plan de cajas (para `PlanFacts`) | `BuildPackingPlan.execute(owner_id, move_id, room_id, content_level)` → `PackingPlanView.plan` (`DetailedPlan`) | Coste: 3 lecturas + cálculo completo. `has_fragile_items = plan.fragile_boxes > 0`; `total_boxes` = suma de `len(room.boxes)` (nivel `normal`). Solo se invoca al crear, cambiar fecha/perfil y `regenerate` |
| Convención de rutas y errores | `/api/v1/moves/{move_id:uuid}/...`; error `{"error":{"code","message"}}`; `ResourceNotFoundError` → 404 `NOT_FOUND` | Códigos nuevos: `PLANNER_NOT_FOUND`, `VERSION_CONFLICT`, `LIMIT_REACHED`, `TEMPLATE_ITEM_NOT_DELETABLE`. Mudanza o item ajeno = `NOT_FOUND` |
| Rate limiting | `HitLimiter` (`interfaces/api/rate_limiting.py`), dependencia por usuario tras autenticar, valor en `Settings` | `RATE_LIMIT_PLANNER_WRITE` (por usuario) y `RATE_LIMIT_PLANNER_REGENERATE` |
| Migraciones (herramienta y convención) | Alembic en `infrastructure/persistence/migrations/versions/` (`0001`…`0006`); modelos en `persistence/models.py`; esquema `moveeasy` | Siguiente: `0007_move_planner` (aditiva) |
| Settings / configuración | `infrastructure/config/settings.py` (`Settings`, pydantic-settings), `.env.example` y tabla del README obligatorios (test de arquitectura) | Nuevas: `PLANNER_TIMEZONE`, límites y rate limits; añadir también a `tests/conftest.py` |
| Corpus RAG (ids y `topics`) | `data/knowledge/*.md` con front matter `id` y `topics`; 18 documentos | `guide_topic` = `id` del documento. No hay guías de trámites: esas tareas llevan `null` |
| Catálogo de ayudas por campo (07a) | `data/field_help.json` (rutas con plantilla `/moves/[id]/packing`, campos con `field_id`), `infrastructure/field_help.py`, `FIELD_HELP_IDS` generado en el frontend (`make catalog-types`) | Ruta nueva: `/moves/[id]/planner` |
| Componente de chat (precarga de pregunta) | `AssistantProvider` (`features/assistant/assistant-context.tsx`) y widget; el borrador es estado local del widget | **No existe precarga**: se añade `openWith(draft)` al contexto |
| Navegación y estructura del frontend | `src/app/(private)/moves/[id]/...`, features en `src/features/*`, enlaces en `components/app-shell.tsx` | Pantalla `/moves/[id]/planner`, enlazada desde el detalle de la mudanza |
| Borrado de cuenta (cascada) | FK `ondelete="CASCADE"` hacia `users.id` y `moves.id`; `DeleteAccount` solo borra al usuario | Las tablas nuevas llevan ambas FK: no hace falta tocar `DeleteAccount` |
| `Clock` / "hoy" | `Clock.now()` (UTC) en `application/ports.py`, `SystemClock`; fakes de tests con `FixedClock` | No hay "hoy" con zona: función `local_today(clock, tz)` en `application` con `zoneinfo` (stdlib) |

## 17. Divergencias respecto al borrador (decididas con el autor)

1. **Alcance (D1):** planificador **por mudanza**, no por usuario. Rutas: `/api/v1/moves/{move_id}/planner[...]`. La mudanza se valida con `MoveReader.get(owner_id, move_id)`; ajena o inexistente = `NOT_FOUND`. `PLANNER_NOT_FOUND` solo cuando la mudanza es del usuario y aún no tiene planificador.
2. **Fecha:** independiente de `Move.move_date` (no se sincronizan). El frontend propone `Move.move_date` como valor inicial si existe.
3. **Unicidad y límites:** `(move_id, template_id)` único (no `(user_id, template_id)`); los límites de 100 tareas personalizadas y 300 items se aplican **por planificador**.
4. **Identificadores:** `owner_id` en lugar de `user_id`.
5. **Catálogo:** `app_link` ∈ {`box_labels`, `box_estimate`}, ambos llevan a `/moves/{id}/packing`. Una condición puede ser una hoja suelta, un `all` o un `any`. `category` ∈ {`logistica`, `embalaje`, `tramites`, `hogar`, `familia`, `mascotas`}.
6. **Hechos del plan:** se leen con el nivel de contenido `normal`.

## 18. Ajustes al implementar (v1.0 final)

Decisiones menores tomadas al codificar; ninguna cambia un criterio de aceptación.

1. **Vista previa (`dry_run`)**: `PUT .../planner?dry_run=true` calcula `{created, updated, removed, kept}` sin guardar nada. Es lo que alimenta el diálogo de confirmación del §8 («se añadirán 3 y se quitarán 2 tareas pendientes»). La respuesta lleva `applied: false`. Crear con `dry_run` tampoco crea el planificador.
2. **Versión**: `regenerate` también incrementa `version` (con control optimista): dos regeneraciones simultáneas, o una regeneración y un `PUT` a la vez, no se pisan (409 `VERSION_CONFLICT`). Actualizar con `expected_version` y crear con `expected_version` (el cliente creía que existía) devuelven 409; actualizar sin él, 422.
3. **Respuesta de `PUT` y `regenerate`**: `{planner, summary, applied}`; `PUT` devuelve 201 al crear y 200 al actualizar o en la vista previa.
4. **Códigos de error nuevos** (formato estándar): `PLANNER_NOT_FOUND`, `VERSION_CONFLICT`, `LIMIT_REACHED`, `TEMPLATE_ITEM_NOT_DELETABLE`, `INVALID_MOVE_DATE` e `INVALID_DUE_DATE` (422). Una mudanza o tarea ajena es `NOT_FOUND`; `PLANNER_NOT_FOUND` solo si la mudanza es del usuario.
5. **Límites de peticiones** (por usuario, tras autenticar): `RATE_LIMIT_PLANNER_REGENERATE` (6/min) para `PUT` y `regenerate`, que leen el plan de cajas, y `RATE_LIMIT_PLANNER_WRITE` (60/min) para el resto de escrituras. Los `PUT` también pasan por la guardia de cuerpo e IP de las escrituras del inventario.
6. **Puerto del catálogo**: se llama `TaskCatalogRepository` (el nombre `TaskCatalog` es la entidad del dominio). `ChecklistReader` solo tiene `get_item` y `list_items`.
7. **Hechos del plan**: `has_fragile_items` = hay cajas delicadas en el plan `normal` (incluye el contenido delicado **estimado** de la spec 02, no solo objetos marcados como frágiles); sin objetos, plan demasiado grande o inventario inválido → `PlanFacts()` (nunca falla el alta).
8. **`GET /planner/progress`**: `next_pending` son las 5 pendientes con la fecha más temprana (las vencidas incluidas, porque son las más urgentes). El frontend calcula el progreso en local con las mismas fórmulas para que la barra responda al instante.
9. **Zona horaria**: `PLANNER_TIMEZONE` (por defecto `Europe/Madrid`) se valida al arrancar; «hoy» sale de `Clock` + esa zona.
10. **Catálogo**: 44 tareas (10 en `2_months`, 11 en `1_month`, 9 en `1_week`, 6 en `d_day`, 8 en `after`). Los textos no afirman plazos legales (test automático) y `guide_topic` es el `id` de un documento del corpus (las tareas de trámites llevan `null`: no hay guías de trámites).
11. **Ayudas de campo (07a)**: ruta `/moves/[id]/planner` con 14 campos; el catálogo pasa a la versión 1.1.0.
12. **Chat**: `AssistantProvider` expone `draft`, `setDraft` y `openWith(texto)`; el botón «Preguntar al asistente» escribe la pregunta y abre el panel **sin enviarla**.
13. **CORS**: se añade `PUT` a los métodos admitidos.

